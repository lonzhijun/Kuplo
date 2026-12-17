#!/usr/bin/env python3
"""Render Kupo from logo/kupo.mjs. Use --preview DIR for an isolated export.

Requires Node and headless Chrome. The app loads the generated scene SVGs
directly. Render a still mark for the app icon, favicon and navigation.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ARTWORK = ROOT / "logo/kupo.mjs"
DEFAULT_OUT = ROOT / "Agentcore/console/static/art"

# macOS app icon grid: 824px plate on the 1024px canvas, corner radius 185.4/1024.
ICON_RADIUS = 185.4
ICON_BACKGROUND = "linear-gradient(155deg, #669aff 0%, #336bf1 48%, #204cd3 100%)"

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)


def chrome() -> str:
    override = os.environ.get("KUPLO_CHROME")
    if override:
        return override
    for path in CHROME_CANDIDATES:
        if Path(path).exists():
            return path
    raise SystemExit("Chrome not found; set KUPLO_CHROME=/path/to/chrome")


def render(html: str, width: int, height: int, out: Path, work: Path) -> None:
    """Screenshot one HTML document at an exact pixel size, transparent background."""
    page = work / f"page-{out.stem}.html"
    page.write_text(html, encoding="utf-8")
    profile = work / f"profile-{out.stem}"
    subprocess.run(
        [
            chrome(),
            "--headless",
            "--no-sandbox",
            "--disable-breakpad",
            "--disable-crash-reporter",
            "--disable-gpu",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--default-background-color=00000000",
            f"--user-data-dir={profile}",
            f"--window-size={width},{height}",
            f"--screenshot={out}",
            page.as_uri(),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if not out.exists():
        raise SystemExit(f"Chrome did not write {out}")


def art_page(svg: Path, size: int) -> str:
    return f"""<!doctype html><meta charset="utf-8">
<style>
html, body {{ margin: 0; width: {size}px; height: {size}px; background: transparent; }}
img {{ display: block; width: {size}px; height: {size}px; }}
</style><img src="{svg.as_uri()}">
"""


def icon_page(svg: Path, size: int) -> str:
    """Inset the silhouette inside the rounded plate."""
    return f"""<!doctype html><meta charset="utf-8">
<style>
html, body {{ margin: 0; width: {size}px; height: {size}px; background: transparent; }}
.plate {{ position: absolute; inset: 9.765625%; background: {ICON_BACKGROUND};
         border-radius: {ICON_RADIUS / 1024 * size:.3f}px; }}
.art {{ position: absolute; inset: 0; display: grid; place-items: center;
       transform: scale({.82 * 824/1024}); }}
.art img {{ display: block; width: {size}px; height: {size}px;
           filter: drop-shadow(0 {10 / 1024 * size:.3f}px {18 / 1024 * size:.3f}px rgba(12,28,94,.26))
                   drop-shadow(0 {2 / 1024 * size:.3f}px {4 / 1024 * size:.3f}px rgba(12,28,94,.14)); }}
</style>
<div class="plate"></div><div class="art"><img src="{svg.as_uri()}"></div>
"""


def downscale(source: Path, size: int, out: Path) -> None:
    with Image.open(source) as image:
        image = image.convert("RGBA")
        image.resize((size, size), Image.LANCZOS).save(out, optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--preview", type=Path, help="write previews here instead")
    parser.add_argument("--supersample", type=int, default=4, help="render factor for small sizes")
    args = parser.parse_args()

    out = args.preview or args.out
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", ARTWORK, out / "kupo"], check=True)
    mark = ROOT / "logo/kuplo.svg"
    if out.resolve() == DEFAULT_OUT.resolve():
        shutil.copy2(mark, out.parent / "logo.svg")

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        raw = work / "mark@1024.png"
        render(art_page(mark, 1024), 1024, 1024, raw, work)
        if out.resolve() == DEFAULT_OUT.resolve():
            shutil.copy2(raw, ROOT / "logo/kuplo.icon/Assets/kuplo-cat.png")
        downscale(raw, 512, out / "kuplo-mark.png")
        shutil.copy2(out / "kuplo-mark.png", out / "assistant-avatar.png")

        icon = work / "icon@1024.png"
        render(icon_page(mark, 1024), 1024, 1024, icon, work)
        shutil.copy2(icon, out / "kuplo-icon.png")

        size = 64 * max(1, args.supersample)
        big = work / "favicon-big.png"
        render(art_page(mark, size), size, size, big, work)
        downscale(big, 64, out / "kuplo-favicon.png")

    for name in ("kuplo-mark.png", "assistant-avatar.png", "kuplo-favicon.png", "kuplo-icon.png"):
        path = out / name
        with Image.open(path) as image:
            print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {image.size[0]}x{image.size[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
