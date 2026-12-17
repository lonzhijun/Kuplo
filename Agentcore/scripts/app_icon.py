"""Use the checked-in Kuplo artwork for both macOS bundles."""
from pathlib import Path
import subprocess


def build_app_icon(temporary, resources):
    source = Path(__file__).resolve().parents[1] / 'console/static/art/kuplo-icon.png'
    iconset = Path(temporary) / 'AppIcon.iconset'
    iconset.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            filename = f'icon_{size}x{size}' + ('@2x' if scale == 2 else '') + '.png'
            subprocess.run(['sips', '-z', str(size * scale), str(size * scale), str(source), '--out', str(iconset / filename)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['iconutil', '-c', 'icns', iconset, '-o', resources / 'AppIcon.icns'], check=True)
