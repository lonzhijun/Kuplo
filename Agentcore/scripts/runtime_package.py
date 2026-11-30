"""Select the SDK release's installed dependency closure without pruning dev installs.

All ordinary packages retain their declared dependencies, installed optional
dependencies and peers, including dynamic imports and native/resource payloads.
Only the audited multiprofile DSH launcher uses a narrower dependency set.
"""
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import shutil


LAUNCHER = '@deepseek-ai/dsh'
# Audited imports in every lib/*.js launcher chunk, including plugin commands
# and config dumps. Other profile bundles in its manifest are not SDK imports.
LAUNCHER_IMPORTS = (
    '@deepseek-ai/dsh-app-boot', '@deepseek-ai/dsh-home-paths', 'commander',
    '@deepseek-ai/dsh-official-bundles', '@deepseek-ai/dsh-http-proxy',
    '@deepseek-ai/dsh-launch-environment', '@deepseek-ai/dsh-cmdline',
    '@deepseek-ai/dsh-plugin-manager', '@deepseek-ai/dsh-atomic-write',
)
LAUNCHER_VERSION = '0.2.2-rc.1'
LAUNCHER_DIGEST = 'a03f1d625f3cbd9a82cc082a17248b17332581fde895b4cf79f066c930d943bb'


def read_manifest(package):
    return json.loads((package / 'package.json').read_text())


def installed_packages(modules):
    """Inventory actual npm package locations, including nested versions."""
    if not modules.is_dir():
        return
    for item in sorted(modules.iterdir()):
        if item.name.startswith('.'):
            continue
        candidates = sorted(item.iterdir()) if item.name.startswith('@') and item.is_dir() else [item]
        for package in candidates:
            if (package / 'package.json').is_file():
                yield package
                yield from installed_packages(package / 'node_modules')


class RuntimePlan:
    def __init__(self, modules, roots, *, launcher_imports=None):
        self.modules = Path(modules).absolute()
        self.roots = list(roots)
        self.reasons = {}
        self.selected = set()
        self.optional_missing = []
        queue = deque()
        for name in self.roots:
            package = self.resolve(self.modules.parent, name)
            if package is None:
                raise ValueError(f'Missing runtime root: {name}')
            queue.append((package, 'release root'))
        while queue:
            package, reason = queue.popleft()
            if package in self.selected:
                continue
            self.selected.add(package)
            self.reasons[package] = reason
            manifest = read_manifest(package)
            if package == self.modules / LAUNCHER and launcher_imports is not None:
                required = dict.fromkeys(launcher_imports, '*')
                optional = {}
            else:
                optional = manifest.get('optionalDependencies', {})
                required = {**{name: version for name, version in manifest.get('peerDependencies', {}).items()
                               if not manifest.get('peerDependenciesMeta', {}).get(name, {}).get('optional')},
                            **manifest.get('dependencies', {})}
                required = {name: version for name, version in required.items() if name not in optional}
                optional = {**{name: version for name, version in manifest.get('peerDependencies', {}).items()
                               if manifest.get('peerDependenciesMeta', {}).get(name, {}).get('optional')}, **optional}
            for name in {**required, **optional}:
                dependency = self.resolve(package, name)
                if dependency is None:
                    if name in required:
                        raise ValueError(f'Missing dependency {name} required by {manifest["name"]}')
                    self.optional_missing.append({'importer': manifest['name'], 'name': name})
                else:
                    queue.append((dependency, f'dependency of {manifest["name"]}'))

    def resolve(self, importer, name):
        # Follow Node's nearest-node_modules resolution; never use developer
        # dependencies outside the supplied distribution as a hidden fallback.
        if not name or name.startswith(('.', '/')) or '..' in name.split('/'):
            raise ValueError(f'Invalid package name: {name}')
        directory = importer
        while directory.is_relative_to(self.modules.parent):
            candidate = directory / 'node_modules' / name
            if (candidate / 'package.json').is_file():
                return candidate
            if directory == self.modules.parent:
                break
            directory = directory.parent
        return None

    @staticmethod
    def ignore(directory, names):
        return {name for name in names if name == 'node_modules' or name == '__pycache__'
                or name == '.DS_Store' or name.endswith(('.map', '.pyc'))
                or ((Path(directory) / name).is_symlink() and not (Path(directory) / name).exists())}

    def copy_to(self, destination):
        destination = Path(destination)
        if destination.exists():
            raise ValueError(f'Release module destination must be new: {destination}')
        destination.mkdir(parents=True)
        for package in sorted(self.selected):
            target = destination / package.relative_to(self.modules)
            shutil.copytree(package, target, symlinks=False, ignore=self.ignore, dirs_exist_ok=True)
        # Relative aliases must stay aliases: copying an ESM entry into .bin
        # changes import.meta.url and breaks its sibling imports after relocation.
        module_dirs = {self.modules, *(p.parent if not p.parent.name.startswith('@') else p.parent.parent for p in self.selected)}
        for modules in sorted(module_dirs):
            bins = modules / '.bin'
            if not bins.is_dir():
                continue
            for alias in sorted(bins.iterdir()):
                if not alias.is_symlink():
                    raise ValueError(f'Unreviewed non-symlink npm bin: {alias}')
                resolved = alias.resolve()
                owner = next((p for p in sorted(self.selected, key=lambda p: len(p.parts), reverse=True)
                              if resolved.is_relative_to(p.resolve())), None)
                if owner is not None:
                    target = destination / alias.relative_to(self.modules)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    entry = destination / owner.relative_to(self.modules) / resolved.relative_to(owner.resolve())
                    target.symlink_to(os.path.relpath(entry, target.parent))

    def report(self):
        packages = []
        for package in installed_packages(self.modules):
            before = after = maps = 0
            for directory, dirs, files in os.walk(package):
                dirs[:] = [name for name in dirs if name != 'node_modules']
                for name in files:
                    path = Path(directory) / name
                    if not path.is_file():
                        continue
                    size = path.stat().st_size
                    before += size
                    if name.endswith('.map'):
                        maps += size
                    if name not in self.ignore(directory, [name]):
                        after += size
            manifest = read_manifest(package)
            selected = package in self.selected
            packages.append({'path': package.relative_to(self.modules).as_posix(),
                'name': manifest['name'], 'version': manifest.get('version'),
                'action': 'retain' if selected else 'exclude',
                'reason': self.reasons.get(package, 'outside SDK profile and audited launcher dependency closure'),
                'source_bytes': before, 'release_bytes': after if selected else 0,
                'source_map_bytes': maps})
        return {'roots': self.roots, 'launcher_version': LAUNCHER_VERSION,
                'launcher_digest': LAUNCHER_DIGEST, 'launcher_imports': LAUNCHER_IMPORTS,
                'policy': 'Keep ordinary runtime dependencies, peers, optional packages, types, licenses and assets; omit source maps and SDK-unreachable packages.',
                'packages': packages, 'optional_missing': self.optional_missing,
                'source_package_bytes': sum(p['source_bytes'] for p in packages),
                'release_package_bytes': sum(p['release_bytes'] for p in packages)}


def sdk_plan(modules, bundles):
    launcher = Path(modules) / LAUNCHER
    digest = hashlib.sha256()
    for path in sorted((launcher / 'lib').rglob('*.js')):
        digest.update(path.relative_to(launcher / 'lib').as_posix().encode() + b'\0' + path.read_bytes() + b'\0')
    if read_manifest(launcher).get('version') != LAUNCHER_VERSION or digest.hexdigest() != LAUNCHER_DIGEST:
        raise ValueError('DSH launcher changed; repeat its dependency audit before producing a reduced package')
    return RuntimePlan(modules, [LAUNCHER, *bundles], launcher_imports=LAUNCHER_IMPORTS)


def copy_runtime(source, destination, bundles):
    plan = sdk_plan(Path(source) / 'node_modules', bundles)
    destination = Path(destination)
    destination.mkdir(parents=True)
    for name in ('package.json', 'package-lock.json'):
        if (Path(source) / name).is_file():
            shutil.copy2(Path(source) / name, destination / name)
    plan.copy_to(destination / 'node_modules')
    return plan.report()
