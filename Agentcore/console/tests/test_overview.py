"""Duty toggle proxies the autopilot; shared server-module loader for the other tests."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from unittest.mock import patch

TMP = tempfile.TemporaryDirectory()
os.environ['CONSOLE_STATE'] = str(Path(TMP.name) / 'state')
os.environ['CREATOROPS_HOME'] = str(Path(TMP.name) / 'index')
spec = importlib.util.spec_from_file_location('console_server', Path(__file__).parents[1] / 'server.py')
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class DutyProxyTests(unittest.TestCase):
    def test_duty_status_mirrors_autopilot(self):
        snap = {'config': {'on': True}, 'status': 'watching', 'note': '', 'handled': 3}
        with patch.object(server.AUTOPILOT, 'snapshot', return_value=snap):
            duty = server.duty_status()
        self.assertTrue(duty['on'])
        self.assertEqual(duty['mode'], 'browser')
        self.assertEqual(duty['handled'], 3)

    def test_duty_endpoint_toggles_autopilot(self):
        snap = {'config': {'on': False}, 'status': 'off', 'note': '', 'handled': 0}
        http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            request = Request(f'http://127.0.0.1:{http.server_port}/api/duty', data=b'{"on": false}',
                              headers={'Content-Type': 'application/json'})
            with patch.object(server.AUTOPILOT, 'set_on') as set_on, \
                 patch.object(server.AUTOPILOT, 'snapshot', return_value=snap), urlopen(request) as response:
                result = json.load(response)
            set_on.assert_called_once_with(False)
            self.assertEqual(result['on'], False)
            self.assertEqual(result['mode'], 'browser')
        finally:
            http.shutdown(); http.server_close(); thread.join()


if __name__ == '__main__':
    unittest.main()
