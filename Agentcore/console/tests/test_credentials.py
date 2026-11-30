import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from test_overview import server

class CredentialTests(TestCase):
    def test_outside_keys_do_not_configure_a_fresh_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict('os.environ',{'DSH_HOME':tmp,'DEEPSEEK_API_KEY':'stale-example-key'}, clear=False):
                self.assertNotIn('DEEPSEEK_API_KEY', server.dsh_env())
                self.assertFalse(server.setup_status()['model'])
