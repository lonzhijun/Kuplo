"""An upgrade stages first and restores availability if migration fails."""
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class DesktopInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        self.app, self.destination = root / 'build/Kuplo.app', root / 'Applications/Kuplo.app'
        (self.app / 'Contents/MacOS').mkdir(parents=True)
        (self.app / 'Contents/MacOS/Kuplo').write_text('new executable')
        self.destination.mkdir(parents=True)
        (self.destination / 'version').write_text('previous')
        self.home, self.legacy = root / 'user-home', root / 'source/Agentcore'
        path = Path(__file__).parents[2] / 'scripts/install-desktop.py'
        spec = importlib.util.spec_from_file_location('desktop_installer', path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.arguments = ['install-desktop.py', '--app', str(self.app), '--destination', str(self.destination),
                          '--home', str(self.home), '--migrate-from', str(self.legacy)]

    def test_staging_failure_does_not_stop_the_existing_service(self):
        with patch('sys.argv', self.arguments), patch.object(self.module.subprocess, 'run'), \
             patch.object(self.module.shutil, 'copytree', side_effect=OSError('disk full')), \
             patch.object(self.module, 'legacy_service') as stop:
            with self.assertRaises(OSError):
                self.module.main()
            stop.assert_not_called()
        self.assertEqual((self.destination / 'version').read_text(), 'previous')

    def test_migration_failure_restores_app_and_restarts_legacy_service(self):
        browser = {'mode':'managed', 'disabled_by_user':False}
        def stop(core, port, context):
            context['browser'] = browser
            return browser
        with patch('sys.argv', self.arguments), patch.object(self.module.subprocess, 'run'), \
             patch.object(self.module, 'legacy_service', side_effect=stop), \
             patch.object(self.module, 'prepare', side_effect=OSError('migration failed')), \
             patch.object(self.module, 'restore_legacy') as restore:
            with self.assertRaises(OSError):
                self.module.main()
            restore.assert_called_once_with(self.legacy, self.home, 5400, browser)
        self.assertEqual((self.destination / 'version').read_text(), 'previous')
        self.assertFalse(any(self.destination.parent.glob('.Kuplo-install-*.app')))

    def test_rollback_bundle_stays_on_installation_filesystem(self):
        rename = Path.rename
        def same_volume(source, target):
            if source == self.destination and Path(target).parent != self.destination.parent:
                raise OSError(18, 'cross-device link')
            return rename(source, target)
        with patch('sys.argv', self.arguments), patch.object(self.module.subprocess, 'run'), \
             patch.object(self.module, 'legacy_service', return_value=None), \
             patch.object(self.module, 'prepare', return_value=SimpleNamespace()), \
             patch.object(Path, 'rename', same_volume), patch('builtins.print'):
            self.module.main()
        self.assertEqual((self.destination / 'Contents/MacOS/Kuplo').read_text(), 'new executable')
        backups = list(self.destination.parent.glob('.Kuplo-previous-*.app'))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / 'version').read_text(), 'previous')

    def test_recovery_restarts_a_real_service_against_the_old_stores(self):
        import json
        import shutil
        from urllib.request import urlopen
        core = Path(__file__).parents[2]
        (self.legacy / 'console').mkdir(parents=True)
        for source in (core / 'console').iterdir():
            if source.suffix in {'.py', '.js', '.mjs'}:
                shutil.copy2(source, self.legacy / 'console' / source.name)
        for folder in ('skills', 'templates', 'profiles'):
            shutil.copytree(core / folder, self.legacy / folder)
        (self.legacy / 'product').mkdir()
        shutil.copy2(core / 'product/AGENTS.md', self.legacy / 'product/AGENTS.md')
        (self.legacy / 'lib').symlink_to(core / 'lib', target_is_directory=True)
        self.home.mkdir()
        process = self.module.restore_legacy(self.legacy, self.home, 0, {'mode':'managed'})
        try:
            ready = json.loads((self.home / 'recovery/service.json').read_text())
            with urlopen(ready['url'] + 'api/overview', timeout=5) as response:
                self.assertEqual(json.load(response)['metrics']['needsHuman'], 0)
            self.assertTrue((self.legacy / 'console/.state/content/playbook.json').is_file())
        finally:
            process.terminate()
            self.assertEqual(process.wait(timeout=15), 0)

    def test_retry_recognizes_recovered_launch_entrypoint_and_checks_active_tasks(self):
        import io
        import json
        from subprocess import CompletedProcess
        calls = [CompletedProcess([], 0, stdout='123\n'),
                 CompletedProcess([], 0, stdout='python3 ' + str(self.legacy / 'console/launch.py'))]
        def response(request, timeout):
            path = request.full_url.rsplit('/', 1)[-1]
            return io.BytesIO(json.dumps({'items':[{'status':'running'}]} if path == 'chats' else {'config':{'on':False}}).encode())
        with patch.object(self.module.subprocess, 'run', side_effect=calls), \
             patch.object(self.module.urllib.request, 'urlopen', side_effect=response):
            with self.assertRaisesRegex(RuntimeError, '旧版还有任务'):
                self.module.legacy_service(self.legacy, 5400, {})
