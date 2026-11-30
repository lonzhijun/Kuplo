#!/usr/bin/env python3
"""Render the Kuplo app brand assets from the vector mascot in logo/icon-composer.

The artwork of record is the 1024x1024 SVG set in ``logo/icon-composer``:

    mascot-layer.svg             colour, transparent
    mascot-layer-halo.svg        colour + white keyline (reads on dark UI)
    mascot-layer-mono-halo.svg   monochrome + white keyline (app icon)

Outputs (all written next to the app that serves them):

    Agentcore/console/static/art/kuplo-mark.png         512  UI brand mark
    Agentcore/console/static/art/assistant-avatar.png   512  supervisor avatar
    Agentcore/console/static/art/kuplo-favicon.png       64  browser tab icon
    Agentcore/console/static/art/kuplo-icon.png        1024  AppIcon.icns source

The app icon follows ``logo/kuplo.icon`` (the Icon Composer bundle the owner
signed off on): solid white plate, monochrome halo layer, artwork nudged left
by 36 points. Only the raster export is done here; the .icns is assembled by
Agentcore/scripts/build-desktop.py.

Usage:
    python3 logo/render_app_assets.py                 # write into the app
    python3 logo/render_app_assets.py --preview DIR    # write previews only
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
ARTWORK = ROOT / "logo/icon-composer"
DEFAULT_OUT = ROOT / "Agentcore/console/static/art"

# logo/kuplo.icon: the mascot layer sits 36 points left of the icon centre.
ICON_SHIFT_X = -36
# macOS app icon grid: the rounded square fills the canvas, corner radius 185.4/1024.
ICON_RADIUS = 185.4
ICON_BACKGROUND = "#ffffff"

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


def icon_page(svg: Path, size: int, shift: float) -> str:
    """White rounded plate + the artwork, matching logo/kuplo.icon."""
    return f"""<!doctype html><meta charset="utf-8">
<style>
html, body {{ margin: 0; width: {size}px; height: {size}px; background: transparent; }}
.plate {{ position: absolute; inset: 0; background: {ICON_BACKGROUND};
         border-radius: {ICON_RADIUS / 1024 * size:.3f}px; }}
.art {{ position: absolute; inset: 0; display: grid; place-items: center;
       transform: translate({shift / 1024 * size:.3f}px, 0); }}
.art img {{ display: block; width: {size}px; height: {size}px;
           filter: drop-shadow(0 {10 / 1024 * size:.3f}px {18 / 1024 * size:.3f}px rgba(0,0,0,.16))
                   drop-shadow(0 {2 / 1024 * size:.3f}px {4 / 1024 * size:.3f}px rgba(0,0,0,.10)); }}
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
    colour = ARTWORK / "mascot-layer.svg"
    halo = ARTWORK / "mascot-layer-halo.svg"
    mono_halo = ARTWORK / "mascot-layer-mono-halo.svg"
    for svg in (colour, halo, mono_halo):
        if not svg.exists():
            raise SystemExit(f"missing artwork: {svg}")

    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)

        # UI brand mark and supervisor avatar: the halo version reads on both
        # #FFFFFF cards and the #191919 dark theme, the keyline is invisible on light.
        raw = work / "mark@1024.png"
        render(art_page(halo, 1024), 1024, 1024, raw, work)
        downscale(raw, 512, out / "kuplo-mark.png")
        shutil.copy2(out / "kuplo-mark.png", out / "assistant-avatar.png")

        # App icon: white plate + monochrome halo layer, as in logo/kuplo.icon.
        icon = work / "icon@1024.png"
        render(icon_page(mono_halo, 1024, ICON_SHIFT_X), 1024, 1024, icon, work)
        shutil.copy2(icon, out / "kuplo-icon.png")

        # Favicon: same composition, supersampled then reduced so 16 px stays clean.
        factor = max(1, args.supersample)
        big = work / "favicon-big.png"
        render(icon_page(mono_halo, 64 * factor, ICON_SHIFT_X * factor), 64 * factor, 64 * factor, big, work)
        downscale(big, 64, out / "kuplo-favicon.png")

        # Colour icon preview for docs: useful when comparing against the mono plate.
        if args.preview:
            render(icon_page(halo, 1024, ICON_SHIFT_X), 1024, 1024, out / "preview-icon-colour.png", work)

    for name in ("kuplo-mark.png", "assistant-avatar.png", "kuplo-favicon.png", "kuplo-icon.png"):
        path = out / name
        with Image.open(path) as image:
            print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {image.size[0]}x{image.size[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
