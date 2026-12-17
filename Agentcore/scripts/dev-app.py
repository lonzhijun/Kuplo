#!/usr/bin/env python3
"""Build the fixed development app that runs this checkout instead of a copy.

The bundle's Resources/Agentcore is a symlink to the source tree, so Python and
static edits are picked up without repackaging. Python edits re-exec the local
service; static edits refresh the window. Production releases still go through
build-desktop.py, and only when explicitly requested.
"""
import argparse
import json
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from app_icon import build_app_icon

CORE = Path(__file__).resolve().parents[1]
REPO = CORE.parent
DEFAULT_OUTPUT = CORE / ".dev/Kuplo Dev.app"
DEFAULT_INSTALL = Path("/Applications/Kuplo Dev.app")


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def pick_python(explicit):
    if explicit:
        return Path(explicit).expanduser().resolve()
    for app in (Path("/Applications/Kuplo.app"), CORE / "dist/Kuplo.app"):
        candidate = app / "Contents/Resources/python/bin/python3"
        if candidate.is_file():
            return candidate.resolve()
    raise SystemExit("找不到可搬移的 Python，请用 --python 指定 python-build-standalone 的 bin/python3")


def pick_node(explicit):
    if explicit:
        return Path(explicit).expanduser().resolve()
    for app in (Path("/Applications/Kuplo.app"), CORE / "dist/Kuplo.app"):
        candidate = app / "Contents/Resources/bin/node"
        if candidate.is_file():
            return candidate.resolve()
    found = shutil.which("node")
    if not found:
        raise SystemExit("找不到 node，请用 --node 指定")
    return Path(found).resolve()


def version():
    short = (REPO / "VERSION").read_text().strip()
    try:
        head = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return short, f"{short}+dev.unknown"
    return short, f"{short}+dev.{head}" + (".dirty" if dirty else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path, help="python-build-standalone bin/python3 (defaults to the installed app)")
    parser.add_argument("--node", type=Path, help="node executable (defaults to the installed app)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--install", action="store_true", help="copy the bundle to /Applications/Kuplo Dev.app")
    args = parser.parse_args()

    python = pick_python(args.python)
    node = pick_node(args.node)
    python_home = python.parent.parent
    if not (python_home / "BUILD").is_file():
        raise SystemExit("--python 必须是 python-build-standalone 的发行版")
    if not (CORE / "console/launch.py").is_file():
        raise SystemExit("源码目录不完整")

    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    short, full = version()

    with tempfile.TemporaryDirectory(prefix="kuplo-dev-", dir=output.parent) as temporary:
        app = Path(temporary) / "Kuplo Dev.app"
        resources = app / "Contents/Resources"
        macos = app / "Contents/MacOS"
        macos.mkdir(parents=True)
        resources.mkdir()

        binary = app.parent / "Kuplo.bin"
        run("xcrun", "swiftc", CORE / "desktop/Kuplo.swift", "-parse-as-library", "-O",
            "-target", "arm64-apple-macos13.0", "-o", binary,
            "-framework", "AppKit", "-framework", "WebKit")
        # Sign and verify outside the bundle: codesign refuses a bundle whose
        # resources are absolute symlinks into the checkout, and verification
        # of a binary inside that bundle fails for the same reason.
        run("codesign", "--force", "--sign", "-", binary)
        run("codesign", "--verify", "--strict", binary)
        shutil.copy2(binary, macos / "Kuplo")

        # Everything executable or replaceable points at the live checkout.
        (resources / "Agentcore").symlink_to(CORE, target_is_directory=True)
        (resources / "python").symlink_to(python_home, target_is_directory=True)
        (resources / "bin").mkdir()
        (resources / "bin/node").symlink_to(node)

        build_app_icon(temporary, resources)
        for name in ("LICENSE", "THIRD-PARTY-NOTICES.md"):
            if (REPO / name).is_file():
                shutil.copy2(REPO / name, resources / name)
        (resources / "versions.json").write_text(json.dumps({
            "kuplo": full, "dev": True, "source": str(REPO),
            "python": subprocess.check_output([str(python), "--version"], text=True).strip(),
            "node": subprocess.check_output([str(node), "--version"], text=True).strip(),
        }, indent=2) + "\n")

        info = {
            "CFBundleIdentifier": "com.kuplo.desktop.dev",
            "CFBundleExecutable": "Kuplo",
            "CFBundleName": "Kuplo Dev",
            "CFBundleDisplayName": "Kuplo Dev",
            "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": short,
            "CFBundleVersion": full.split("+dev.")[-1].replace("-", ".") or "1",
            "CFBundleIconFile": "AppIcon",
            "LSMinimumSystemVersion": "13.0",
            "NSHighResolutionCapable": True,
            "NSSupportsAutomaticGraphicsSwitching": True,
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
            "NSHumanReadableCopyright": "Kuplo development build",
        }
        with (app / "Contents/Info.plist").open("wb") as handle:
            plistlib.dump(info, handle)

        if output.exists():
            shutil.rmtree(output)
        app.rename(output)

    print(f"Built {output}")
    print(f"  source: {REPO}")
    print(f"  data:   ~/.KuploDev (override with KUPLO_HOME)")
    if args.install:
        target = DEFAULT_INSTALL
        check = subprocess.run(["pgrep", "-f", f"{target}/Contents/MacOS/Kuplo"], capture_output=True, text=True)
        if check.returncode == 0:
            raise SystemExit("Kuplo Dev 正在运行，请先退出再安装")
        if target.exists():
            shutil.rmtree(target)
        subprocess.run(["ditto", str(output), str(target)], check=True)
        print(f"Installed {target}")


if __name__ == "__main__":
    main()
