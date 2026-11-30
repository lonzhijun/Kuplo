"""User decisions, missing contacts and bounded per-conversation sending."""
import time
import unittest
from unittest.mock import patch
import test_autopilot as fixtures


class UserControlTests(unittest.TestCase):
    setUp = fixtures.AutopilotTests.setUp
    tearDown = fixtures.AutopilotTests.tearDown
    # Reuse fixtures, not the inherited pipeline suite.
    def ready(self):
        result = self.ap.dispatch({'channel': 'Instagram', 'recipient': 'Alice', 'messages': [{'from': 'them', 'text': 'hello'}]})
        job = self.ap.jobs[result['job']]
        job.update(status='thinking')
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'Hi Alice'})
        return job

    def test_missing_contact_stops_without_retry_and_records_choice(self):
        job = self.ready()
        self.ap._start_send([job])
        actor = self.ap.run['chat_id']
        self.ap.observe_send_result(actor, 'snapshot', {'output': '搜索 Alice\n未搜索到相关内容'})
        self.assertEqual(job['status'], 'handoff')
        self.assertEqual(job['blocker'], 'contact_not_found')
        self.assertFalse(self.ap.browser_actor_allowed(actor))
        self.assertIn('全局搜索', self.ap.handoffs()[0]['reason'])
        self.assertTrue(self.ap.sent({'job': job['id'], 'chat_id': actor, 'ok': True})['ignored'])

    def test_no_results_after_submit_remains_uncertain(self):
        job = self.ready()
        self.ap._start_send([job])
        job['send_phase'] = 'confirming'
        self.ap.observe_send_result(self.ap.run['chat_id'], 'snapshot', {'output': '未搜索到相关内容'})
        self.assertEqual(job['status'], 'sending')

    def test_user_note_requeues_refused_job_in_same_conversation(self):
        job = self.ready()
        job.update(status='skipped')
        self.ap.conversations[job['key']].update(status='handoff')
        self.ap.resolve(job['key'], 'active', note='改成询问营业时间')
        self.assertEqual(job['status'], 'queued')
        self.assertIn('改成询问营业时间', self.ap.desk_prompt(job))

    def test_defer_and_ignore_cancel_pending_work_and_survive_reload(self):
        job = self.ready()
        self.ap.resolve(job['key'], 'paused', decision='ignore')
        self.assertEqual(job['status'], 'cancelled')
        self.assertEqual(self.ap.conversations[job['key']]['resolution'], 'ignore')
        self.assertEqual(self.ap.handoffs(), [])
        self.assertTrue(self.ap.dispatch({'channel':'Instagram','recipient':'Alice','messages':[{'from':'them','text':'hello'}]})['skipped'])

    def test_global_search_requires_explicit_user_decision(self):
        job = self.ready()
        job.update(status='handoff', blocker='contact_not_found')
        self.ap.conversations[job['key']]['status'] = 'handoff'
        self.ap.resolve(job['key'], 'active', decision='search_global')
        self.assertEqual(job['status'], 'queued')
        self.assertEqual(job['search_scope'], 'global')

    def test_send_resumes_correspondents_session(self):
        job = self.ready()
        with patch.object(self.ap, 'start_chat', wraps=self.chats.start) as start:
            self.ap._start_send([job])
        self.assertEqual(start.call_args.kwargs['session_key'], job['key'])

    def test_send_times_out_quickly_and_revokes_late_commands(self):
        job = self.ready()
        self.ap._start_send([job])
        actor = self.ap.run['chat_id']
        self.ap.run['started'] = time.time() - 181
        self.assertFalse(self.ap._browser_run_busy())
        self.assertEqual(job['status'], 'handoff')
        self.assertFalse(self.ap.browser_actor_allowed(actor))

    def test_stop_and_takeover_does_not_wait_for_browser_command_lock(self):
        from types import SimpleNamespace
        from test_overview import server
        job = self.ready()
        self.ap._start_send([job])
        actor = self.ap.run['chat_id']
        browser = SimpleNamespace(status=lambda: {'state': 'working', 'owner': actor, 'tabs': []},
                                  update=lambda **values: values)
        with patch.object(server, 'BROWSER', browser), patch.object(server, 'AUTOPILOT', self.ap), \
             patch.object(server.AGENT_CHAT, 'stop'):
            result = server.take_user_control()
        self.assertFalse(self.ap.config['on'])
        self.assertFalse(self.ap.browser_actor_allowed(actor))
        self.assertEqual(result['state'], 'waiting_for_user')
        self.assertIsNone(result['owner'])
        self.assertTrue(self.ap.update_conversation({'chat_id':actor,'recipient':'Alice','channel':'Instagram','status':'active'})['ignored'])

    def test_busy_drafting_session_is_not_started_twice(self):
        job = self.ready()
        worker = self.chats.start('draft', title='Alice')['id']
        job['worker'] = worker
        self.ap._start_send([job])
        self.assertIsNone(self.ap.run)
        self.assertEqual(job['status'], 'ready')

    def test_late_missing_contact_report_does_not_erase_uncertain_submission(self):
        job = self.ready()
        self.ap._start_send([job])
        job['send_phase'] = 'confirming'
        result = self.ap.sent({'job':job['id'], 'ok':False, 'blocker':'contact_not_found'})
        self.assertTrue(result['requires_check'])
        self.assertEqual(job['send_phase'], 'confirming')
        self.ap.resolve(job['key'])
        self.assertEqual(job['status'], 'handoff')
