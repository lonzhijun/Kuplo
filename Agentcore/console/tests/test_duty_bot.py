"""Synthetic messages and provider responses only."""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import Autopilot
from content import Content
from duty_bot import DutyBot, recent_messages, validate
from test_autopilot import FakeBrowser, FakeChats


class DutyBotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, KUPLO_DUTY_BOT='1', CREATOROPS_AGENT_MODEL='deepseek-flash',
                         CREATOROPS_AGENT_PROVIDER='deepseek-official')
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name)
        self.content = Content(self.root / 'content')
        self.bot = DutyBot(self.content, lambda:'fake')
        self.chats = FakeChats()
        self.ap = Autopilot(self.root, start_chat=self.chats.start, chat_status=self.chats.status,
                            browser=FakeBrowser(), bot=self.bot, autostart=False)
        self.addCleanup(self.ap.close)
        self.channel = dict(id='ig', name='Instagram', url='https://example.org/ig', enabled=True)
        self.ap.configure({'channels':[self.channel], 'goal':'确认寄样'})
        self.ap.config['on'] = True

    def dispatch(self, text='请问可以寄样吗', name='alice'):
        result = self.ap.dispatch(dict(channel='Instagram', recipient=name, url='https://example.org/'+name,
                                       messages=[dict(text=text, **{'from':'them'})]))
        return self.ap.jobs[result['job']]

    def run_worker(self):
        with patch('autopilot.threading.Thread') as thread:
            self.ap._tick_desks()
            return thread.call_args.kwargs['args']

    def test_single_request_and_local_authorization(self):
        job = self.dispatch()
        args = self.run_worker()
        data = dict(choices=[dict(finish_reason='stop', message=dict(content=json.dumps(dict(action='reply',text='你好',summary='申请寄样'))))],
                    usage=dict(prompt_tokens=900,prompt_cache_hit_tokens=500,completion_tokens=55))
        with patch('duty_bot.urllib.request.urlopen', return_value=io.BytesIO(json.dumps(data).encode())) as send:
            self.ap._run_bot(*args)
            req = send.call_args.args[0]
            self.assertEqual(send.call_count,1)
            self.assertEqual(req.full_url,'https://api.deepseek.com/chat/completions')
            self.assertNotIn('tools',json.loads(req.data))
        self.assertEqual(job['status'],'ready')
        self.assertEqual(self.ap.conversations[job['key']]['summary'],'申请寄样')
        self.assertEqual(self.ap.bot_usage['prompt_cache_hit_tokens'],500)
        self.assertFalse(self.chats.chats)
        self.assertFalse(self.ap.browser.commands)

    def test_stale_message_and_rule_change(self):
        job = self.dispatch()
        old = self.run_worker()
        self.dispatch('改成明天')
        new = self.run_worker()
        with patch.object(self.bot,'decide',return_value=({'action':'reply','text':'旧内容'},{})):
            self.ap._run_bot(*old)
            self.assertEqual(job['status'],'thinking')
            (self.content.playbook/'extra.md').write_text('请交人工')
            self.ap._run_bot(*new)
            self.assertEqual(job['status'],'queued')
            self.assertFalse(job.get('reply'))

    def test_inflight_old_decision_cannot_replace_new_input(self):
        started, release, finished = threading.Event(), threading.Event(), threading.Event()
        job = self.dispatch()
        def delayed(context):
            started.set()
            release.wait(timeout=3)
            return {'action':'reply','text':'旧回复'}, {}
        runner = self.ap._run_bot
        def observe(*args):
            try:
                runner(*args)
            finally:
                finished.set()
        with patch.object(self.bot,'decide',side_effect=delayed), patch.object(self.ap,'_run_bot',side_effect=observe):
            self.ap._tick_desks()
            self.assertTrue(started.wait(timeout=2))
            self.dispatch('新消息')
            release.set()
            self.assertTrue(finished.wait(timeout=2))
        self.assertEqual(job['status'],'queued')
        self.assertFalse(job.get('reply'))
        self.assertFalse(self.ap.browser.commands)

    def test_failure_falls_back_once(self):
        job = self.dispatch()
        with patch.object(self.bot,'decide',side_effect=TimeoutError):
            self.ap._run_bot(*self.run_worker())
        self.ap._tick_desks()
        self.assertEqual(job['worker'],'chat-1')
        self.assertEqual(self.ap.bot_usage['fallback'],1)

    def test_stop_invalidates_callback(self):
        job = self.dispatch()
        args = self.run_worker()
        self.ap.set_on(False)
        with patch.object(self.bot,'decide',return_value=({'action':'reply','text':'旧内容'},{})):
            self.ap._run_bot(*args)
        self.assertEqual(job['status'],'queued')
        self.assertFalse(job.get('reply'))

    def test_handoff(self):
        job = self.dispatch()
        with patch.object(self.bot,'decide',return_value=({'action':'handoff','severity':'must','holding':'不能发'},{})):
            self.ap._run_bot(*self.run_worker())
        self.assertEqual(job['status'],'handoff')
        self.assertIsNone(job['holding'])

    def test_bot_profile_is_optional_and_does_not_change_routing(self):
        job = self.dispatch()
        profile = {**self.channel, 'bot_name':'小满','bot_identity':'品牌合作'}
        self.ap.configure({'bot':profile})
        self.ap.configure({'channels':[self.channel]})
        self.assertIn('品牌合作', self.ap._bot_context(job)[0])
        self.assertEqual(job['channel'],'Instagram')
        self.assertEqual(self.ap.config['channels'][0]['bot_name'],'小满')
        with self.assertRaises(ValueError):
            self.ap.configure({'bot':{**profile,'url':'https://wrong'}})
        self.ap.configure({'bot':{**profile,'bot_identity':'','bot_name':''}})
        self.assertNotIn('品牌合作',self.ap._bot_context(job)[0])

    def test_long_term_contact_memory_and_bot_instruction_after_restart(self):
        self.ap.configure({'bot':{**self.channel,'bot_instruction':'先问颜色'}})
        job = self.dispatch()
        with patch.object(self.bot,'decide',return_value=({'action':'skip','summary':'想要白色','facts':['下周到店'],'stage':'预约'},{})):
            self.ap._run_bot(*self.run_worker())
        self.ap.close()
        self.ap = Autopilot(self.root, start_chat=self.chats.start, chat_status=self.chats.status,
                            browser=FakeBrowser(), bot=self.bot, autostart=False)
        self.addCleanup(self.ap.close)
        self.ap.config['on'] = True
        same = self.dispatch('还有其他型号吗')
        self.assertEqual(same['key'],job['key'])
        system, data = self.ap._bot_context(same)
        self.assertIn('先问颜色',system)
        self.assertIn('先问颜色',self.ap.desk_prompt(same))
        for text in ('想要白色','下周到店','预约'):
            self.assertIn(text,data)
        other = self.dispatch('还有其他型号吗',name='bob')
        self.assertNotIn('下周到店',self.ap._bot_context(other)[1])
        self.ap.configure({'bot':{**self.channel,'bot_instruction':''}})
        self.assertNotIn('先问颜色',self.ap._bot_context(same)[0])

    def test_scope_cache_and_reload(self):
        for topic in ('寄样','邀约'):
            (self.content.playbook/(topic+'.md')).write_text('<!-- 场景关键词：'+topic+' -->\n'+topic+'专用')
        (self.content.playbook/'general.md').write_text('始终生效')
        a = self.ap._bot_context(self.dispatch())
        b = self.ap._bot_context(self.dispatch(name='bob'))
        self.assertEqual(a[0],b[0])
        self.assertNotIn('alice',b[1])
        self.assertIn('寄样专用',a[0])
        self.assertNotIn('邀约专用',a[0])
        self.assertIn('始终生效',a[0])
        (self.content.knowledge/'new.md').write_text('寄样上限两件')
        self.assertIn('寄样上限两件',self.ap._bot_context(self.dispatch(name='cara'))[1])

    def test_safety_and_history(self):
        job = self.dispatch('我要退款')
        self.assertIsNone(self.ap._bot_context(job))
        job = self.dispatch(name='bob')
        for key in ('group_draft','followup'):
            self.assertIsNone(self.ap._bot_context({**job,key:True}))
        for payload in ({'action':'reply','text':'【待确认】'}, {'action':'reply','text':'ok','job':'foreign'},
                        {'action':'reply','text':'ok','achieved':'false'}, {'action':'handoff'}, {}):
            self.assertIsNone(validate(payload))
        tail = [{'from':'them','text':str(i)} for i in range(18)]
        self.assertEqual(recent_messages([{'from':'me','text':'old'}]+tail), tail)
