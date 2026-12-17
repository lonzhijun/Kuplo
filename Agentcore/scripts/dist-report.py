#!/usr/bin/env python3
"""Read-only inventory of Agentcore/dist: what exists, what is duplicated, what is stale.

The script never deletes anything. Use it before deciding whether old release
artifacts are worth archiving; new builds should go to dist/releases/<version>/.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

CORE = Path(__file__).resolve().parents[1]
DIST = CORE / "dist"


def size(path):
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not DIST.is_dir():
        raise SystemExit(f"no dist directory at {DIST}")

    entries = []
    for path in sorted(DIST.iterdir()):
        kind = "app" if path.suffix == ".app" else "archive" if path.suffix in {".zip", ".dmg"} else "release" if path.parent == DIST / "releases" else "other"
        if path.is_dir() and path.parent != DIST / "releases":
            kind = "app" if path.suffix == ".app" else kind
        when = time.strftime("%Y-%m-%d", time.localtime(path.stat().st_mtime))
        entries.append({"name": path.name, "kind": kind, "bytes": size(path), "modified": when})

    archives = [DIST / item["name"] for item in entries if item["kind"] == "archive"]
    seen = {}
    for path in archives:
        seen.setdefault(sha256(path), []).append(path.name)
    duplicates = {digest: names for digest, names in seen.items() if len(names) > 1}
    total = sum(item["bytes"] for item in entries)
    stale_cutoff = time.time() - 90 * 86400
    stale = [item for item in entries if item["kind"] == "archive" and (DIST / item["name"]).stat().st_mtime < stale_cutoff]

    if args.json:
        print(json.dumps({"total_bytes": total, "entries": entries,
                          "duplicates": duplicates, "stale_archives": [item["name"] for item in stale]}, indent=2))
        return
    print(f"dist: {DIST}")
    print(f"total: {total / 1e9:.2f} GB in {len(entries)} top-level entries\n")
    for item in sorted(entries, key=lambda value: -value["bytes"]):
        print(f"  {item['bytes'] / 1e6:9.1f} MB  {item['modified']}  {item['kind']:7}  {item['name']}")
    if duplicates:
        print("\nduplicate archives (same bytes):")
        for names in duplicates.values():
            print("  " + " = ".join(names))
    if stale:
        print(f"\narchives older than 90 days ({len(stale)}): " + ", ".join(item["name"] for item in stale))
    print("\nnothing was deleted; releases live in dist/releases/<version>/")


if __name__ == "__main__":
    main()
