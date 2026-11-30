"""Regressions from a drafted reply being reset and blocked by repeated scans."""
import copy
import time
import unittest
import tempfile
from pathlib import Path
import test_autopilot as fixtures
from autopilot import Autopilot


class CancellableChats(fixtures.FakeChats):
    def stop(self, cid):
        self.chats[cid]['status'] = 'stopped'


class SchedulerRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.browser, self.chats = fixtures.FakeBrowser(), CancellableChats()
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start,
                            chat_status=self.chats.status, browser=self.browser)
        self.ap.configure({'channels': [{'name': 'Instagram', 'url': 'https://www.instagram.com/direct/inbox/'}],
                           'pace': {'read_min': 0, 'read_max': 0, 'poll_min': 0, 'poll_max': 0}})
        self.ap.config['on'] = True
        self.addCleanup(lambda: self.ap.config.update(on=False))

    def make_ready(self):
        jid = self.dispatch([{'from': 'them', 'text': 'hello'}])['job']
        self.ap._tick_desks()
        self.ap.reply({'job': jid, 'action': 'reply', 'text': 'Hello back'})
        self.chats.finish(self.ap.jobs[jid]['worker'])  # Same desk must finish drafting before its send turn.
        return self.ap.jobs[jid]

    def dispatch(self, messages, **extra):
        return self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice', 'messages': messages, **extra})

    def test_identical_dispatch_keeps_ready_reply_worker_and_deadline(self):
        job = self.make_ready()
        before = copy.deepcopy(job)
        self.dispatch([{'from': 'them', 'text': 'hello', 'at': '2 minutes ago'}])
        self.assertEqual(job, before)

    def test_same_input_after_confirmed_send_does_not_create_another_reply(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.ap.sent({'job': job['id'], 'ok': True})
        result = self.dispatch([{'from': 'them', 'text': 'hello'}])
        self.assertTrue(result.get('ignored'))
        self.assertEqual(len(self.ap.jobs), 1)
        self.assertEqual(job['status'], 'sent')

    def test_new_message_invalidates_ready_draft_but_duplicate_does_not(self):
        job = self.make_ready()
        messages = [{'from': 'them', 'text': 'hello'}, {'from': 'them', 'text': 'Thursday instead'}]
        self.dispatch(messages)
        self.assertEqual(job['status'], 'queued')
        self.assertIsNone(job['reply'])
        self.ap._tick_desks()
        worker = job['worker']
        self.dispatch(messages)
        self.assertEqual(job['worker'], worker)
        self.assertEqual(job['status'], 'thinking')

    def test_repeated_same_text_is_new_when_it_is_an_additional_message(self):
        job = self.make_ready()
        self.dispatch([{'from': 'them', 'text': 'hello'}, {'from': 'them', 'text': 'hello'}])
        self.assertEqual(job['status'], 'queued')
        self.assertEqual(len(job['messages']), 2)

    def test_no_scan_or_probe_starts_during_ready_reply_delay(self):
        job = self.make_ready()
        job['send_after'] = time.time() + 30
        ch = self.ap.config['channels'][0]
        self.ap.watch[ch['id']] = {'wake_at': time.time() - 1, 'reason': 'changed'}
        self.ap.tick()
        self.assertIsNone(self.ap.run)
        self.assertEqual(self.browser.commands, [])

    def test_ready_reply_stops_read_only_scan_before_starting_sender(self):
        self.ap.stop_chat = self.chats.stop
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        self.browser.state['owner'] = scan
        job = self.make_ready()
        self.ap.tick()
        self.assertEqual(self.chats.status(scan), 'stopped')
        self.assertEqual(self.ap.run['kind'], 'send')
        self.assertEqual(job['status'], 'sending')

    def test_cancelled_scan_cannot_dispatch_late_results(self):
        self.ap.stop_chat = self.chats.stop
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        self.make_ready()
        self.ap.tick()
        result = self.ap.dispatch({'chat_id': scan, 'channel': 'Instagram', 'recipient': 'bob',
                                   'messages': [{'from': 'them', 'text': 'late scan'}]})
        self.assertTrue(result.get('ignored'))
        self.assertNotIn('Instagram:bob', self.ap.conversations)

    def test_scan_yield_waits_for_runtime_to_stop(self):
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        stops = []
        def stopping(cid):
            stops.append(cid)
            self.chats.chats[cid]['status'] = 'stopping'
        self.ap.stop_chat = stopping
        job = self.make_ready()
        self.ap.tick()
        self.assertEqual(stops, [scan])
        self.assertNotEqual(job['status'], 'sending')
        self.chats.chats[scan]['status'] = 'stopped'
        self.ap.tick()
        self.assertEqual(self.ap.run['kind'], 'send')

    def test_human_browser_handoff_is_never_preempted(self):
        self.ap.stop_chat = self.chats.stop
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        self.browser.state.update(state='waiting_for_user', owner=scan)
        job = self.make_ready()
        self.ap.tick()
        self.assertEqual(self.chats.status(scan), 'running')
        self.assertEqual(job['status'], 'ready')

    def test_user_owned_browser_is_never_preempted_for_ready_reply(self):
        user = self.chats.start('user task', 'User')['id']
        self.browser.state['owner'] = user
        job = self.make_ready()
        self.ap.tick()
        self.assertEqual(self.chats.status(user), 'running')
        self.assertEqual(job['status'], 'ready')
        self.assertEqual(self.ap.status, 'waiting')

    def test_sender_progress_tracks_real_browser_steps_and_ignores_other_tasks(self):
        job = self.make_ready()
        self.ap._start_send([job])
        sender = self.ap.run['chat_id']
        self.assertEqual(self.ap.snapshot()['queue'][0]['send_phase'], 'checking')
        self.ap.browser_progress('other-task', 'type-human', ['e1', job['reply']])
        self.assertEqual(job['send_phase'], 'checking')
        self.ap.browser_progress(sender, 'type-human', ['e1', job['reply']])
        self.assertEqual(job['send_phase'], 'typing')
        self.ap.browser_progress(sender, 'type-human', ['e1', job['reply']], completed=True)
        self.assertEqual(job['send_phase'], 'ready_to_submit')
        self.ap.browser_progress(sender, 'press', ['Enter'])
        self.assertEqual(job['send_phase'], 'submitting')
        self.ap.browser_progress(sender, 'press', ['Enter'], completed=True)
        self.assertEqual(job['send_phase'], 'confirming')

    def test_interrupted_scan_resumes_after_ready_reply_finishes(self):
        self.ap.stop_chat = self.chats.stop
        channel = self.ap.config['channels'][0]
        self.ap._start_scan(channel, 'test')
        job = self.make_ready()
        self.ap.tick()
        sender = self.ap.run['chat_id']
        self.ap.sent({'job': job['id'], 'ok': True})
        self.chats.finish(sender)
        self.ap.tick()
        self.assertEqual(self.ap.run['kind'], 'scan')
        self.assertIn('继续', self.ap.run['reason'])

    def test_new_message_while_thinking_stops_stale_worker(self):
        self.ap.stop_chat = self.chats.stop
        job_id = self.dispatch([{'from': 'them', 'text': 'hello'}])['job']
        self.ap._tick_desks()
        old_worker = self.ap.jobs[job_id]['worker']
        self.dispatch([{'from': 'them', 'text': 'hello'}, {'from': 'them', 'text': 'Thursday instead'}])
        self.assertEqual(self.chats.status(old_worker), 'stopped')
        self.assertEqual(self.ap.jobs[job_id]['status'], 'queued')
        self.ap.reply({'job': job_id, 'chat_id': old_worker, 'action': 'reply', 'text': 'stale'})
        self.assertIsNone(self.ap.jobs[job_id].get('reply'))

    def test_confirmed_input_is_not_repeated_after_old_jobs_are_pruned(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.ap.sent({'job': job['id'], 'ok': True})
        self.ap.jobs.clear()
        result = self.dispatch([{'from': 'them', 'text': 'hello'}])
        self.assertTrue(result.get('ignored'))
        self.assertEqual(self.ap.jobs, {})

    def test_parked_handoff_is_not_cancelled_for_ready_reply(self):
        self.ap.stop_chat = self.chats.stop
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        self.browser.state.update(parked_handoffs=[{'handoff_chat': scan}], owner='user-task')
        job = self.make_ready()
        self.ap.tick()
        self.assertEqual(self.chats.status(scan), 'running')
        self.assertEqual(job['status'], 'ready')

    def test_verified_scan_can_dispatch_after_original_run_has_finished(self):
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        scan = self.ap.run['chat_id']
        self.browser.state.update(state='waiting_for_user', owner=scan)
        self.chats.finish(scan)
        self.ap.tick()
        self.assertIsNone(self.ap.run)
        self.browser.state.update(state='ready', owner=scan)
        self.chats.chats[scan]['status'] = 'running'
        result = self.dispatch([{'from': 'them', 'text': 'after verification'}], chat_id=scan)
        self.assertIn('job', result)
        self.assertEqual(self.ap.jobs[result['job']]['status'], 'queued')

    def test_search_enter_is_not_reported_as_sending_a_reply(self):
        job = self.make_ready()
        self.ap._start_send([job])
        sender = self.ap.run['chat_id']
        self.ap.browser_progress(sender, 'press', ['Enter'])
        self.ap.browser_progress(sender, 'press', ['Enter'], completed=True)
        self.assertEqual(job['send_phase'], 'checking')
        self.ap.browser_progress(sender, 'type-human', ['e1', 'search for alice'])
        self.assertEqual(job['send_phase'], 'checking')

    def test_auto_reconnect_always_uses_background_even_after_manual_visible_window(self):
        from unittest.mock import patch
        self.browser.state.update(state='disconnected', mode='managed')
        with patch.object(self.browser, 'connect', wraps=self.browser.connect) as connect:
            self.ap._browser_ready()
            self.assertTrue(connect.call_args.args[0]['background'])
            self.browser.state.update(state='disconnected', background_preference=False)
            self.ap._browser_ready()
            self.assertTrue(connect.call_args.args[0]['background'])

    def test_loading_older_history_does_not_rewrite_same_current_exchange(self):
        current = [{'from': 'me', 'text': 'Would you like the menu?'}, {'from': 'them', 'text': 'Who are you?'}]
        jid = self.dispatch(current)['job']
        self.ap._tick_desks()
        self.ap.reply({'job': jid, 'action': 'reply', 'text': 'We are the studio'})
        before = copy.deepcopy(self.ap.jobs[jid])
        self.dispatch([{'from': 'them', 'text': 'older shared post'}, *current])
        self.assertEqual(self.ap.jobs[jid], before)
