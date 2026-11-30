"""Release-pinned size and SHA-256 verification used by the installer (SN8)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def build_manifest(files: list[Path], root: Path) -> dict:
    artifacts = []
    for path in sorted(files):
        data = path.read_bytes()
        artifacts.append({
            "id": path.name,
            "version": "release-controlled",
            "source": "release-staging",
            "path": path.relative_to(root).as_posix(),
            "length": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    return {"schema_version": 1, "artifacts": artifacts}


def verify_manifest(manifest_path: Path, root: Path) -> list[str]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"manifest unavailable or invalid: {exc}"]
    errors = []
    for artifact in manifest.get("artifacts", []):
        path = (root / artifact.get("path", "")).resolve()
        try:
            path.relative_to(root.resolve())
            data = path.read_bytes()
        except (OSError, ValueError) as exc:
            errors.append(f"{artifact.get('id', path.name)}: unavailable ({exc})")
            continue
        if len(data) != artifact.get("length"):
            errors.append(f"{artifact.get('id')}: byte length mismatch")
        if hashlib.sha256(data).hexdigest() != artifact.get("sha256"):
            errors.append(f"{artifact.get('id')}: SHA-256 mismatch")
    return errors


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    errors = verify_manifest(args.manifest, args.root)
    for error in errors:
        print(error)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
