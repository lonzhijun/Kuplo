"""Browser navigation keeps the app shell; iframe documents stay independent."""
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from test_overview import server


class ShellHTTPTests(unittest.TestCase):
    def setUp(self):
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.base = 'http://127.0.0.1:' + str(self.http.server_port)

    def test_top_level_routes_serve_shell_but_frames_serve_page(self):
        for path, title in [('/', '新任务'), ('/autopilot', '值班工位'), ('/bots', 'bot-compose'),
                            ('/rules', 'goal-form'), ('/discovery', 'brief'),
                            ('/static/workbench.html?view=library', 'document-body')]:
            with self.subTest(path=path):
                with urlopen(Request(self.base + path, headers={'Sec-Fetch-Dest': 'document'})) as r:
                    self.assertIn('id="app-content"', r.read().decode())
                with urlopen(Request(self.base + path, headers={'Sec-Fetch-Dest': 'iframe'})) as r:
                    body = r.read().decode()
                    self.assertNotIn('id="app-content"', body)
                    self.assertIn(title, body)
