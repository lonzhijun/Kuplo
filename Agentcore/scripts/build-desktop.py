#!/usr/bin/env python3
"""Reproducible macOS app assembly; never bundle user data or credentials.

Needs Xcode command-line tools, a relocatable python-build-standalone install,
Node, and the already installed (unchanged) DSH and Playwright dependencies.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import sys

from runtime_package import copy_runtime

CORE = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def copy(source, destination, *, follow_links=False):
    ignored = shutil.ignore_patterns('__pycache__', '*.pyc', '.DS_Store', '.env', '.state', 'tests')
    def exclude(directory, names):
        return set(ignored(directory, names)) | {name for name in names if (Path(directory) / name).is_symlink() and not (Path(directory) / name).exists()}
    # Browser and runtime packages use symlinks. Copy the files they point at so
    # the app can still launch Playwright after it is moved.
    shutil.copytree(source, destination, symlinks=not follow_links,
        ignore=exclude, dirs_exist_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', required=True, type=Path, help='Relocatable python3 executable (python-build-standalone)')
    parser.add_argument('--node', type=Path, default=Path(shutil.which('node') or 'node'))
    parser.add_argument('--output', type=Path, default=CORE / 'dist/Kuplo.app')
    parser.add_argument('--version', default='0.1.0')
    parser.add_argument('--zip', action='store_true')
    parser.add_argument('--dmg', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('macOS desktop builds require macOS and Xcode command-line tools')
    python = args.python.resolve()
    python_home = python.parent.parent
    if not (python_home / 'BUILD').exists():
        parser.error('--python must be a relocatable python-build-standalone distribution')
    node = args.node.resolve()
    for dependency in (CORE / 'runtime/node_modules/.bin/dsh', CORE / 'browser/node_modules/@playwright/cli/playwright-cli.js', node):
        if not dependency.is_file():
            parser.error(f'Missing build dependency: {dependency}')
    output = args.output.resolve()
    # MiSans is licensed for embedding but not for redistribution of the font
    # files themselves, so the woff2 files are not in the repository.
    fonts = CORE / 'console/static/fonts'
    absent = [name for name in ('MiSans-400.woff2', 'MiSans-500.woff2', 'MiSans-900.woff2') if not (fonts / name).is_file()]
    if absent:
        print(f'warning: {", ".join(absent)} missing from {fonts}; the app will fall back to system fonts. '
              'Get MiSans from https://hyperos.mi.com/font/en/ and drop the woff2 files there.', file=sys.stderr)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Assemble elsewhere: a failed build must leave the previous app usable.
    with tempfile.TemporaryDirectory(prefix='kuplo-build-', dir=output.parent) as temporary:
        app = Path(temporary) / 'Kuplo.app'
        resources = app / 'Contents/Resources'
        macos = app / 'Contents/MacOS'
        macos.mkdir(parents=True)
        resources.mkdir()
        run('xcrun', 'swiftc', CORE / 'desktop/Kuplo.swift', '-parse-as-library', '-O', '-target', 'arm64-apple-macos13.0', '-o', macos / 'Kuplo', '-framework', 'AppKit', '-framework', 'WebKit')
        # Only application modules and assets: console/ also holds legacy user data.
        console = resources / 'Agentcore/console'
        console.mkdir(parents=True)
        for pattern in ('*.py', '*.mjs', '*.js'):
            for module in (CORE / 'console').glob(pattern):
                shutil.copy2(module, console / module.name)
        copy(CORE / 'console/static', console / 'static')
        for folder in ('lib', 'skills', 'profiles', 'templates', 'browser'):
            copy(CORE / folder, resources / 'Agentcore' / folder, follow_links=folder in {'runtime', 'browser'})
        bundles = json.loads((CORE / 'profiles/sdk/package.json').read_text())['dsh']['profile']['bundles']
        audit = copy_runtime(CORE / 'runtime', resources / 'Agentcore/runtime', bundles)
        (resources / 'runtime-package-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
        # product/.dsh contains development symlinks. Bootstrap rebuilds them in ~/.Kuplo.
        (resources / 'Agentcore/product').mkdir()
        shutil.copy2(CORE / 'product/AGENTS.md', resources / 'Agentcore/product/AGENTS.md')
        copy(python_home, resources / 'python')
        (resources / 'bin').mkdir()
        shutil.copy2(node, resources / 'bin/node')
        shutil.copy2(CORE.parent / 'LICENSE', resources / 'LICENSE')
        shutil.copy2(CORE.parent / 'THIRD-PARTY-NOTICES.md', resources / 'THIRD-PARTY-NOTICES.md')
        # App icon from the 1024 Icon Composer export (logo/render_app_assets.py).
        iconset = Path(temporary) / 'AppIcon.iconset'
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                filename = f'icon_{size}x{size}' + ('@2x' if scale == 2 else '') + '.png'
                subprocess.run(['sips', '-z', str(size * scale), str(size * scale), str(CORE / 'console/static/art/kuplo-icon.png'), '--out', str(iconset / filename)], check=True, stdout=subprocess.DEVNULL)
        run('iconutil', '-c', 'icns', iconset, '-o', resources / 'AppIcon.icns')
        info = {'CFBundleIdentifier':'com.kuplo.desktop', 'CFBundleExecutable':'Kuplo',
                'CFBundleName':'Kuplo', 'CFBundleDisplayName':'Kuplo', 'CFBundlePackageType':'APPL',
                'CFBundleShortVersionString':args.version, 'CFBundleVersion':'1',
                'CFBundleIconFile':'AppIcon', 'LSMinimumSystemVersion':'13.0',
                'NSHighResolutionCapable':True, 'NSSupportsAutomaticGraphicsSwitching':True,
                'NSAppTransportSecurity':{'NSAllowsLocalNetworking':True},
                'NSHumanReadableCopyright':'Kuplo · MIT License'}
        with (app / 'Contents/Info.plist').open('wb') as handle:
            plistlib.dump(info, handle)
        versions = {'kuplo':args.version,
                    'harness':json.loads((CORE / 'runtime/node_modules/@deepseek-ai/dsh/package.json').read_text())['version'],
                    'python':subprocess.check_output([str(python), '--version'], text=True).strip(),
                    'node':subprocess.check_output([str(node), '--version'], text=True).strip()}
        (resources / 'versions.json').write_text(json.dumps(versions, indent=2) + '\n')
        run('codesign', '--force', '--deep', '--sign', '-', app)
        run('codesign', '--verify', '--deep', '--strict', app)
        # Check the bundled interpreter and node with no developer PATH.
        env = {'PATH':'/usr/bin:/bin', 'PYTHONNOUSERSITE':'1', 'PYTHONDONTWRITEBYTECODE':'1'}
        subprocess.run([str(resources / 'python/bin/python3'), '-c', 'import ssl, sqlite3, ctypes; print("bundled Python ok")'], env=env, check=True)
        subprocess.run([str(resources / 'bin/node'), '--version'], env=env, check=True)
        backup = output.with_suffix('.previous.app')
        if backup.exists():
            parser.error(f'Previous build backup already exists: {backup}; move it before rebuilding')
        if output.exists():
            output.rename(backup)
        try:
            app.rename(output)
        except BaseException:
            if backup.exists():
                backup.rename(output)
            raise
        if backup.exists():
            shutil.rmtree(backup)
    print(f'Built {output}')
    if args.zip:
        archive = output.parent / f'Kuplo-{args.version}-macOS-arm64.zip'
        run('ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', output, archive)
        with archive.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n')
        print(f'Archive {archive}')
    if args.dmg:
        image = output.parent / f'Kuplo-{args.version}-macOS-arm64.dmg'
        if image.exists():
            image.unlink()
        # 带背景与图标布局的磁盘映像走 dmgbuild；没装就退回到朴素版本。
        assets = Path(__file__).resolve().parent / 'dmg'
        styled = subprocess.run([
            sys.executable, '-m', 'dmgbuild',
            '-s', str(assets / 'settings.py'),
            '-D', f'app={output}',
            '-D', f'background={assets / "background.png"}',
            '-D', f'volume_icon={output / "Contents/Resources/AppIcon.icns"}',
            'Kuplo', str(image),
        ]).returncode == 0
        if not styled:
            print('warning: dmgbuild not installed; building a plain disk image. '
                  'Run `pip install dmgbuild` for the styled window with background art.',
                  file=sys.stderr)
            staging = output.parent / 'dmg-staging'
            if staging.exists():
                shutil.rmtree(staging)
            staging.mkdir()
            subprocess.run(['ditto', str(output), str(staging / 'Kuplo.app')], check=True)
            (staging / 'Applications').symlink_to('/Applications')
            run('diskutil', 'image', 'create', 'from', str(staging),
                '--volumeName', 'Kuplo', '--format', 'UDZO', str(image))
            shutil.rmtree(staging)
        with image.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        image.with_suffix('.dmg.sha256').write_text(f'{digest}  {image.name}\n')
        print(f'Disk image {image}')


if __name__ == '__main__':
    main()
