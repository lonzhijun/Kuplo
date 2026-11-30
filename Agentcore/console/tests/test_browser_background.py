"""Managed background browsing retains login profiles and human takeover."""
import unittest
from unittest.mock import patch
import test_browser_workspace as fixtures


class BackgroundBrowserTests(unittest.TestCase):
    setUp = fixtures.BrowserWorkspaceTests.setUp

    def test_background_connection_uses_same_profile_without_visible_window(self):
        with patch.object(self.browser, 'invoke', wraps=self.browser.invoke) as invoke:
            self.browser.connect({'mode': 'managed', 'background': True, 'url': 'https://x.com/messages'}, wait=True)
            args = invoke.call_args_list[0].args[1]
            self.assertIn('--headed', args)
            config = __import__('json').loads((self.root/'state'/'browser-launch.config.json').read_text())
            self.assertFalse(config['browser']['launchOptions']['headless'])
            self.assertIn('--profile=' + str(self.root/'state'/'profile-chrome'), args)
            self.assertIn('--test-type', config['browser']['launchOptions']['args'])
            self.assertTrue(self.browser.status()['background'])

    def test_visible_handoff_and_resume_return_to_requested_background_mode(self):
        self.browser.connect({'mode': 'managed', 'background': True, 'url': 'https://x.com/messages'}, wait=True)
        self.browser.handoff({'chat_id': 'chat-a', 'task_id': 'verify-a', 'url': 'https://x.com/login'})
        focused=[]
        self.browser.focus_hook=lambda kind: focused.append(kind)
        with patch.object(self.browser, 'invoke', wraps=self.browser.invoke) as invoke:
            visible = self.browser.reopen_handoff({'chat_id': 'chat-a', 'task_id': 'verify-a'})
            opens = [call.args[1] for call in invoke.call_args_list if call.args[0] == 'open']
            self.assertEqual(opens, [])
            self.assertFalse(visible['background'])
            self.assertEqual(visible['state'], 'waiting_for_user')
            self.assertEqual(visible['owner'], 'chat-a')
            self.assertIn('present', focused)
            invoke.reset_mock()
            resumed = self.browser.resume(expected={'chat_id': 'chat-a', 'task_id': 'verify-a'})
            opens = [call.args[1] for call in invoke.call_args_list if call.args[0] == 'open']
            self.assertEqual(opens, [])
            self.assertTrue(resumed['background'])
            self.assertEqual(resumed['owner'], 'chat-a')

    def test_mode_switch_preserves_tabs_but_never_interrupts_active_task(self):
        self.browser.connect({'mode': 'managed', 'url': 'https://x.com/messages'}, wait=True)
        self.browser.command({'action': 'snapshot', 'chat_id': 'busy-task'})
        with self.assertRaises(ValueError):
            self.browser.set_background(True)
        self.browser.release_owner('busy-task')
        result = self.browser.set_background(True)
        self.assertTrue(result['background'])
        self.assertEqual([t['url'] for t in result['tabs']], ['https://x.com/messages', 'https://example.org/inbox'])

    def test_closed_background_browser_can_reopen_visible_handoff(self):
        self.browser.connect({'mode': 'managed', 'background': True, 'url': 'https://x.com/messages'}, wait=True)
        self.browser.handoff({'chat_id': 'chat-a', 'task_id': 'verify-a', 'url': 'https://x.com/login'})
        self.browser.invoke('close')
        result = self.browser.reopen_handoff({'chat_id': 'chat-a', 'task_id': 'verify-a'})
        self.assertFalse(result['background'])
        self.assertEqual(result['owner'], 'chat-a')
        self.assertEqual(result['state'], 'waiting_for_user')

    def test_relaunch_does_not_duplicate_tabs_restored_by_chrome(self):
        pages = ['https://example.org/inbox', 'https://example.org/other']
        def invoke(action, args=(), timeout=35):
            if action == 'tab-list':
                return '\n'.join(f'- {i}: {"(current) " if i == 1 else ""}[Tab]({url})' for i, url in enumerate(pages))
            if action == 'tab-close':
                pages.pop(int(args[0]))
            return ''
        self.browser.update(state='ready', mode='managed', browser='chrome')
        with patch.object(self.browser, 'invoke', side_effect=invoke), \
             patch.object(self.browser, '_open_managed', side_effect=lambda *args, **kwargs: pages.extend([pages[0], 'about:blank'])):
            result = self.browser._relaunch_managed(True)
        self.assertEqual([t['url'] for t in result['tabs']], ['https://example.org/inbox', 'https://example.org/other'])

    def test_managed_browser_defaults_to_background(self):
        self.browser.connect({'mode':'managed', 'url':'https://x.com/messages'}, wait=True)
        self.assertTrue(self.browser.status()['background'])

    def test_agent_cannot_keep_manual_window_in_foreground(self):
        self.browser.connect({'mode':'managed', 'background':False, 'url':'https://x.com/messages'}, wait=True)
        self.browser.command({'action':'snapshot', 'chat_id':'desk-send'})
        self.assertTrue(self.browser.status()['background'])
        self.assertTrue(self.browser.status()['background_preference'])

    def test_closed_background_browser_can_be_handed_back_after_restart(self):
        self.browser.connect({'mode':'managed','background':True,'url':'https://x.com/messages'},wait=True)
        self.browser.handoff({'chat_id':'chat-a','task_id':'verify-a','url':'https://x.com/messages'})
        self.browser.invoke('close')
        result=self.browser.resume(expected={'chat_id':'chat-a','task_id':'verify-a'})
        self.assertEqual(result['state'],'ready')
        self.assertEqual(result['owner'],'chat-a')
        self.assertTrue(result['background'])
        self.assertTrue(result['tabs'])

    def test_handoff_from_other_browser_profile_is_not_reopened_on_resume(self):
        from browser_workspace import BrowserClosed
        self.browser.update(state='ready',mode='managed',browser='chrome',background=True,
            parked_handoffs=[{'handoff_chat':'old','handoff_task':'old-task','handoff_url':'https://x.com/login','mode':'existing','browser':'msedge'}])
        with patch.object(self.browser,'invoke',side_effect=BrowserClosed("Browser 'creatorops' is not open")),patch.object(self.browser,'_relaunch_managed') as reopen:
            with self.assertRaisesRegex(ValueError,'浏览器'):
                self.browser.resume(expected={'chat_id':'old','task_id':'old-task'})
            reopen.assert_not_called()
