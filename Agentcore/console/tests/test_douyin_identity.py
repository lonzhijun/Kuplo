"""Douyin rooms share one page URL; identity and room type must come from row IDs.

Reproduces a real duty log: the scanner model paired a direct chat's ID with a
500-member group, the dossiers merged, and the direct chat was archived as a
group, so no reply was ever sent."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import Autopilot
from inbox_routing import room_type
from test_autopilot import FakeBrowser, FakeChats

PAGE = 'https://www.douyin.com/chat?isPopup=1'
GROUP_ID = '7000000000000000001'
DIRECT_ID = '0:1:1000000001:9000000000000001'


class DouyinIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.browser, self.chats = FakeBrowser(), FakeChats()
        self.goal = ''
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start, chat_status=self.chats.status,
                            browser=self.browser, stop_chat=self.chats.stop, goal_for=lambda: self.goal)
        self.ap.configure({'channels': [{'id': 'dy', 'name': 'www.douyin.com', 'url': PAGE}]})
        self.ap.config['on'] = True

    def tearDown(self):
        self.ap.config['on'] = False
        self.tmp.cleanup()

    def probe(self, rows):
        page = {'kind': 'inbox', 'items': [{'url': PAGE, 'conversation_type': 'unknown', 'preview': '', **r} for r in rows]}
        self.browser.command = lambda body: {'output': json.dumps(page) if body['action'] == 'eval' else ''}
        return self.ap._probe(self.ap.config['channels'][0])

    def dispatch(self, name, **extra):
        return self.ap.dispatch({'channel': 'www.douyin.com', 'recipient': name, 'url': PAGE,
                                 'messages': [{'from': 'them', 'text': '在吗'}], **extra})

    def test_room_type_follows_douyin_conversation_id(self):
        self.assertEqual(room_type({'url': PAGE, 'conversation_id': DIRECT_ID}), 'direct')
        self.assertEqual(room_type({'url': PAGE, 'conversation_id': GROUP_ID}), 'group')
        self.assertEqual(room_type({'url': PAGE, 'conversation_id': DIRECT_ID, 'conversation_type': 'group'}), 'direct')
        self.assertEqual(room_type({'url': PAGE, 'conversation_id': 'opaque'}), 'unknown')

    def test_model_group_claim_cannot_archive_a_direct_id(self):
        result = self.dispatch('小明', conversation_id=DIRECT_ID, conversation_type='group')
        self.assertIn('job', result)
        self.ap.update_conversation({'channel': 'www.douyin.com', 'recipient': '小明', 'url': PAGE,
                                     'conversation_id': DIRECT_ID, 'conversation_type': 'group'})
        self.assertTrue(self.ap._eligible(self.ap.jobs[result['job']]))

    def test_scanner_rows_correct_an_id_paired_with_the_wrong_name(self):
        self.probe([{'recipient': '球迷群123', 'conversation_id': GROUP_ID},
                    {'recipient': '小明', 'conversation_id': DIRECT_ID}])
        # The model reports the open direct chat's ID under the group's name.
        group = self.ap.update_conversation({'channel': 'www.douyin.com', 'recipient': '球迷群123', 'url': PAGE,
                                             'conversation_id': DIRECT_ID, 'conversation_type': 'group'})
        self.assertNotIn(f'douyin.com|thread|{DIRECT_ID}', group.get('thread_refs', []))
        self.assertEqual(group.get('conversation_id'), GROUP_ID)
        result = self.dispatch('小明', conversation_id=DIRECT_ID)
        self.assertIn('job', result)
        job = self.ap.jobs[result['job']]
        self.assertNotEqual(job['key'], group['key'])
        self.assertNotIn('小明', group.get('aliases', []))

    def test_missing_id_is_filled_from_the_unique_scanner_row(self):
        self.probe([{'recipient': '小红', 'conversation_id': DIRECT_ID}])
        result = self.dispatch('小红')
        conv = self.ap.conversations[self.ap.jobs[result['job']]['key']]
        self.assertEqual(conv.get('conversation_id'), DIRECT_ID)
        self.assertEqual(room_type(conv), 'direct')

    def test_direct_and_group_ids_never_coalesce(self):
        a = self.ap._dossier('www.douyin.com', 'A', PAGE, conversation_id=DIRECT_ID)
        b = self.ap._dossier('www.douyin.com', 'B', PAGE, conversation_id=GROUP_ID)
        b['thread_refs'] = sorted(set(b['thread_refs']) | {f'douyin.com|thread|{DIRECT_ID}'})
        b['created'] = 'z'
        self.ap._coalesce_dossiers()
        self.assertIn(a['key'], self.ap.conversations)
        self.assertIn(b['key'], self.ap.conversations)

    def test_known_group_row_is_not_inherited_by_a_direct_row(self):
        self.ap._dossier('www.douyin.com', '群', PAGE, conversation_id=GROUP_ID)['conversation_type'] = 'group'
        self.probe([{'recipient': 'Alice', 'conversation_id': DIRECT_ID}])
        self.assertEqual([c['recipient'] for c in self.ap.watch['dy']['candidates']], ['Alice'])

    def test_duty_needs_a_goal(self):
        self.ap.config['on'] = False
        with self.assertRaisesRegex(ValueError, '目标'):
            self.ap.set_on(True)
        self.ap.configure({'dry_run': True})
        self.assertTrue(self.ap.set_on(True)['config']['on'])  # rehearsal needs no goal
        self.ap.set_on(False)
        self.ap.configure({'dry_run': False})
        self.goal = '约到一次试用'
        self.assertTrue(self.ap.set_on(True)['config']['on'])
        self.ap.set_on(False)

    def test_desk_prompt_skips_share_cards_instead_of_handing_off(self):
        job = self.ap.jobs[self.dispatch('Alice', conversation_id=DIRECT_ID)['job']]
        self.assertIn('分享卡片', self.ap.desk_prompt(job))


if __name__ == '__main__':
    unittest.main()
