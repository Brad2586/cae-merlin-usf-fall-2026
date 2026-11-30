"""Generate a reviewable SPDX 2.3 inventory for installed Python packages."""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path


def build_spdx() -> dict:
    packages = []
    for distribution in sorted(
        importlib.metadata.distributions(),
        key=lambda item: (item.metadata.get("Name") or "").casefold(),
    ):
        name = distribution.metadata.get("Name") or "UNKNOWN"
        license_value = distribution.metadata.get("License") or "NOASSERTION"
        packages.append({
            "SPDXID": f"SPDXRef-Package-{name.replace(' ', '-')}",
            "name": name,
            "versionInfo": distribution.version,
            "downloadLocation": distribution.metadata.get("Home-page") or "NOASSERTION",
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": license_value if len(license_value) < 100 else "NOASSERTION",
            "copyrightText": "NOASSERTION",
            "reviewStatus": "human-review-required",
        })
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": "Merlin dependency inventory",
        "documentNamespace": "https://team7.invalid/spdx/merlin-development",
        "creationInfo": {"creators": ["Tool: Merlin-license-scan"], "created": "2026-11-30T00:00:00Z"},
        "packages": packages,
    }


def main() -> int:
    output = Path(__file__).resolve().parent.parent / "Licenses" / "merlin.spdx.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(build_spdx(), indent=2) + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
