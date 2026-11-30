from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
from test_overview import server
from creatorops.providers.browser import BrowserProvider
from creatorops.providers.base import ProviderUnavailable


class BrowserProviderTests(TestCase):
    def test_browser_capability_is_platform_independent_and_uses_session_state(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict('os.environ',{'CREATOROPS_BROWSER_STATE':tmp,'CREATOROPS_BROWSER':'0'}):
            provider=BrowserProvider()
            self.assertEqual(provider.platform,'mixed')
            self.assertFalse(provider.available())
            Path(tmp,'browser.json').write_text('{"state":"ready"}')
            self.assertTrue(provider.available())

    def test_generic_websites_require_observed_agent_actions_not_invented_candidates(self):
        with self.assertRaises(ProviderUnavailable):BrowserProvider().search({'platform':'x','keywords':['design']},10)
