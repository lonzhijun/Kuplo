"""Desktop services choose their own port, stay local, and stop cleanly."""
import base64
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class DesktopServiceTests(unittest.TestCase):
    def test_private_service_port_single_instance_and_graceful_exit(self):
        launcher = Path(__file__).parents[1] / 'launch.py'
        self.assertTrue(launcher.exists(), 'The desktop needs an owned service lifecycle')
        with tempfile.TemporaryDirectory() as tmp:
            ready = Path(tmp) / 'service.json'
            env = {k:v for k,v in os.environ.items() if not k.startswith(('CREATOROPS_', 'CONSOLE_', 'DSH_', 'KUPLO_'))}
            env.update(KUPLO_HOME=tmp, KUPLO_READY_FILE=str(ready), CONSOLE_PASSWORD='test-private-token')
            env['KUPLO_DESKTOP'] = '1'
            env['KUPLO_LEGACY_CORE'] = str(Path(tmp) / 'empty-install')
            command = [sys.executable, str(launcher), '--port', '0']
            with tempfile.TemporaryFile(mode='w+') as log:
                proc = subprocess.Popen(command, env=env, stdout=log, stderr=log)
                try:
                    deadline = time.monotonic() + 15
                    while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(.05)
                    log.seek(0)
                    self.assertTrue(ready.exists(), log.read())
                    metadata = json.loads(ready.read_text())
                    self.assertEqual(metadata['pid'], proc.pid)
                    self.assertNotIn('password', metadata)
                    self.assertTrue(metadata['url'].startswith('http://127.0.0.1:'))
                    self.assertNotIn(':0/', metadata['url'])
                    with self.assertRaises(HTTPError) as error:
                        urlopen(metadata['url'] + 'api/overview')
                    self.assertEqual(error.exception.code, 401)
                    error.exception.close()
                    header = 'Basic ' + base64.b64encode(b':test-private-token').decode()
                    with urlopen(Request(metadata['url'] + 'api/overview', headers={'Authorization':header})) as response:
                        self.assertEqual(json.load(response)['metrics']['needsHuman'], 0)
                    rules = Path(tmp) / 'product/AGENTS.md'
                    rules.write_text('active version')
                    second = subprocess.run([sys.executable, str(launcher.with_name('server.py')), '--port', '0'], env=env, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(second.returncode, 0, 'A second process must not open the same data')
                    self.assertTrue(ready.exists(), 'A rejected second launch must not erase the first service')
                    self.assertEqual(rules.read_text(), 'active version', 'A rejected second launch must not alter active product files')
                    proc.send_signal(signal.SIGTERM)
                    self.assertEqual(proc.wait(timeout=15), 0)
                    self.assertFalse(ready.exists())
                    proc = subprocess.Popen(command, env=env, stdout=log, stderr=log)
                    deadline = time.monotonic() + 15
                    while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(.05)
                    self.assertTrue(ready.exists())
                    self.assertEqual(json.loads(ready.read_text())['url'], metadata['url'], 'Restart must keep the UI origin and local preferences')
                    proc.send_signal(signal.SIGTERM)
                    self.assertEqual(proc.wait(timeout=15), 0)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()
