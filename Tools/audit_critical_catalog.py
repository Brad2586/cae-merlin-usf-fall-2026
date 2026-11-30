"""Fail closed when a malfunction-like command is not classified critical."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


CRITICAL = re.compile(r"(malf|fail|fire|emer)", re.I)


def audit(mapping_path: Path, commands_path: Path) -> list[str]:
    errors = []
    root = ET.parse(mapping_path).getroot()
    for command in root.iter("command"):
        name = (command.findtext("name") or "").strip()
        explicit = (command.findtext("critical") or "").strip().casefold()
        inferred = bool(CRITICAL.search(name))
        if inferred and explicit in {"false", "0", "no"}:
            errors.append(f"{name}: malfunction command explicitly marked noncritical")
    data = json.loads(commands_path.read_text(encoding="utf-8"))
    for command in data.get("commands", []):
        name = str(command.get("name", ""))
        if CRITICAL.search(name) and command.get("critical") is not True:
            errors.append(f"{name}: generated malfunction command is not critical")
    return errors


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    errors = audit(root / "config" / "mapping.xml", root / "config" / "voice_commands.json")
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
