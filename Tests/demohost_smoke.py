"""Non-destructive DemoHost protocol smoke for T2.1/T2.10/T7.2 evidence."""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "Pipeline"))
sys.path.insert(0, str(ROOT))

from communication_client import CommunicationClient


TYPE_CODES = {
    "char": 0, "int8": 1, "boolean": 1, "int16": 2, "int32": 3,
    "integer": 3, "int64": 4, "float": 5, "double": 6, "pointer": 7,
}


def load_variables():
    root = ET.parse(ROOT / "config" / "variables.xml").getroot()
    result = []
    for element in root.iter("variable"):
        dimensions = [
            int(item) for item in (element.get("dims") or "").replace(",", " ").split()
        ]
        result.append({
            "name": element.get("name"),
            "type_code": TYPE_CODES[element.get("type", "char").casefold()],
            "common_name": element.get("common_name") or element.get("name"),
            "num_dims": len(dimensions),
            "dimensions": dimensions,
        })
    return result


def main() -> int:
    client = CommunicationClient(auto_reconnect=False, io_timeout=3.0)
    if not client.connect():
        print("BLOCKED: DemoHost did not accept a connection")
        return 2
    try:
        host = client.create_update_page(load_variables())
        target = host.get("MODE_IF.ALT_FRZ_REQ")
        if target is None or "value" not in target:
            print("FAIL: approved smoke variable was not registered")
            return 1
        before = client.request_update(0, [{
            "name": "MODE_IF.ALT_FRZ_REQ",
            "index": target["index"],
            "type": target["type"],
            "num_dims": 0,
            "dimensions": [],
        }])["MODE_IF.ALT_FRZ_REQ"]["value"]
        client.set_variable(0, target["index"], before, dimensions=[])
        after = client.request_update(0, [{
            "name": "MODE_IF.ALT_FRZ_REQ",
            "index": target["index"],
            "type": target["type"],
            "num_dims": 0,
            "dimensions": [],
        }])["MODE_IF.ALT_FRZ_REQ"]["value"]
        if after != before:
            print("FAIL: write verification contradicted the requested value")
            return 1
        print(f"PASS: handshake, page restore surface, read, write and verification ({len(host)} variables)")
        return 0
    finally:
        client.exit()


if __name__ == "__main__":
    raise SystemExit(main())
