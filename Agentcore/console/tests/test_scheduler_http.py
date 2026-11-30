"""Browser progress and scan identity cross the HTTP/helper boundaries."""
import importlib.util
import io
import json
import os
from pathlib import Path
import unittest
from unittest.mock import call, patch
from test_overview import server


class SchedulerHTTPTests(unittest.TestCase):
    def test_browser_command_reports_progress_only_for_the_command_actor(self):
        body = {'chat_id': 'sender-a', 'action': 'type-human', 'args': ['e1', 'Hello']}
        with patch.object(server.BROWSER, 'status', return_value={'state': 'ready'}), \
             patch.object(server.AGENT_CHAT, 'get', side_effect=ValueError('missing')), \
             patch.object(server.BROWSER, 'command', return_value={'ok': True}), \
             patch.object(server.AUTOPILOT, 'browser_progress', create=True) as progress:
            self.assertEqual(server.browser_command(body), {'ok': True})
            self.assertEqual(progress.call_args_list, [
                call('sender-a', 'type-human', ['e1', 'Hello']),
                call('sender-a', 'type-human', ['e1', 'Hello'], completed=True)])

    def test_failed_browser_command_does_not_leave_typing_status(self):
        body = {'chat_id': 'sender-a', 'action': 'press', 'args': ['Enter']}
        with patch.object(server.BROWSER, 'status', return_value={'state': 'ready'}), \
             patch.object(server.AGENT_CHAT, 'get', side_effect=ValueError('missing')), \
             patch.object(server.BROWSER, 'command', side_effect=ValueError('closed')), \
             patch.object(server.AUTOPILOT, 'browser_progress', create=True) as progress:
            with self.assertRaises(ValueError):
                server.browser_command(body)
            self.assertEqual(progress.call_args_list[-1], call('sender-a', 'press', ['Enter'], failed=True))

    def test_workflow_dispatch_carries_scan_identity(self):
        path = Path(__file__).parents[2] / 'skills' / 'creator-outreach' / 'workflow.py'
        spec = importlib.util.spec_from_file_location('scheduler_workflow', path)
        workflow = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(workflow)
        with patch.dict(os.environ, {'CREATOROPS_AGENT_CHAT_ID': 'scan-a'}), \
             patch.object(workflow.urllib.request, 'urlopen', return_value=io.BytesIO(b'{"ok":true}')) as request:
            workflow.run('duty-dispatch', {'recipient': 'alice'})
            self.assertEqual(json.loads(request.call_args.args[0].data)['chat_id'], 'scan-a')

    def test_agent_browser_start_defaults_to_background(self):
        import tempfile
        from browser_workspace import BrowserWorkspace
        with tempfile.TemporaryDirectory() as root:
            browser = BrowserWorkspace(Path(root), cli=[])
            with patch.object(server, 'BROWSER', browser), \
                 patch.object(server.AGENT_CHAT, 'get', return_value={'status': 'running'}), \
                 patch.object(browser, 'connect', return_value={'state': 'ready'}) as connect:
                server.start_task_browser({'chat_id': 'agent-a', 'url': 'https://example.org/inbox'})
                self.assertTrue(connect.call_args.args[0]['background'])
