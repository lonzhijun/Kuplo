"""The resource page must render inside the shell, rather than download."""
from http.server import ThreadingHTTPServer
import threading
import unittest
from urllib.request import urlopen
from test_overview import server


class WorkbenchHTTPTests(unittest.TestCase):
    def test_resource_page_is_served_as_html(self):
        http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            with urlopen(f'http://127.0.0.1:{http.server_port}/static/workbench.html?view=library') as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get_content_type(), 'text/html')
                self.assertIn(b'/static/workbench.js', response.read())
        finally:
            http.shutdown()
            http.server_close()
            worker.join()
