"""Ownership gate: only a reliably incoming tail may start an automated reply."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
from autopilot import Autopilot  # noqa: E402
from inbox_routing import bounded_messages, message_direction, tail_message  # noqa: E402
from direct_send import capable  # noqa: E402
from test_autopilot import FakeBrowser, FakeChats  # noqa: E402


def incoming(text='hi', **extra):
    return {'from': 'them', 'text': text, **extra}


class OwnershipGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.browser, self.chats = FakeBrowser(), FakeChats()
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start,
                            chat_status=self.chats.status, browser=self.browser)
        self.ap.configure({'channels': [{'name': 'Instagram', 'url': 'https://www.instagram.com/direct/inbox/'}],
                           'goal': '约到店体验'})
        self.ap.config['on'] = True

    def tearDown(self):
        self.ap.config['on'] = False
        self.tmp.cleanup()

    def dispatch(self, messages, **extra):
        return self.ap.dispatch({'channel': 'Instagram', 'recipient': 'alice', 'messages': messages, **extra})

    def test_missing_sender_is_unknown_and_never_incoming(self):
        out = bounded_messages([{'text': 'hello'}])
        self.assertEqual(out[0]['dir'], 'unknown')
        self.assertEqual(out[0]['from'], 'unknown')

    def test_unfamiliar_sender_does_not_become_them(self):
        self.assertEqual(message_direction({'from': 'agent'}), 'unknown')
        self.assertEqual(message_direction({'dir': 'outgoing', 'from': 'them'}), 'outgoing')

    def test_unknown_tail_blocks_dispatch(self):
        result = self.dispatch([incoming('hello'), {'text': 'who is this'}])
        self.assertEqual(result.get('reason'), 'tail_not_incoming')
        self.assertNotIn('job', result)
        self.assertEqual(self.ap.conversations['Instagram:alice']['last_tail_direction'], 'unknown')

    def test_outgoing_tail_blocks_dispatch(self):
        result = self.dispatch([incoming('hello'), {'from': 'me', 'text': 'hi there'}])
        self.assertNotIn('job', result)
        self.assertEqual(result.get('direction'), 'outgoing')

    def test_incoming_tail_queues_and_records_direction(self):
        result = self.dispatch([{'from': 'me', 'text': 'hi'}, incoming('yes')])
        self.assertIn('job', result)
        job = self.ap.jobs[result['job']]
        self.assertEqual(job['tail_direction'], 'incoming')
        self.assertEqual(self.ap.conversations['Instagram:alice']['last_tail_direction'], 'incoming')

    def test_explicit_dir_wins_over_unknown_from(self):
        result = self.dispatch([{'dir': 'incoming', 'text': '你好'}])
        self.assertIn('job', result)

    def test_system_notice_never_owns_the_tail(self):
        result = self.dispatch([incoming('hi'), {'kind': 'system', 'text': '已读'}])
        self.assertIn('job', result)
        self.assertEqual(tail_message([{'kind': 'system', 'text': 'x'}]), None)

    def test_image_tail_needs_direction_but_is_kept(self):
        self.assertNotIn('job', self.dispatch([{'kind': 'image'}]))
        result = self.dispatch([{'dir': 'incoming', 'kind': 'image'}])
        self.assertIn('job', result)
        job = self.ap.jobs[result['job']]
        self.assertEqual(job['messages'][-1]['text'], '[图片]')

    def test_repeated_identical_incoming_messages_still_queue(self):
        result = self.dispatch([incoming('same'), incoming('same')])
        self.assertIn('job', result)

    def test_followup_requires_outgoing_tail(self):
        first = self.dispatch([incoming('hello')])
        self.ap.jobs[first['job']].update(status='sent')
        result = self.dispatch([incoming('hello')], followup=True)
        self.assertEqual(result.get('reason'), 'followup_tail_not_outgoing')
        result = self.dispatch([incoming('hello'), {'from': 'me', 'text': 'just checking in'}], followup=True)
        self.assertIn('job', result)
        self.assertTrue(self.ap.jobs[result['job']]['followup'])

    def test_ready_job_with_outgoing_tail_is_not_eligible(self):
        result = self.dispatch([incoming('hi')])
        job = self.ap.jobs[result['job']]
        job.update(status='ready', reply='draft', tail_direction='outgoing')
        self.assertFalse(self.ap._eligible(job))
        job['tail_direction'] = 'incoming'
        self.assertTrue(self.ap._eligible(job))

    def test_requeue_recomputes_tail_direction(self):
        result = self.dispatch([incoming('hi')])
        job = self.ap.jobs[result['job']]
        job.update(status='sending', reply='x', send_phase='checking')
        self.ap.sent({'job': job['id'], 'requeue': True,
                      'messages': [{'from': 'me', 'text': 'follow up'}]})
        self.assertEqual(job['status'], 'queued')
        self.assertEqual(job['tail_direction'], 'outgoing')
        self.assertEqual(job['messages'][-1]['dir'], 'outgoing')
        self.assertFalse(self.ap._eligible(job))

    def test_send_marks_conversation_outgoing_for_followups(self):
        result = self.dispatch([incoming('hi')])
        job = self.ap.jobs[result['job']]
        job.update(status='sending', reply='hello')
        self.ap._mark_sent(job)
        self.assertEqual(self.ap.conversations['Instagram:alice']['last_tail_direction'], 'outgoing')

    def test_sender_cannot_submit_after_tail_flips(self):
        result = self.dispatch([incoming('hi')])
        job = self.ap.jobs[result['job']]
        self.ap.conversations['Instagram:alice']['conversation_type'] = 'direct'
        job.update(status='sending', reply='x', send_phase='ready_to_submit')
        self.ap.run = {'kind': 'send', 'chat_id': 'chat-x', 'jobs': [job['id']], 'active_job': job['id']}
        self.ap.authorize_browser_action('chat-x', 'press', ['Enter'])
        job['tail_direction'] = 'outgoing'
        with self.assertRaisesRegex(ValueError, '方向'):
            self.ap.authorize_browser_action('chat-x', 'press', ['Enter'])
        job['tail_direction'] = 'unknown'
        with self.assertRaisesRegex(ValueError, '方向'):
            self.ap.authorize_browser_action('chat-x', 'press', ['Enter'])
        job['followup'] = True
        job['tail_direction'] = 'outgoing'
        self.ap.authorize_browser_action('chat-x', 'press', ['Enter'])

    def test_direct_send_does_not_claim_unknown(self):
        job = {'kind': 'reply', 'reply': 'x', 'url': 'https://www.instagram.com/direct/t/1',
               'messages': [{'from': 'unknown', 'dir': 'unknown', 'text': 'hi'}]}
        self.assertFalse(capable(job, {}, 'https://www.instagram.com/direct/inbox/'))


if __name__ == '__main__':
    unittest.main()
