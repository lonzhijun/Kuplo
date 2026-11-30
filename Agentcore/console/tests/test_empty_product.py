"""A new installation must not inherit personal data."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_overview import server

class EmptyProductTests(unittest.TestCase):
    def test_fresh_config_has_no_business_identity(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'CREATOROPS_CONFIG':tmp+'/config.json'}):
            config=server.workspace_config.load()
            for field in ('brand','city','sender','offer'):
                self.assertEqual(config[field], '')
