#!/usr/bin/env python3
"""Production release: only run this when a new shipped version is requested.

Each release is assembled under dist/releases/<version>/ and never replaces an
existing version. Daily development uses scripts/dev-app.py instead, which
runs the checkout in place and does not create release artifacts.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parent
DIST = CORE / "dist"
RELEASES = DIST / "releases"
INSTALLED_PYTHON = Path("/Applications/Kuplo.app/Contents/Resources/python/bin/python3")


def fail(message):
    raise SystemExit(f"release: {message}")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args):
    result = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="shipped version, for example 0.2.26")
    parser.add_argument("--python", type=Path, default=INSTALLED_PYTHON,
                        help="relocatable python-build-standalone executable")
    parser.add_argument("--node", type=Path, default=None)
    parser.add_argument("--no-archive", action="store_true", help="skip zip/dmg packaging")
    parser.add_argument("--force", action="store_true", help="replace an existing release directory")
    args = parser.parse_args()

    version = args.version.strip()
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]*", version):
        fail(f"invalid version {version!r}")
    python = args.python.expanduser().resolve()
    if not (python.parent.parent / "BUILD").is_file():
        fail(f"{python} is not a python-build-standalone install (missing BUILD)")
    node = (args.node or Path("/Applications/Kuplo.app/Contents/Resources/bin/node")).expanduser()
    if not node.is_file():
        node = Path(subprocess.check_output(["which", "node"], text=True).strip())

    output = RELEASES / version
    if output.exists() and not args.force:
        fail(f"{output} already exists; bump --version or pass --force explicitly")
    output.mkdir(parents=True, exist_ok=True)
    app = output / "Kuplo.app"

    command = [
        sys.executable, str(CORE / "scripts/build-desktop.py"),
        "--python", str(python), "--node", str(node),
        "--output", str(app), "--version", version,
    ]
    if not args.no_archive:
        command += ["--zip", "--dmg"]
    print("release: building", version)
    subprocess.run(command, check=True)

    versions = json.loads((app / "Contents/Resources/versions.json").read_text())
    if versions.get("kuplo") != version or versions.get("dev"):
        fail(f"unexpected versions.json in {app}: {versions}")

    smoke = CORE / "scripts/desktop-smoke.py"
    if smoke.is_file():
        print("release: smoke test")
        subprocess.run([sys.executable, str(smoke), str(app)], check=True)

    artifacts = []
    for path in sorted(output.iterdir()):
        if path == app or not path.is_file():
            continue
        artifacts.append({"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)})
    record = {
        "version": version,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git": git("rev-parse", "--short", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")),
        "python": subprocess.check_output([str(python), "--version"], text=True).strip(),
        "node": subprocess.check_output([str(node), "--version"], text=True).strip(),
        "artifacts": artifacts,
    }
    (output / "release.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"release: done -> {output}")
    for item in artifacts:
        print(f"  {item['name']}  {item['bytes'] / 1e6:.1f} MB  {item['sha256'][:12]}")


if __name__ == "__main__":
    main()
