import json
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request,urlopen
from unittest.mock import patch
from test_overview import server
from test_onboarding import Browser
from onboarding import Onboarding


class OnboardingHTTPTests(unittest.TestCase):
    def test_first_run_status_connect_scan_and_finish_use_real_routes(self):
        with tempfile.TemporaryDirectory() as root:
            browser=Browser();browser.s['state']='disconnected'
            ap=server.Autopilot(Path(root)/'ap',start_chat=lambda *a,**k:None,chat_status=lambda _: 'done',browser=browser)
            setup=Onboarding(Path(root)/'setup',browser=browser,autopilot=ap)
            with patch.object(server,'ONBOARDING',setup):
                http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
                thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
                try:
                    def request(path,body=None):
                        with urlopen(Request(f'http://127.0.0.1:{http.server_port}'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})) as response:return json.load(response)
                    self.assertTrue(request('/api/onboarding')['should_open'])
                    self.assertEqual(request('/api/onboarding/connect',{})['browser']['state'],'ready')
                    request('/api/onboarding/inbox',{'url':'https://example.com/messages/inbox'})
                    setup.worker.join(4)
                    self.assertEqual(request('/api/onboarding')['scan']['state'],'ready')
                    with self.assertRaises(Exception):
                        request('/api/onboarding',{'action':'complete','brand':'later'})
                    setup.model_ready=lambda: True
                    finished=request('/api/onboarding',{'action':'complete','brand':'later'})
                    self.assertTrue(finished['completed'])
                    self.assertEqual(finished['missing'],[])
                    self.assertFalse(ap.config['on'])
                finally:http.shutdown();http.server_close();thread.join()
