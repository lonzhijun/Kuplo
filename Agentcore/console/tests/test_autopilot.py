"""Autopilot pipeline: watch → scan → parallel desks → paced send, with fakes."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import Autopilot, normalize_snapshot, _iso, WORKER_LIMIT, BROWSER_RUN_LIMIT  # noqa: E402


class FakeBrowser:
    def __init__(self):
        self.state = {'state': 'ready', 'owner': None, 'mode': 'managed'}
        self.inbox = 'Inbox\nalice · hi there · 2m'
        self.commands = []

    def status(self):
        return dict(self.state)

    def command(self, body):
        self.commands.append(body)
        if self.state.get('owner') and self.state['owner'] != body.get('chat_id'):
            raise ValueError('busy')
        self.state['owner'] = body.get('chat_id')
        return {'output': self.inbox if body['action'] == 'snapshot' else ''}

    def release_owner(self, actor):
        if self.state.get('owner') == actor:
            self.state['owner'] = None

    def connect(self, body, wait=False):
        self.state['state'] = 'ready'


class FakeChats:
    def __init__(self):
        self.chats = {}

    def start(self, prompt, title, session_key=None):
        cid = f'chat-{len(self.chats) + 1}'
        self.chats[cid] = {'id': cid, 'prompt': prompt, 'title': title, 'status': 'running'}
        return self.chats[cid]

    def status(self, cid):
        if cid not in self.chats:
            raise ValueError('missing')
        return self.chats[cid]['status']

    def stop(self, cid):
        self.chats[cid]['status'] = 'stopped'

    def finish(self, cid):
        self.chats[cid]['status'] = 'done'


class AutopilotTests(unittest.TestCase):
    def test_manual_control_has_an_explicit_handback_in_duty_snapshot(self):
        self.ap.config['on'] = True
        self.browser.state.update(state='waiting_for_user',handoff_task='manual-takeover',handoff_chat=None,handoff_url=None)
        self.assertFalse(self.ap._browser_ready())
        snap=self.ap.snapshot()
        self.assertEqual(snap['status'],'paused')
        self.assertEqual(snap['browser_handoff']['kind'],'browser_control')
        self.assertIn('交还',snap['note'])
        with self.assertRaisesRegex(ValueError,'交还'):
            self.ap.wake()
        self.browser.state.update(state='ready',handoff_task=None)
        self.assertEqual(self.ap.snapshot()['status'],'watching')
        self.assertIsNone(self.ap.snapshot()['browser_handoff'])

    def test_website_handoff_keeps_its_target_and_requires_explicit_handback(self):
        self.ap.config['on'] = True
        self.browser.state.update(state='waiting_for_user',handoff_task='verify',handoff_chat='chat-one',handoff_url='https://example.com/login',message='请完成网站登录')
        snap=self.ap.snapshot()
        self.assertEqual(snap['status'],'blocked')
        self.assertEqual(snap['browser_handoff']['url'],'https://example.com/login')
        self.assertEqual(snap['browser_handoff']['chat_id'],'chat-one')
        self.assertIn('交还',snap['note'])
        self.browser.state.update(state='ready',handoff_task=None,handoff_url=None)
        self.assertTrue(self.ap._browser_ready())
        self.assertIsNone(self.ap.snapshot()['browser_handoff'])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.browser, self.chats = FakeBrowser(), FakeChats()
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start, chat_status=self.chats.status, browser=self.browser)
        self.ap.configure({'channels': [{'name': 'Instagram', 'url': 'https://www.instagram.com/direct/inbox/'}],
                           'pace': {'read_min': 0, 'read_max': 0, 'poll_min': 0, 'poll_max': 0}, 'workers': 4,
                           'goal': '约到店体验'})
        self.ap.config['on'] = True  # drive tick() by hand instead of the thread

    def tearDown(self):
        self.ap.config['on'] = False
        self.tmp.cleanup()

    def scan_until_started(self):
        for _ in range(4):
            self.ap.tick()
            if self.ap.run:
                return self.ap.run
            time.sleep(3.1)  # first wake is 3s after the first probe
        self.fail('scan did not start')

    def test_handoff_priority_is_for_display_and_survives_reload(self):
        for name, urgent in [('alice', True), ('bob', 'false'), ('cara', False)]:
            result = self.ap.dispatch({'channel': 'Instagram', 'recipient': name, 'url': f'https://ig/{name}',
                                       'messages': [{'from': 'them', 'text': '今天能确定时间吗？'}]})
            job = self.ap.jobs[result['job']]
            job['status'] = 'thinking'
            self.assertIn('"urgent"', self.ap.desk_prompt(job))
            self.ap.reply({'job': job['id'], 'action': 'handoff', 'reason': '等确认',
                           'severity': 'must' if name == 'alice' else 'review', 'urgent': urgent})
        self.ap.config['on'] = False
        self.ap._persist()
        restored = Autopilot(Path(self.tmp.name), start_chat=self.chats.start, chat_status=self.chats.status,
                             browser=self.browser, autostart=False)
        self.assertEqual({h['recipient']: (h['tier'], h['urgent']) for h in restored.handoffs()},
                         {'alice': ('must', True), 'bob': ('review', False), 'cara': ('review', False)})
        self.assertFalse(self.browser.commands)

    def test_snapshot_noise_does_not_count_as_change(self):
        a = normalize_snapshot('alice · hi [ref=e12] · 2m ago')
        b = normalize_snapshot('alice · hi [ref=e98] · 5m ago')
        self.assertEqual(a, b)
        self.assertNotEqual(a, normalize_snapshot('alice · new message · 5m ago'))

    def test_full_cycle_parallel_desks_then_paced_send(self):
        run = self.scan_until_started()
        self.assertEqual(run['kind'], 'scan')
        self.assertIn('值班长', self.chats.chats[run['chat_id']]['title'])
        # The duty lead dispatches five conversations.
        for name in ['alice', 'bob', 'cara', 'dan', 'eve']:
            self.ap.dispatch({'channel': 'Instagram', 'recipient': name, 'url': f'https://ig/{name}',
                              'messages': [{'from': 'them', 'text': f'hi from {name}'}]})
        self.chats.finish(run['chat_id'])
        self.ap.tick()
        snap = self.ap.snapshot()
        thinking = [d for d in snap['desks'] if d['job']]
        self.assertEqual(len(thinking), 4, 'four desks work at once')
        self.assertEqual(sum(j['status'] == 'queued' for j in snap['queue']), 1, 'fifth waits for a free desk')
        # Desks never get the browser.
        worker = thinking[0]['job']['worker']
        self.assertTrue(self.ap.is_worker(worker))
        # Desk 1 replies, desk 2 hands off, desk 3 marks achieved.
        jobs = [d['job']['id'] for d in thinking]
        self.ap.reply({'job': jobs[0], 'action': 'reply', 'text': 'Hi dear, which day suits you?', 'stage': '询问日期', 'summary': '对方想合作'})
        self.ap.reply({'job': jobs[1], 'action': 'handoff', 'reason': '要求退款'})
        self.ap.reply({'job': jobs[2], 'action': 'achieved'})
        for j in jobs[:3]:
            self.chats.finish(self.ap.jobs[j]['worker'])
        self.ap.tick()
        snap = self.ap.snapshot()
        self.assertTrue(any(h['recipient'] == 'bob' for h in self.ap.handoffs()))
        self.assertEqual(self.ap.conversations['Instagram:alice']['stage'], '询问日期')
        # The ready reply is sent by one browser run.
        self.assertEqual(self.ap.run['kind'], 'send')
        send_prompt = self.chats.chats[self.ap.run['chat_id']]['prompt']
        self.assertIn('Hi dear, which day suits you?', send_prompt)
        self.assertIn('type-human', send_prompt)
        self.ap.sent({'job': jobs[0], 'ok': True})
        self.assertEqual(self.ap.jobs[jobs[0]]['status'], 'sent')
        self.assertEqual(self.ap.handled, 1)
        self.assertEqual(self.ap.conversations['Instagram:alice']['last_sent'], 'Hi dear, which day suits you?')

    def test_new_message_while_queued_merges_and_requeue_returns_to_desk(self):
        self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice', 'messages': [{'from': 'them', 'text': 'hi'}]})
        r = self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice', 'messages': [{'from': 'them', 'text': 'hi'}, {'from': 'them', 'text': 'are you there?'}]})
        self.assertTrue(r['merged'])
        job = self.ap.jobs[r['job']]
        self.assertEqual(len(job['messages']), 2)
        job.update(status='sending', reply='x')
        self.ap.sent({'job': job['id'], 'requeue': True, 'messages': [{'from': 'them', 'text': 'new'}]})
        self.assertEqual(job['status'], 'queued')

    def test_handoff_conversations_are_not_taken_back_and_allowlist_is_respected(self):
        self.ap.update_conversation({'channel': 'Instagram', 'recipient': 'zoe', 'handoff_reason': '投诉'})
        self.assertIn('skipped', self.ap.dispatch({'channel': 'Instagram', 'recipient': 'zoe', 'messages': [{'from': 'them', 'text': '?'}]}))
        self.ap.configure({'audience': 'allowlist', 'allowlist': '@ryan, mia'})
        self.assertIn('skipped', self.ap.dispatch({'channel': 'Instagram', 'recipient': 'bob', 'messages': [{'from': 'them', 'text': 'hi'}]}))
        self.assertIn('job', self.ap.dispatch({'channel': 'Instagram', 'recipient': 'Ryan', 'messages': [{'from': 'them', 'text': 'hi'}]}))

    def test_silent_desk_is_retried_then_handed_off(self):
        r = self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice', 'messages': [{'from': 'them', 'text': 'hi'}]})
        self.ap._tick_desks()
        job = self.ap.jobs[r['job']]
        self.chats.finish(job['worker'])
        self.ap._tick_desks()     # retried on a new desk session
        self.assertEqual(job['status'], 'thinking')
        self.chats.finish(job['worker'])
        self.ap._tick_desks()
        self.assertEqual(job['status'], 'handoff')

    def test_outside_hours_no_browser_work(self):
        self.ap.configure({'hours': {'enabled': True, 'start': '03:00', 'end': '03:01'}})
        self.ap.tick()
        self.assertIsNone(self.ap.run)
        self.assertEqual(self.ap.status, 'sleeping')

    def make_ready(self, name='alice'):
        jid = self.ap.dispatch({'channel': 'Instagram', 'recipient': name,
                                'messages': [{'from': 'them', 'text': 'hello'}]})['job']
        self.ap._tick_desks()
        self.ap.reply({'job': jid, 'action': 'reply', 'text': 'Hello back'})
        self.chats.finish(self.ap.jobs[jid]['worker'])  # Same desk must finish drafting before its send turn.
        return self.ap.jobs[jid]

    def test_paused_conversation_does_not_start_worker_or_send(self):
        job = self.make_ready()
        self.ap.resolve(job['key'], 'paused')
        self.ap.tick()
        self.assertNotEqual(job['status'], 'sending')
        job.update(status='queued', worker=None)
        self.ap._tick_desks()
        self.assertEqual(job['status'], 'queued')

    def test_changed_audience_and_disabled_channel_block_pending_send(self):
        for change in ({'audience': 'allowlist', 'allowlist': ['bob']},
                       {'channels': [{**self.ap.config['channels'][0], 'enabled': False}]}):
            with self.subTest(change=change):
                self.ap.config['audience'] = 'all'
                self.ap.config['channels'][0]['enabled'] = True
                self.ap.jobs.clear()
                self.ap.run = None
                job = self.make_ready()
                self.ap.configure(change)
                self.ap.tick()
                self.assertNotEqual(job['status'], 'sending')

    def test_fast_worker_decision_is_not_overwritten_by_start(self):
        original = self.ap.start_chat
        def start(prompt, title, session_key=None):
            result = original(prompt, title)
            job = next(j for j in self.ap.jobs.values() if j['status'] in {'queued', 'thinking'})
            self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'Fast reply', 'chat_id': result['id']})
            return result
        self.ap.start_chat = start
        jid = self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice',
                                'messages': [{'from': 'them', 'text': 'hello'}]})['job']
        self.ap._tick_desks()
        self.assertEqual(self.ap.jobs[jid]['status'], 'ready')

    def test_duplicate_sent_ack_is_idempotent_and_late_reply_is_ignored(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.ap.sent({'job': job['id'], 'ok': True})
        self.ap.sent({'job': job['id'], 'ok': True})
        self.assertEqual(self.ap.handled, 1)
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'Stale reply'})
        self.assertEqual(job['status'], 'sent')

    def test_old_worker_cannot_override_replacement_worker(self):
        job = self.make_ready()
        old_worker = job['worker']
        job.update(status='thinking', started_at=_iso(time.time() - WORKER_LIMIT - 1))
        self.ap.stop_chat = self.chats.stop
        self.ap._tick_desks()
        self.assertNotEqual(old_worker, job['worker'])
        self.assertEqual(self.chats.status(old_worker), 'stopped')
        self.ap.reply({'job': job['id'], 'chat_id': old_worker, 'action': 'reply', 'text': 'Stale reply'})
        self.assertEqual(job['status'], 'thinking')

    def test_off_cancels_sender_and_unknown_send_is_handed_off(self):
        job = self.make_ready()
        self.ap._start_send([job])
        sender = self.ap.run['chat_id']
        self.ap.stop_chat = self.chats.stop
        self.ap.set_on(False)
        self.assertEqual(self.chats.status(sender), 'stopped')
        self.assertEqual(job['status'], 'handoff')
        self.ap.sent({'job': job['id'], 'chat_id': sender, 'ok': True})
        self.assertEqual(self.ap.handled, 0)
        self.assertEqual(job['status'], 'handoff')

    def test_unreported_send_is_not_automatically_retried(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.chats.finish(self.ap.run['chat_id'])
        self.ap._browser_run_busy()
        self.assertEqual(job['status'], 'handoff')
        self.assertEqual(self.ap.conversations[job['key']]['status'], 'handoff')

    def test_sender_timeout_cancels_run_and_hands_off(self):
        job = self.make_ready()
        self.ap._start_send([job])
        sender = self.ap.run['chat_id']
        self.ap.run['started'] = time.time() - BROWSER_RUN_LIMIT - 1
        self.ap.stop_chat = self.chats.stop
        self.ap._browser_run_busy()
        self.assertEqual(self.chats.status(sender), 'stopped')
        self.assertEqual(job['status'], 'handoff')

    def test_restart_hands_off_unknown_send_instead_of_resending(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.ap.config['on'] = False
        self.ap._write('autopilot.json', self.ap.config)
        restarted = Autopilot(Path(self.tmp.name), start_chat=self.chats.start,
                              chat_status=self.chats.status, browser=self.browser)
        self.assertEqual(restarted.jobs[job['id']]['status'], 'handoff')

    def test_numeric_message_and_usernames_are_meaningful_snapshot_changes(self):
        self.assertNotEqual(normalize_snapshot('alice: 100'), normalize_snapshot('alice: 200'))
        self.assertNotEqual(normalize_snapshot('alice1: hello'), normalize_snapshot('alice2: hello'))

    def test_arrival_during_scan_is_detected_after_scan_finishes(self):
        ch = self.ap.config['channels'][0]
        self.ap._tick_watch(time.time())
        self.ap.watch[ch['id']].pop('wake_at', None)
        self.ap._start_scan(ch, 'test')
        self.browser.inbox += '\nbob · Can I book tomorrow?'
        self.chats.finish(self.ap.run['chat_id'])
        self.ap._browser_run_busy()
        self.ap._tick_watch(time.time())
        self.assertIn('wake_at', self.ap.watch[ch['id']])

    def test_message_durations_remain_meaningful_while_metadata_clocks_change(self):
        self.assertNotEqual(normalize_snapshot('- paragraph "book in 2 days"'),
                            normalize_snapshot('- paragraph "book in 3 days"'))
        self.assertEqual(normalize_snapshot('- generic: 2 minutes ago'),
                         normalize_snapshot('- generic: 3 minutes ago'))

    def test_sender_reservation_is_durable_before_runtime_starts(self):
        job = self.make_ready()
        original = self.ap.start_chat
        def start(prompt, title, session_key=None):
            saved = self.ap._read('autopilot-state.json', {})
            self.assertEqual(saved['jobs'][job['id']]['status'], 'sending')
            return original(prompt, title)
        self.ap.start_chat = start
        self.ap._start_send([job])

    def test_finished_desk_handoff_is_persisted_without_another_job_start(self):
        job = self.make_ready()
        job.update(status='thinking', attempts=1)
        self.chats.finish(job['worker'])
        self.ap._tick_desks()
        saved = self.ap._read('autopilot-state.json', {})
        self.assertEqual(saved['jobs'][job['id']]['status'], 'handoff')

    def test_scan_does_not_start_after_duty_is_turned_off(self):
        self.ap.set_on(False)
        self.ap._start_scan(self.ap.config['channels'][0], 'stale wake')
        self.assertIsNone(self.ap.run)
        self.assertEqual(self.chats.chats, {})

    def test_scan_does_not_start_for_stale_disabled_channel(self):
        old_channel = dict(self.ap.config['channels'][0])
        self.ap.configure({'channels': [{**old_channel, 'enabled': False}]})
        self.ap._start_scan(old_channel, 'stale wake')
        self.assertIsNone(self.ap.run)
        self.assertEqual(self.chats.chats, {})

    def test_off_does_not_wait_for_an_in_progress_browser_command(self):
        job = self.make_ready()
        self.ap._start_send([job])
        self.ap.stop_chat = self.chats.stop
        browser_lock = threading.Lock()
        original = self.browser.release_owner
        def release(actor):
            with browser_lock:
                original(actor)
        self.browser.release_owner = release
        browser_lock.acquire()
        stop = threading.Thread(target=self.ap.set_on, args=(False,))
        try:
            stop.start()
            stop.join(timeout=0.5)
            self.assertFalse(stop.is_alive(), 'Stopping must not acquire the browser command lock while holding the scheduler lock')
        finally:
            browser_lock.release()
            stop.join(timeout=2)

    def test_off_during_browser_status_lookup_does_not_process_stale_run(self):
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        def status(cid):
            self.ap.set_on(False)
            return 'done'
        self.ap.chat_status = status
        self.assertFalse(self.ap._browser_run_busy())
        self.assertIsNone(self.ap.run)
        self.assertEqual(self.ap.status, 'off')

    def test_allowlist_preserves_distinct_account_punctuation(self):
        self.ap.configure({'audience': 'allowlist', 'allowlist': ['alice.bob']})
        self.assertTrue(self.ap.allowed('@ALICE.BOB'))
        self.assertFalse(self.ap.allowed('alicebob'))
        self.assertFalse(self.ap.allowed('alice_bob'))

    def test_tick_stops_after_cancellation_during_status_lookup(self):
        self.ap._start_scan(self.ap.config['channels'][0], 'test')
        def status(cid):
            self.ap.set_on(False)
            return 'done'
        self.ap.chat_status = status
        self.ap.tick()
        self.assertEqual(self.ap.status, 'off')
        self.assertEqual(self.browser.commands, [])


    def test_application_exit_stops_scheduling_without_disabling_saved_duty(self):
        self.ap._write('autopilot.json', self.ap.config)
        self.ap.close()
        self.ap.dispatch({'channel':'Instagram', 'recipient':'alice', 'messages':[{'from':'them','text':'hello'}]})
        self.ap.tick()
        self.assertEqual(self.chats.chats, {}, 'An exiting application must not create another model task')
        self.assertTrue(self.ap._read('autopilot.json', {})['on'])

if __name__ == '__main__':
    unittest.main()
