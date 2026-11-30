"""Release selection must preserve Node resolution, not just startup imports."""
import importlib.util
import json
from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest


class RuntimePackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.modules = self.root / 'runtime/node_modules'
        self.modules.mkdir(parents=True)
        spec = importlib.util.spec_from_file_location('runtime_package', Path(__file__).parents[2] / 'scripts/runtime_package.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def package(self, name, **fields):
        path = self.modules / name
        path.mkdir(parents=True, exist_ok=True)
        (path / 'package.json').write_text(json.dumps({'name': name, 'version': '1.0.0', **fields}))
        (path / 'index.js').write_text('module.exports = 42;')
        return path

    def test_closure_keeps_dynamic_dependencies_peers_and_installed_optional_packages(self):
        self.package('app', dependencies={'dynamic': '*'}, peerDependencies={'peer': '*'}, optionalDependencies={'native': '*', 'absent': '*'})
        for name in ('dynamic', 'peer', 'native', 'unused'):
            self.package(name)
        plan = self.module.RuntimePlan(self.modules, ['app'])
        self.assertEqual({p.name for p in plan.selected}, {'app', 'dynamic', 'peer', 'native'})
        self.assertEqual(plan.reasons[self.modules / 'dynamic'], 'dependency of app')

    def test_nested_versions_are_selected_from_their_actual_importer(self):
        self.package('app', dependencies={'child': '*'})
        self.package('child', dependencies={'versioned': '*'})
        self.package('versioned')
        nested = self.package('child/node_modules/versioned', dependencies={'leaf': '*'})
        leaf = self.package('leaf')
        plan = self.module.RuntimePlan(self.modules, ['app'])
        self.assertIn(nested, plan.selected)
        self.assertIn(leaf, plan.selected)
        self.assertNotIn(self.modules / 'versioned', plan.selected)

    def test_missing_required_dependency_fails_before_copy(self):
        self.package('app', dependencies={'missing': '*'})
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.module.RuntimePlan(self.modules, ['app'])

    def test_required_dependency_is_not_downgraded_by_optional_peer_metadata(self):
        self.package('app', dependencies={'missing': '*'}, peerDependencies={'missing': '*'},
                     peerDependenciesMeta={'missing': {'optional': True}})
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.module.RuntimePlan(self.modules, ['app'])

    def test_launcher_exception_does_not_apply_to_unaudited_nested_copies(self):
        self.package('@deepseek-ai/dsh')
        self.package('app', dependencies={'@deepseek-ai/dsh': '*'})
        nested = self.package('app/node_modules/@deepseek-ai/dsh', dependencies={'missing': '*'})
        data = json.loads((nested / 'package.json').read_text())
        data['name'] = '@deepseek-ai/dsh'
        (nested / 'package.json').write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.module.RuntimePlan(self.modules, ['@deepseek-ai/dsh', 'app'], launcher_imports=[])

    def test_copy_retains_runtime_assets_types_licenses_and_only_needed_bins(self):
        app = self.package('app')
        self.package('unused')
        for name in ('native.node', 'worker.ts', 'index.d.ts', 'LICENSE', 'index.js.map'):
            (app / name).write_text('asset')
        bins = self.modules / '.bin'
        bins.mkdir()
        (bins / 'app').symlink_to('../app/index.js')
        (bins / 'unused').symlink_to('../unused/index.js')
        output = self.root / 'release/node_modules'
        plan = self.module.RuntimePlan(self.modules, ['app'])
        plan.copy_to(output)
        for name in ('native.node', 'worker.ts', 'index.d.ts', 'LICENSE'):
            self.assertTrue((output / 'app' / name).is_file(), name)
        self.assertFalse((output / 'app/index.js.map').exists())
        self.assertTrue((output / '.bin/app').is_file())
        self.assertFalse((output / '.bin/unused').exists())
        self.assertFalse((output / 'unused').exists())

    def test_changed_launcher_cannot_silently_use_old_dependency_audit(self):
        self.package('@deepseek-ai/dsh')
        with self.assertRaisesRegex(ValueError, 'audit'):
            self.module.sdk_plan(self.modules, ['@deepseek-ai/dsh-base'])

    @unittest.skipUnless(shutil.which('node'), 'Node required for real executable resolution')
    def test_relocated_bin_keeps_relative_imports_working(self):
        app = self.package('app', type='module')
        (app / 'index.js').write_text('import {answer} from "./sibling.js"; console.log(answer);')
        (app / 'sibling.js').write_text('export const answer = 42;')
        (self.modules / '.bin').mkdir()
        (self.modules / '.bin/app').symlink_to('../app/index.js')
        output = self.root / 'release/node_modules'
        self.module.RuntimePlan(self.modules, ['app']).copy_to(output)
        moved = self.root / 'moved modules'
        output.rename(moved)
        result = subprocess.run(['node', str(moved / '.bin/app')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '42')
