"""Public views share reads while keeping their response and failure contracts."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch
from test_overview import server


class StateProjectionTests(unittest.TestCase):
    def test_status_reads_browser_and_chat_list_once_for_consistent_views(self):
        browser = {'state': 'waiting_for_user', 'updated': 123, 'handoff_chat': 'one',
                   'handoff_task': 'login', 'handoff_url': 'https://example.com/login', 'message': 'Login'}
        chats = [{'id': 'one', 'status': 'waiting'}]
        with patch.object(server.BROWSER, 'status', return_value=browser) as read_browser, \
             patch.object(server.BROWSER, 'threads', return_value=[]), \
             patch.object(server.AGENT_CHAT, 'list', return_value=chats) as read_chats:
            value = server.app_status()
            self.assertEqual(value['errors'], {})
            read_browser.assert_called_once_with()
            read_chats.assert_called_once_with()
            self.assertEqual(value['overview']['browser'], value['browser'])
            self.assertTrue(value['chats']['items'][0]['browser_handoff'])
            self.assertEqual(value['duty']['browser_handoff']['task_id'], 'login')

    def test_status_matches_standalone_views_without_mutating_source_records(self):
        browser = {'state': 'ready', 'updated': 123}
        chats = [{'id': 'one', 'status': 'done'}]
        original = copy.deepcopy((browser, chats))
        with patch.object(server.BROWSER, 'status', return_value=browser), \
             patch.object(server.BROWSER, 'threads', return_value=[]), \
             patch.object(server.AGENT_CHAT, 'list', return_value=chats):
            expected = {'duty': server.AUTOPILOT.snapshot(), 'overview': server.browser_overview(),
                        'browser': server.BROWSER.status(), 'chats': server.agent_chats_snapshot(), 'errors': {}}
            self.assertEqual(server.app_status(), expected)
        self.assertEqual((browser, chats), original)

    def test_failed_overview_does_not_drop_other_views(self):
        with patch.object(server, 'browser_overview', side_effect=ValueError('overview offline')):
            value = server.app_status()
        self.assertEqual(value['errors'], {'overview': 'overview offline'})
        self.assertEqual(set(value), {'errors', 'duty', 'browser', 'chats'})

    def test_chat_list_failure_does_not_hide_overview_while_duty_is_on(self):
        with patch.dict(server.AUTOPILOT.config, {'on': True}), \
             patch.object(server.AGENT_CHAT, 'list', side_effect=ValueError('chats offline')):
            self.assertTrue(server.browser_overview()['duty']['on'])
            value = server.app_status()
        self.assertEqual(value['errors'], {'chats': 'chats offline'})
        self.assertTrue(value['overview']['duty']['on'])

    def test_shell_does_not_call_the_removed_child_computer_entry(self):
        shell = (Path(__file__).parents[1] / 'static/shell.js').read_text()
        self.assertNotIn('creatoropsOpenComputer', shell)
        self.assertFalse((Path(__file__).parents[1] / 'static/browser-rail.js').exists())
