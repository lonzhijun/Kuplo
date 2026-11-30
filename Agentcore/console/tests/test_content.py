"""User-owned playbook, style rendering and API-key storage."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from content import Content  # noqa: E402
from secrets_store import Secrets  # noqa: E402


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = Content(Path(self.tmp.name) / 'content')

    def tearDown(self):
        self.tmp.cleanup()

    def test_first_run_seeds_generic_template(self):
        names = {d['name'] for d in self.c.documents('playbook')}
        self.assertTrue({'00-autopilot.md', '01-goal.md', '02-turing.md'} <= names)
        self.assertFalse(any('Benchmark Brand' in (self.c.playbook / n).read_text() for n in names))

    def test_goal_and_style_render_to_markdown_the_agent_reads(self):
        self.c.save_goal({'goal': '约好寄样地址', 'stages': '了解需求\n确认地址\n', 'handoff': ['要求退款']})
        goal = (self.c.playbook / '01-goal.md').read_text()
        self.assertIn('约好寄样地址', goal)
        self.assertIn('2. 确认地址', goal)
        self.assertIn('- 要求退款', goal)
        self.c.save_style({'identity': '饰品小店', 'language': 'en', 'tone': 'casual', 'emoji': 'none', 'ai_question': 'honest',
                           'avoid': '亲爱的客户, 请随时联系', 'max_sentences': 99})
        style = (self.c.playbook / '02-turing.md').read_text()
        self.assertIn('饰品小店', style)
        self.assertIn('一律用英文', style)
        self.assertIn('不用 emoji', style)
        self.assertIn('坦诚说明', style)
        self.assertIn('- 请随时联系', style)
        self.assertIn('不说"我是真人"', style)
        self.assertEqual(self.c.style()['max_sentences'], 8)

    def test_platform_identity_overrides_only_selected_channel_and_survives_shared_mode(self):
        self.c.save_style({'identity':'共用团队','language':'follow','identity_scope':'platform','platform_profiles':{'ch-one':{'identity':'英文品牌','signature':'name','name':'Mia','language':'en'}}})
        channels=[{'id':'ch-one','name':'Instagram','url':'https://instagram.com/direct/inbox'},{'id':'ch-two','name':'抖音','url':'https://douyin.com/chat'}]
        self.assertEqual(self.c.effective_identity('Instagram','https://instagram.com/direct/t/1',channels)['language'],'en')
        self.assertEqual(self.c.effective_identity('抖音','https://douyin.com/chat',channels)['identity'],'共用团队')
        self.c.save_style({'identity_scope':'shared'})
        self.assertEqual(self.c.effective_identity('Instagram','',channels)['identity'],'共用团队')
        self.c.save_style({'identity_scope':'platform'})
        self.assertEqual(self.c.effective_identity('Instagram','',channels)['name'],'Mia')
        from autopilot import Autopilot
        self.c.write('knowledge','品牌.md','样品免费，不需要押金。\n')
        ap=Autopilot(Path(self.tmp.name)/'ap',start_chat=lambda *a:None,chat_status=lambda _: 'done',browser=None,identity_for=lambda channel,url:self.c.effective_identity(channel,url,channels),knowledge_for=lambda: (self.c.knowledge/'品牌.md').read_text())
        prompt=ap.desk_prompt({'id':'job-one','key':'alice','channel':'Instagram','recipient':'Alice','url':'https://instagram.com/direct/t/1','messages':[]})
        self.assertIn('英文品牌',prompt)
        self.assertIn('样品免费，不需要押金。',prompt)
        self.assertIn('"language": "en"',prompt)
        self.assertNotIn('共用团队',prompt)
        self.assertIn('英文品牌',(self.c.playbook/'02-turing.md').read_text())


    def test_system_files_are_form_owned_and_scenes_are_free(self):
        with self.assertRaises(ValueError):
            self.c.write('playbook', '01-goal.md', 'x')
        with self.assertRaises(ValueError):
            self.c.delete('playbook', '00-autopilot.md')
        self.c.write('knowledge', '../escape.md', 'x')   # path parts are stripped, never escapes
        self.assertTrue((self.c.knowledge / 'escape.md').exists())
        self.assertFalse((self.c.root / 'escape.md').exists())
        self.c.write('playbook', '寄样流程', '# 寄样流程\n')
        self.assertEqual(self.c.read('playbook', '寄样流程.md')['text'], '# 寄样流程\n')
        self.c.write('knowledge', 'FAQ.md', '# FAQ\n')
        self.c.reset()
        self.assertFalse((self.c.playbook / '寄样流程.md').exists(), 'reset restores the template playbook')
        self.assertTrue((self.c.knowledge / 'FAQ.md').exists(), 'reset keeps knowledge')

    def test_upgrade_refreshes_only_the_system_manual(self):
        (self.c.playbook / '00-autopilot.md').write_text('old')
        self.c.write('playbook', 'mine.md', 'keep')
        again = Content(self.c.root)
        self.assertNotEqual((again.playbook / '00-autopilot.md').read_text(), 'old')
        self.assertEqual((again.playbook / 'mine.md').read_text(), 'keep')


class SecretsTests(unittest.TestCase):
    def test_values_stay_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = Secrets(Path(tmp) / 'secrets.json')
            s.set({'name': 'x_api_key', 'value': 'abcdefghijkl', 'note': 'X'})
            self.assertEqual(s.env(), {'X_API_KEY': 'abcdefghijkl'})
            listed = s.list()['items'][0]
            self.assertNotIn('abcdefghijkl', str(listed))
            self.assertEqual(stat.S_IMODE(os.stat(Path(tmp) / 'secrets.json').st_mode), 0o600)
            for bad in ({'name': 'PATH', 'value': 'x'}, {'name': '1BAD', 'value': 'x'}, {'name': 'OK_NAME', 'value': ' '}):
                with self.assertRaises(ValueError):
                    s.set(bad)
            s.delete('X_API_KEY')
            self.assertEqual(s.env(), {})


if __name__ == '__main__':
    unittest.main()
