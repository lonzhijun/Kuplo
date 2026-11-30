"""Present the existing work browser; never launch or operate page content."""
from pathlib import Path
import tempfile
import sys
import threading
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).parents[1]))
from browser_workspace import BrowserWorkspace


class BrowserPresentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.browser = BrowserWorkspace(Path(self.tmp.name), cli=['fake-driver'])
        self.browser.update(state='waiting_for_user', mode='managed', background=True,
                            owner='task', handoff_task='login', handoff_chat='chat',
                            tabs=[{'current': True, 'url': 'https://example.com/login'}])
        self.bounds = {'left': 720, 'top': 24, 'width': 680, 'height': 860}

    def test_present_reuses_current_window_and_preserves_handoff_and_owner(self):
        self.browser.invoke = Mock(return_value='done')
        self.browser._reclaim_host = Mock()
        result = self.browser.present_beside(self.bounds)
        self.assertTrue(result['ok'])
        action, args = self.browser.invoke.call_args.args
        self.assertEqual(action, 'run-code')
        script = args[0]
        self.assertIn('Browser.getWindowForTarget', script)
        self.assertIn('Browser.setWindowBounds', script)
        self.assertIn('Page.bringToFront', script)
        self.assertNotIn('captureScreenshot', script)
        self.assertNotIn('Input.', script)
        state = self.browser.status()
        self.assertEqual((state['owner'], state['handoff_task'], state['handoff_chat']), ('task', 'login', 'chat'))
        self.assertEqual(state['state'], 'waiting_for_user')
        self.assertFalse(state['background'])

    def test_disconnected_button_does_not_open_a_browser(self):
        self.browser.update(state='disconnected', tabs=[])
        self.browser.invoke = Mock()
        self.assertFalse(self.browser.present_beside(self.bounds)['ok'])
        self.browser.invoke.assert_not_called()

    def test_driver_failure_is_reported_without_reconnecting(self):
        self.browser.invoke = Mock(side_effect=ValueError('closed'))
        self.assertFalse(self.browser.present_beside(self.bounds)['ok'])
        self.assertEqual(self.browser.invoke.call_count, 1)
        self.assertTrue(self.browser.status()['background'])

    def test_invalid_bounds_are_rejected_before_driver_use(self):
        self.browser.invoke = Mock()
        for bounds in [{}, {**self.bounds, 'width': 0}, {**self.bounds, 'left': float('nan')},
                       {**self.bounds, 'width': True}, {**self.bounds, 'height': '900'}]:
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                self.browser.present_beside(bounds)
        self.browser.invoke.assert_not_called()

    def test_present_restores_geometry_after_minimize(self):
        self.browser.invoke = Mock(return_value='done')
        self.browser.present_beside(self.bounds)
        script = self.browser.invoke.call_args.args[1][0]
        self.assertIn('windowState:"normal"', script)
        self.assertIn('setTimeout', script)
        self.assertEqual(script.count('Browser.getWindowForTarget'), 2)

    def test_window_state_probe_does_not_wait_for_page_actions(self):
        self.browser.invoke = Mock(return_value='{"windowId": 7, "windowState": "minimized"}')
        held, release = threading.Event(), threading.Event()
        def hold_commands():
            with self.browser.commands:
                held.set()
                release.wait(3)
        thread = threading.Thread(target=hold_commands, daemon=True)
        thread.start()
        self.assertTrue(held.wait(2))
        try:
            self.assertTrue(self.browser.window_state()['minimized'])
        finally:
            release.set()
            thread.join(3)

    def test_open_reuses_a_live_window(self):
        self.browser.update(state='ready', tabs=[{'current': True, 'url': 'https://example.com'}])
        self.browser._real_tabs = Mock(return_value=[{'url': 'https://example.com'}])
        self.browser.present_beside = Mock(return_value={'ok': True})
        self.assertEqual(self.browser.open_or_present(self.bounds), {'ok': True})
        target = self.browser.present_beside.call_args.args[0]
        self.assertEqual(target, self.bounds)

    def test_open_restores_the_last_managed_session(self):
        self.browser.update(state='ready', mode='managed', background=True,
                            tabs=[{'current': True, 'url': 'https://example.com/inbox'}])
        self.browser._real_tabs = Mock(side_effect=ValueError("Browser 'creatorops' is not open"))
        self.browser._relaunch_managed = Mock()
        self.browser.present_beside = Mock(return_value={'ok': True})
        with patch('Agentcore.console.browser_workspace.time.sleep'):
            self.assertTrue(self.browser.open_or_present(self.bounds)['ok'])
        self.assertEqual(self.browser.state['state'], 'ready')
        self.assertEqual(self.browser._relaunch_managed.call_args.kwargs['url'], 'https://example.com/inbox')
        self.assertEqual(self.browser.present_beside.call_count, 2)

    def test_open_uses_the_page_saved_before_the_poll_reset(self):
        self.browser.update(state='disconnected', mode='managed',
                            tabs=[{'current': True, 'url': 'https://example.com/saved'}])
        self.browser._real_tabs = Mock()
        self.browser._relaunch_managed = Mock()
        self.browser.present_beside = Mock(return_value={'ok': True})
        self.assertTrue(self.browser.open_or_present(self.bounds)['ok'])
        self.assertEqual(self.browser._relaunch_managed.call_args.kwargs['url'], 'https://example.com/saved')

    def test_open_without_a_saved_page_asks_to_connect(self):
        self.browser.update(state='disconnected', mode='managed', tabs=[])
        self.browser._real_tabs = Mock()
        result = self.browser.open_or_present(self.bounds)
        self.assertFalse(result['ok'])
        self.assertIn('设置', result['message'])
        self.browser._real_tabs.assert_not_called()

    def test_open_reports_restore_failure(self):
        self.browser._real_tabs = Mock(side_effect=ValueError("Browser 'creatorops' is not open"))
        self.browser._relaunch_managed = Mock(side_effect=ValueError('没有可恢复的收件箱页面，不会打开空白窗口。'))
        self.browser.present_beside = Mock()
        result = self.browser.open_or_present(self.bounds)
        self.assertFalse(result['ok'])
        self.assertIn('没有可恢复', result['message'])
        self.browser.present_beside.assert_not_called()

    def test_open_never_blocks_behind_agent_actions(self):
        self.browser.update(state='ready', tabs=[{'current': True, 'url': 'https://example.com'}])
        locked, release = threading.Event(), threading.Event()
        def worker():
            with self.browser.commands:
                locked.set()
                release.wait(2)
        thread = threading.Thread(target=worker)
        thread.start()
        self.assertTrue(locked.wait(1))
        self.browser._real_tabs = Mock()
        try:
            result = self.browser.open_or_present(self.bounds)
            self.assertFalse(result['ok'])
            self.assertIn('稍后', result['message'])
            self.browser._real_tabs.assert_not_called()
        finally:
            release.set()
            thread.join()

    def test_open_rejects_invalid_bounds_before_driver_use(self):
        self.browser._real_tabs = Mock()
        with self.assertRaises(ValueError):
            self.browser.open_or_present({**self.bounds, 'width': 0})
        self.browser._real_tabs.assert_not_called()

    def test_window_state_reports_the_minimized_window(self):
        self.browser.invoke = Mock(return_value='{"windowId": 7, "windowState": "minimized"}')
        self.assertEqual(self.browser.window_state(), {'ok': True, 'exists': True, 'minimized': True})
        script = self.browser.invoke.call_args.args[1][0]
        self.assertIn('Browser.getWindowForTarget', script)
        self.assertNotIn('setWindowBounds', script)

    def test_window_state_is_absent_without_a_connected_session(self):
        self.browser.update(state='disconnected', tabs=[])
        self.browser.invoke = Mock()
        self.assertEqual(self.browser.window_state(), {'ok': True, 'exists': False, 'minimized': False})
        self.browser.invoke.assert_not_called()

    def test_minimize_keeps_ownership_and_only_minimizes_the_window(self):
        self.browser.invoke = Mock(return_value='{"windowId": 7, "windowState": "minimized"}')
        result = self.browser.minimize_window()
        self.assertEqual(result, {'ok': True, 'exists': True, 'minimized': True})
        action, args = self.browser.invoke.call_args.args
        self.assertEqual(action, 'run-code')
        self.assertIn('Browser.setWindowBounds', args[0])
        self.assertIn('windowState: "minimized"', args[0])
        self.assertNotIn('Page.bringToFront', args[0])
        self.assertNotIn('Input.', args[0])
        state = self.browser.status()
        self.assertEqual((state['owner'], state['handoff_task'], state['background']), ('task', 'login', True))
        self.assertEqual(self.browser.window_state()['minimized'], True)
        self.assertEqual(self.browser.invoke.call_count, 1)

    def test_minimize_failure_is_reported_without_reconnecting(self):
        self.browser.invoke = Mock(side_effect=ValueError('closed'))
        self.assertFalse(self.browser.minimize_window()['ok'])
        self.assertEqual(self.browser.status()['state'], 'waiting_for_user')

    def test_inflight_browser_operation_is_not_interrupted(self):
        locked, release = threading.Event(), threading.Event()
        def worker():
            with self.browser.commands:
                locked.set()
                release.wait(2)
        thread = threading.Thread(target=worker)
        thread.start()
        self.assertTrue(locked.wait(1))
        self.browser.invoke = Mock()
        try:
            self.assertFalse(self.browser.present_beside(self.bounds)['ok'])
            self.browser.invoke.assert_not_called()
        finally:
            release.set()
            thread.join()
