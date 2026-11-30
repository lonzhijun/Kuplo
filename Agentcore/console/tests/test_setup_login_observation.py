"""Setup may observe a login handoff, but cannot switch tabs or clear others."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).parents[1]))
from browser_workspace import BrowserWorkspace


class SetupLoginObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.browser=BrowserWorkspace(Path(self.tmp.name),cli=[])
        self.expected={'chat_id':None,'task_id':'inbox-setup:one'}
        self.browser.update(state='waiting_for_user',handoff_chat=None,handoff_task='inbox-setup:one',handoff_url='https://example.com/inbox')

    def test_current_login_page_is_only_read_and_background_tab_is_not_selected(self):
        with patch.object(self.browser,'invoke',side_effect=['- 0: (current) [Inbox](https://example.com/inbox)','{"kind":"login"}']) as driver:
            self.assertEqual(self.browser.observe_setup_page(self.expected,'() => ({kind:"login"})')['output'],'{"kind":"login"}')
            self.assertEqual([c.args[0] for c in driver.call_args_list],['tab-list','eval'])
        with patch.object(self.browser,'invoke',side_effect=['- 0: [Inbox](https://example.com/inbox)\n- 1: (current) [Other](https://example.org)','{"kind":"login"}']) as driver:
            self.assertEqual(self.browser.observe_setup_page(self.expected,'() => ({kind:"login"})')['output'],'{"kind":"login"}')
            self.assertEqual([c.args[0] for c in driver.call_args_list],['tab-list','run-code'])
        self.assertEqual(self.browser.status()['state'],'waiting_for_user')

    def test_closed_tab_can_clear_only_matching_setup_handoff(self):
        with patch.object(self.browser,'invoke',return_value='- 0: (current) [Other](https://example.org)'):
            self.assertEqual(self.browser.observe_setup_page(self.expected,'read only'),{'closed':True})
        self.assertFalse(self.browser.clear_setup_handoff({'chat_id':None,'task_id':'inbox-setup:changed'}))
        self.assertTrue(self.browser.clear_setup_handoff(self.expected))
        self.assertEqual(self.browser.status()['state'],'ready')
        self.browser.update(state='waiting_for_user',handoff_chat='user-chat',handoff_task='inbox-setup:one')
        self.assertFalse(self.browser.clear_setup_handoff({'chat_id':'user-chat','task_id':'inbox-setup:one'}))
