"""Second review batch: direct send, room gate, handoff drafts, holding replies,
group @ drafts, one-shot notes, knowledge selection and scan pacing."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import Autopilot, group_signal, select_knowledge, inbox_lines, SCAN_COOLDOWN
from inbox_routing import bounded_messages
from test_autopilot import FakeBrowser, FakeChats

PAGE = 'https://www.douyin.com/chat?isPopup=1'
DIRECT_ID = '0:1:111:999'
GROUP_ID = '7000000000000000001'


class PageBrowser(FakeBrowser):
    """Answers the direct sender's scripts the way a cooperative page would."""
    def __init__(self):
        super().__init__()
        self.found, self.seen, self.accept, self.confirmed = True, True, True, True
        self.composer = ''
        self.tail = ''
        self.on_insert = None

    def command(self, body):
        self.commands.append(body)
        action, args = body['action'], body.get('args') or []
        if action != 'eval':
            return {'output': ''}
        script = args[0]
        if 'const wanted=' in script:
            out = {'found': self.found}
        elif 'tail:' in script:
            out = {'composer': True, 'draft': self.composer, 'found': self.seen, 'tail': self.tail}
        elif 'insertText' in script and 'const text=' in script:
            text = json.loads(script.split('const text=', 1)[1].split(', box=', 1)[0])
            self.composer = text if self.accept else text[:3]
            if self.on_insert:
                self.on_insert()
            out = {'ok': True, 'value': self.composer}
        elif "'delete'" in script:
            self.composer = ''
            out = {'ok': True, 'value': ''}
        elif 'shown:' in script:
            out = {'draft': '' if self.confirmed else self.composer, 'shown': self.confirmed}
        else:
            out = {}
        return {'output': json.dumps(out)}

    def pressed(self):
        return [c for c in self.commands if c['action'] == 'press']


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.browser, self.chats = PageBrowser(), FakeChats()
        self.saved = []
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start, chat_status=self.chats.status,
                            browser=self.browser, stop_chat=self.chats.stop, remember=self.saved.append, direct_send=True)
        self.ap.sleep = lambda seconds: None
        self.ap.configure({'channels': [{'id': 'dy', 'name': 'www.douyin.com', 'url': PAGE}]})
        self.ap.config['on'] = True
        # What the inbox scanner read from the page rows.
        self.ap.watch['dy'] = {'inventory': {
            f'douyin.com|thread|{DIRECT_ID}': {'recipient': 'Alice', 'conversation_id': DIRECT_ID, 'url': PAGE},
            f'douyin.com|thread|{GROUP_ID}': {'recipient': '粉丝群', 'conversation_id': GROUP_ID, 'url': PAGE}}}

    def tearDown(self):
        self.ap.config['on'] = False
        self.tmp.cleanup()

    def dispatch(self, name='Alice', text='明天几点开门？', **extra):
        body = {'channel': 'www.douyin.com', 'recipient': name, 'url': PAGE,
                'messages': [{'from': 'them', 'text': text}], 'conversation_id': DIRECT_ID, **extra}
        return self.ap.dispatch(body)

    def think(self, job_id):
        self.ap._tick_desks()
        return self.ap.jobs[job_id]

    def ready(self, reply='早上九点开门'):
        job = self.think(self.dispatch()['job'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': reply, 'chat_id': job['worker']})
        self.chats.finish(job['worker'])
        job['send_after'] = 0
        return job


class DirectSendTests(Base):
    def test_known_conversation_is_sent_without_a_model(self):
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'sent')
        self.assertEqual(len(self.browser.pressed()), 1)
        self.assertEqual(len(self.chats.chats), 1)  # only the desk, no sender chat
        self.assertIsNone(self.ap.run)

    def test_unverified_transcript_falls_back_before_typing(self):
        self.browser.seen = False
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'ready')
        self.assertIn('身份', job['direct_failed'])
        self.assertFalse(self.browser.pressed())
        self.ap._start_send([job])  # the model sender takes over next
        self.assertEqual(job['status'], 'sending')
        self.assertEqual(self.ap.run['kind'], 'send')

    def test_newer_incoming_message_falls_back(self):
        self.browser.tail = '对了，周末也开吗？'
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'ready')
        self.assertFalse(self.browser.pressed())

    def test_rich_input_that_drops_text_is_cleared_not_submitted(self):
        self.browser.accept = False
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'ready')
        self.assertEqual(self.browser.composer, '')
        self.assertFalse(self.browser.pressed())

    def test_cancel_before_submit_is_certain(self):
        job = self.ready()
        self.browser.on_insert = lambda: self.ap.cancel_send(job['id'])
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'cancelled')
        self.assertFalse(self.browser.pressed())
        self.assertFalse(self.ap.handoffs())

    def test_stop_button_during_direct_send_is_certain(self):
        job = self.ready()
        self.browser.on_insert = lambda: self.ap.request_cancel_send(job['id'])
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'cancelled')
        self.assertFalse(self.browser.pressed())

    def test_unconfirmed_submit_needs_a_person(self):
        self.browser.confirmed = False
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'handoff')
        self.assertTrue(self.ap.handoffs()[0]['requires_check'])

    def test_missing_douyin_row_falls_back_without_typing(self):
        self.browser.found = False
        job = self.ready()
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'ready')
        self.assertIn('行', job['direct_failed'])
        self.assertFalse(self.browser.pressed())

    def test_unknown_room_is_not_sent_directly(self):
        job = self.think(self.dispatch('Bob', conversation_id=None)['job'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'hi', 'chat_id': job['worker']})
        self.assertFalse(self.ap._direct_capable(job))


class RoomGateTests(Base):
    def test_model_sender_cannot_submit_into_an_unconfirmed_room(self):
        self.ap.direct_send = False
        job = self.think(self.dispatch('Bob', conversation_id=None)['job'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': 'hi', 'chat_id': job['worker']})
        self.chats.finish(job['worker'])
        self.ap._start_send([job])
        actor = self.ap.run['chat_id']
        with self.assertRaisesRegex(ValueError, '单聊'):
            self.ap.authorize_browser_action(actor, 'press', ['Enter'])
        self.ap.update_conversation({'channel': 'www.douyin.com', 'recipient': 'Bob', 'conversation_type': 'direct', 'chat_id': actor})
        self.ap.authorize_browser_action(actor, 'press', ['Enter'])


class HandoffDraftTests(Base):
    def handoff(self, **extra):
        job = self.think(self.dispatch()['job'])
        self.ap.reply({'job': job['id'], 'action': 'handoff', 'chat_id': job['worker'], 'reason': '缺营业时间',
                       'question': '周末几点开门？', 'text': '周末【待确认：时间】开门', **extra})
        return job

    def test_handoff_carries_question_draft_and_tier(self):
        self.handoff(severity='must')
        item = self.ap.handoffs()[0]
        self.assertEqual((item['question'], item['tier']), ('周末几点开门？', 'must'))
        self.assertIn('待确认', item['draft'])

    def test_approving_a_draft_sends_it_and_can_remember_it(self):
        job = self.handoff()
        key = job['key']
        self.ap.approve(key, '周末十点开门', remember=True)
        self.assertEqual((job['status'], job['reply']), ('ready', '周末十点开门'))
        self.assertTrue(self.ap._eligible(job))
        self.assertEqual(self.saved[0]['answer'], '周末十点开门')
        self.assertEqual(self.saved[0]['question'], '周末几点开门？')
        self.assertFalse(self.ap.handoffs())

    def test_note_can_be_remembered_and_is_used_once(self):
        job = self.handoff()
        self.ap.resolve(job['key'], note='周末十点开门', decision='note', remember=True)
        self.assertEqual(self.saved[0]['answer'], '周末十点开门')
        conv = self.ap.conversations[job['key']]
        self.assertEqual(conv['note'], '周末十点开门')
        job = self.think(job['id'])
        self.assertIn('周末十点开门', self.chats.chats[job['worker']]['prompt'])
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': '周末十点开门哦', 'chat_id': job['worker']})
        self.assertNotIn('note', conv)
        self.assertEqual(conv['past_notes'], ['周末十点开门'])

    def test_review_handoff_sends_a_holding_reply_after_the_wait(self):
        job = self.handoff(holding='我确认一下再回复你')
        self.ap._tick_holding(time.time())
        self.assertFalse(job.get('holding_job'))
        self.ap._tick_holding(time.time() + 31 * 60)
        hold = self.ap.jobs[job['holding_job']]
        self.assertTrue(self.ap._eligible(hold))
        self.ap._start_send([hold])
        self.assertEqual(hold['status'], 'sent')
        self.assertEqual(self.ap.conversations[job['key']]['status'], 'handoff')
        self.assertEqual(self.ap.handoffs()[0]['holding_sent'], '我确认一下再回复你')

    def test_approving_rejects_unfilled_placeholder_and_unknown_job(self):
        job = self.handoff()
        with self.assertRaisesRegex(ValueError, '待确认'):
            self.ap.approve(job['key'], '周末【待确认：时间】开门')
        with self.assertRaisesRegex(ValueError, '刷新'):
            self.ap.approve(job['key'], '周末十点开门', job_id='job-missing')
        self.assertEqual(job['status'], 'handoff')

    def test_approving_targets_the_draft_the_person_opened(self):
        job = self.handoff()
        other = copy.deepcopy(job)
        other.update(id='job-other', question='几点关门？', draft='【待确认：关门时间】', holding=None,
                     status='handoff', updated='2026-11-30T02:00:00+00:00')
        other.pop('holding_job', None)
        for key in ('handoff_resolved',):
            other.pop(key, None)
        self.ap.jobs['job-other'] = other
        self.ap.approve(job['key'], '晚上九点', job_id='job-other')
        self.assertEqual((other['status'], other['reply']), ('ready', '晚上九点'))
        self.assertEqual(job['status'], 'handoff')
        self.assertTrue(job.get('handoff_resolved'))

    def test_approving_drops_a_queued_holding_reply(self):
        job = self.handoff(holding='我确认一下再回复你')
        self.ap._tick_holding(time.time() + 31 * 60)
        hold = self.ap.jobs[job['holding_job']]
        self.ap.approve(job['key'], '周末十点开门')
        self.assertEqual(hold['status'], 'cancelled')
        self.assertNotIn('holding_job', job)
        self.assertNotIn(hold['status'], {'ready', 'sending'})

    def test_must_handoff_never_sends_a_holding_reply(self):
        job = self.handoff(severity='must', holding='我确认一下')
        self.ap._tick_holding(time.time() + 3600)
        self.assertFalse(job.get('holding_job'))


class GroupMentionTests(Base):
    def test_mentions_produce_drafts_that_only_a_person_releases(self):
        mention = self.ap.dispatch({'channel': 'www.douyin.com', 'recipient': '粉丝群', 'url': PAGE, 'conversation_id': GROUP_ID,
                                    'mention': True, 'messages': [{'from': 'them', 'name': '小王', 'text': '@我 你们几点开门'}]})
        self.assertIn('skipped', mention)
        self.ap.configure({'groups': 'mentions'})
        result = self.ap.dispatch({'channel': 'www.douyin.com', 'recipient': '粉丝群', 'url': PAGE, 'conversation_id': GROUP_ID,
                                   'mention': True, 'messages': [{'from': 'them', 'name': '小王', 'text': '@我 你们几点开门'}]})
        job = self.think(result['job'])
        self.assertEqual(job['messages'][0]['name'], '小王')
        self.ap.reply({'job': job['id'], 'action': 'reply', 'text': '@小王 九点开门', 'chat_id': job['worker']})
        self.assertEqual(job['status'], 'handoff')
        self.assertEqual(self.ap.handoffs()[0]['draft'], '@小王 九点开门')
        self.chats.finish(job['worker'])
        self.ap.approve(job['key'], '@小王 九点开门')
        self.assertTrue(self.ap._eligible(job, sending=True))
        self.ap._start_send([job])
        self.assertEqual(job['status'], 'sent')

    def test_group_question_is_drafted_like_a_mention(self):
        # Members asking each other is not a question for us; naming us is.
        self.assertEqual(group_signal('小王：你们几点开门？'), '')
        self.assertEqual(group_signal('小王：请问有人知道地铁站在哪？'), '')
        self.assertEqual(group_signal('Kuplo小店还营业吗？', ['Kuplo小店']), 'question')
        self.assertEqual(group_signal('多少钱？'), '')
        self.assertEqual(group_signal('小王：哈哈哈'), '')
        self.assertEqual(group_signal('[有人@我] 小王：几点开门'), 'mention')
        self.ap.configure({'groups': 'mentions'})
        self.ap.identity_for = lambda channel, url: {'name': 'Kuplo小店'}
        page = {'kind': 'inbox', 'items': [{'recipient': '粉丝群', 'conversation_id': GROUP_ID, 'url': PAGE,
                                            'preview': '小王：Kuplo小店几点开门？'}]}
        self.browser.command = lambda body: {'output': json.dumps(page) if body['action'] == 'eval' else ''}
        self.ap._probe(self.ap.config['channels'][0])
        self.assertEqual(self.ap.watch['dy']['candidates'][0]['signal'], 'question')
        page['items'][0]['preview'] = '小王：哈哈哈'
        self.ap._probe(self.ap.config['channels'][0])
        self.assertEqual(self.ap.watch['dy']['candidates'], [])

    def test_group_without_mention_stays_archived(self):
        self.ap.configure({'groups': 'mentions'})
        self.assertIn('skipped', self.ap.dispatch({'channel': 'www.douyin.com', 'recipient': '粉丝群', 'url': PAGE,
                                                    'conversation_id': GROUP_ID, 'messages': [{'from': 'them', 'text': 'hi'}]}))

    def test_probe_only_wakes_for_mentioned_groups(self):
        self.ap.configure({'groups': 'mentions'})
        page = {'kind': 'inbox', 'items': [{'recipient': '粉丝群', 'conversation_id': GROUP_ID, 'url': PAGE, 'preview': '小王：哈哈'}]}
        self.browser.command = lambda body: {'output': json.dumps(page) if body['action'] == 'eval' else ''}
        self.ap._probe(self.ap.config['channels'][0])
        self.assertEqual(self.ap.watch['dy']['candidates'], [])
        page['items'][0]['preview'] = '[有人@我] 小王：几点开门'
        self.ap._probe(self.ap.config['channels'][0])
        self.assertTrue(self.ap.watch['dy']['candidates'][0]['mention'])


class PacingAndKnowledgeTests(Base):
    def test_successive_inbox_changes_join_one_scan(self):
        now = time.time()
        self.ap.watch['dy'] = {'hash': 'old', 'last_scan': now, 'next_poll': 0, 'last_sweep': now}
        self.ap._probe = lambda ch: 'new'
        self.ap._tick_watch(now)
        self.assertGreaterEqual(self.ap.watch['dy']['wake_at'], now + SCAN_COOLDOWN)

    def test_same_digest_never_wakes_the_model_again(self):
        now = time.time()
        self.ap.watch['dy'] = {'hash': 'same', 'last_scan': now - 600, 'next_poll': 0, 'last_sweep': now}
        self.ap._probe = lambda ch: 'same'
        self.ap._tick_watch(now)
        self.assertLessEqual(self.ap.watch['dy'].get('wake_at', 0), now)
        self.assertEqual(self.ap.run, None)

    def test_probe_digest_ignores_reordered_rows(self):
        rows = [{'recipient': 'A', 'conversation_id': '0:1:1:9', 'url': PAGE, 'preview': 'hi'},
                {'recipient': 'B', 'conversation_id': '0:1:2:9', 'url': PAGE, 'preview': 'yo'}]
        page = {'kind': 'inbox', 'items': rows}
        self.browser.command = lambda body: {'output': json.dumps(page) if body['action'] == 'eval' else ''}
        first = self.ap._probe(self.ap.config['channels'][0])
        page['items'] = list(reversed(rows))
        self.assertEqual(self.ap._probe(self.ap.config['channels'][0]), first)

    def test_generic_snapshot_keeps_only_list_rows(self):
        snap = '- banner "限时优惠 3 小时"\n- link "alice hi there" [ref=e1]\n- listitem: bob · ok\n- generic: 推荐'
        self.assertEqual(inbox_lines(snap), '- link "alice hi there" [ref=e1]\n- listitem: bob · ok')
        self.assertEqual(inbox_lines('- generic: only'), '- generic: only')

    def test_knowledge_selection_keeps_relevant_passages(self):
        filler = '\n\n'.join(f'## 条款{i}\n' + '无关内容' * 200 for i in range(10))
        text = filler + '\n\n## 营业时间\n周一到周日早上九点开门，晚上十点关门。'
        picked = select_knowledge(text, '你们几点开门？', budget=2000)
        self.assertIn('九点开门', picked)
        self.assertLessEqual(len(picked), 2000)
        self.assertEqual(select_knowledge('短', 'x'), '短')

    def test_messages_keep_speaker_names(self):
        out = bounded_messages([{'from': 'them', 'name': '小王', 'text': 'hi'}, {'from': 'me', 'name': 'x', 'text': 'yo'}])
        self.assertEqual(out[0]['name'], '小王')
        self.assertNotIn('name', out[1])


if __name__ == '__main__':
    unittest.main()
