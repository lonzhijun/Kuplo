"""Second independent review: each finding, plus dry run, "不用回" and debug mode."""
from pathlib import Path
import sys
import time
import unittest
sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import same_person_label
from test_duty_followups import Base, PAGE, DIRECT_ID


class ReviewFindings(Base):
    def handoff(self, **extra):
        job = self.think(self.dispatch()['job'])
        self.ap.reply({'job': job['id'], 'action': 'handoff', 'chat_id': job['worker'], 'reason': '缺营业时间',
                       'question': '周末几点开门？', 'text': '周末【待确认：时间】开门', **extra})
        self.chats.finish(job['worker'])
        return job

    def test_send_that_loses_permission_mid_typing_returns_to_queue(self):
        job = self.ready()
        self.browser.on_insert = lambda: self.ap.configure({'audience': 'allowlist', 'allowlist': ['bob']})
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'ready')
        self.assertIsNone(self.ap.run)
        self.assertFalse(self.browser.pressed())

    def test_truncated_row_label_keeps_the_real_id(self):
        self.ap.watch['dy']['inventory'] = {f'douyin.com|thread|{DIRECT_ID}': {'recipient': '小明同学…', 'conversation_id': DIRECT_ID, 'url': PAGE}}
        job = self.ap.jobs[self.dispatch('小明同学')['job']]
        self.assertEqual(self.ap.conversations[job['key']].get('conversation_id'), DIRECT_ID)
        self.assertTrue(same_person_label('小明同学…', '小明同学'))
        self.assertFalse(same_person_label('小明', '小红'))

    def test_new_message_never_merges_into_a_holding_reply(self):
        job = self.handoff(holding='我确认一下')
        self.ap._tick_holding(time.time() + 3600)
        hold = self.ap.jobs[job['holding_job']]
        before = dict(hold)
        self.dispatch(text='还在吗？')
        self.assertEqual(hold['kind'], 'holding')
        self.assertEqual((hold['reply'], hold['messages']), (before['reply'], before['messages']))
        # After the person resolves, a queued hold can no longer go out either.
        self.ap.resolve(job['key'], decision='skip')
        self.assertEqual(hold['status'], 'cancelled')

    def test_resolving_drops_the_queued_holding_reply(self):
        job = self.handoff(holding='我确认一下')
        self.ap._tick_holding(time.time() + 3600)
        hold = self.ap.jobs[job['holding_job']]
        self.ap.resolve(job['key'], note='周末十点', decision='note')
        self.assertEqual(hold['status'], 'cancelled')

    def test_failed_knowledge_write_does_not_break_approval(self):
        def broken(item):
            raise ValueError('文档太长')
        self.ap.remember = broken
        job = self.handoff()
        result = self.ap.approve(job['key'], '周末十点开门', remember=True)
        self.assertFalse(result['remembered'])
        self.assertEqual(job['status'], 'ready')

    def test_holding_reply_being_submitted_blocks_approval(self):
        job = self.handoff(holding='我确认一下')
        self.ap._tick_holding(time.time() + 3600)
        hold = self.ap.jobs[job['holding_job']]
        hold.update(status='sending', send_phase='submitting')
        self.ap.run = {'kind': 'send', 'chat_id': 'chat-x', 'jobs': [hold['id']], 'active_job': hold['id'], 'started': time.time()}
        with self.assertRaisesRegex(ValueError, '过渡话'):
            self.ap.approve(job['key'], '周末十点开门')
        self.assertEqual(hold['status'], 'sending')

    def test_direct_send_needs_an_id_the_scanner_saw(self):
        job = self.ready()
        self.ap.watch['dy']['inventory'] = {}
        self.assertFalse(self.ap._direct_capable(job))

    def test_note_survives_a_handoff_until_the_desk_answers(self):
        job = self.handoff()
        self.ap.resolve(job['key'], note='周末十点', decision='note')
        job = self.think(job['id'])
        self.ap.reply({'job': job['id'], 'action': 'handoff', 'chat_id': job['worker'], 'reason': '还是不确定'})
        self.assertEqual(self.ap.conversations[job['key']]['note'], '周末十点')

    def test_requeued_reply_is_no_longer_approved(self):
        job = self.handoff()
        self.ap.approve(job['key'], '周末十点开门')
        self.dispatch(text='另外周日呢？')
        self.assertNotIn('approved_by_user', job)

    def test_verification_keeps_handoff_while_a_decision_waits(self):
        job = self.handoff(holding='我确认一下')
        self.ap._tick_holding(time.time() + 3600)
        hold = self.ap.jobs[job['holding_job']]
        self.ap._unknown_send(hold)
        self.ap.verify_send(hold['id'], 'sent')
        self.assertEqual(self.ap.conversations[job['key']]['status'], 'handoff')

    def test_script_submit_into_unconfirmed_room_is_refused(self):
        self.ap.direct_send = False
        job = self.think(self.dispatch('Bob', conversation_id=None)['job'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'hi', 'chat_id': job['worker']})
        self.chats.finish(job['worker'])
        self.ap._start_send([job])
        actor = self.ap.run['chat_id']
        job['send_phase'] = 'ready_to_submit'
        with self.assertRaises(ValueError):
            self.ap.authorize_browser_action(actor, 'eval', ['() => document.querySelector("button").click()'])
        self.ap.authorize_browser_action(actor, 'press', ['ArrowDown'])  # navigation stays allowed


class LiveProbe(Base):
    """Found while rehearsing on a real Douyin inbox."""
    def pages(self, *pages):
        import json
        seq, calls = list(pages), []
        def command(body):
            calls.append(body['action'])
            if body['action'] != 'eval':
                return {'output': ''}
            return {'output': json.dumps(seq.pop(0) if len(seq) > 1 else seq[0])}
        self.browser.command = command
        return calls

    ROW = {'recipient': '小明', 'conversation_id': '0:1:1000000001:9000000000000001', 'url': PAGE, 'preview': 'hi'}

    def test_waits_for_a_virtual_list_to_render(self):
        calls = self.pages({'kind': 'unknown', 'url': 'about:blank'}, {'kind': 'loading', 'url': PAGE},
                           {'kind': 'inbox', 'url': PAGE, 'items': []}, {'kind': 'inbox', 'url': PAGE, 'items': [self.ROW]})
        self.ap._probe(self.ap.config['channels'][0])
        self.assertEqual(calls.count('goto'), 1)
        self.assertEqual(len(self.ap.watch['dy']['inventory']), 1)
        self.assertEqual(self.ap.watch['dy']['candidates'][0]['recipient'], '小明')

    def test_does_not_reload_an_inbox_that_is_already_open(self):
        calls = self.pages({'kind': 'inbox', 'url': PAGE, 'items': [self.ROW]})
        self.ap._probe(self.ap.config['channels'][0])
        self.assertNotIn('goto', calls)
        self.assertNotIn('snapshot', calls)


class DryRunAndDebug(Base):
    def test_dry_run_checks_everything_but_never_presses_send(self):
        self.ap.configure({'dry_run': True})
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'rehearsed')
        self.assertFalse(self.browser.pressed())
        self.assertEqual(self.browser.composer, '')
        self.assertIn('rehearsed', [t.get('outcome') for t in self.ap.traces])
        self.assertIsNone(self.dispatch().get('job'))  # the same input is not answered again

    def test_dry_run_never_starts_a_model_sender(self):
        self.ap.configure({'dry_run': True})
        job = self.think(self.dispatch('Bob', conversation_id=None)['job'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'hi', 'chat_id': job['worker']})
        self.chats.finish(job['worker'])
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'rehearsed')
        self.assertIsNone(self.ap.run)

    def test_skip_closes_the_message_but_keeps_duty(self):
        job = self.think(self.dispatch()['job'])
        self.ap.reply({'job': job['id'], 'action': 'handoff', 'chat_id': job['worker'], 'reason': '看不懂'})
        self.ap.resolve(job['key'], decision='skip')
        conv = self.ap.conversations[job['key']]
        self.assertEqual((conv['status'], job['status']), ('active', 'skipped'))
        self.assertFalse(self.ap.handoffs())
        self.assertTrue(self.dispatch().get('ignored'))
        self.assertIn('job', self.dispatch(text='那明天呢？'))

    def test_debug_snapshot_explains_decisions(self):
        job = self.ready()
        self.ap._start_send([job])
        snap = self.ap.debug_snapshot()
        kinds = [t['kind'] for t in snap['trace']]
        for kind in ('dispatch', 'desk_start', 'desk_decision', 'send_start', 'send_end'):
            self.assertIn(kind, kinds)
        self.assertEqual(snap['channels'][0]['inventory'], 2)
        self.assertEqual(snap['jobs'][0]['status'], 'sent')
        trace_file = Path(self.tmp.name) / 'trace.jsonl'
        self.assertTrue(trace_file.exists())
        self.assertEqual(trace_file.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
