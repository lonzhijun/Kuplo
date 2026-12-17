"""Web conversations drive the real harness protocol, never discovery routing."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

MODULE = Path(__file__).parents[1] / 'agent_chat.py'

class AgentChatTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('agent_chat', MODULE)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # A protocol peer, not a model mock: validates request/notification ordering.
        peer = self.root / 'peer.py'
        peer.write_text('''import json,sys,os
sid=''; text=''; resumed=False;wait_id=None;answers=0;effort=None
for line in sys.stdin:
 r=json.loads(line);m=r.get('method');p=r.get('params',{});out={}
 if m is None and text=='questions':
  answers+=1
  if answers<2:continue
  r['id']=wait_id;text='answered';m='session/wait'
 if m=='initialize':effort=p.get('reasoningEffort')
 if m=='session/resume':resumed=True
 if m=='session/working-directory/set':
  open('resumed-cwd.txt','w').write(p['path'])
 if m=='session/prompt':
  sid=p['sessionId'];text=p['contentBlocks'][0]['text'];out={'messageId':'m1'}
 if m=='session/wait':
  if text=='effort':text=str(effort)
  if text=='operation-id':text=os.environ.get('CREATOROPS_AGENT_TASK_ID','missing')
  if text=='wait' or text.endswith('pause-for-test'):continue
  if text=='usage':
   for n in (10,20):
    usage=dict(inputTokens=n,cacheReadTokens=5,outputTokens=2)
    print(json.dumps(dict(method='session.event',params=dict(sessionId=sid,event=dict(type='assistant/message',data=dict(usage=usage))))),flush=True)
  if text=='questions':
   wait_id=r['id']
   for i in range(2):print(json.dumps({'jsonrpc':'2.0','id':'ask-'+str(i),'method':'user-question/ask','params':{'sessionId':sid,'requestId':'question-'+str(i),'questions':[{'id':'choice','question':'选择方向','options':[{'label':'继续'}]}]}}),flush=True)
   continue
  print(json.dumps({'method':'session.event','params':{'sessionId':sid,'event':{'type':'assistant/message','data':{'message':{'content':[{'type':'text','text':('continued: ' if resumed else 'reply: ')+text}]}}}}}),flush=True)
  print(json.dumps({'method':'session.event','params':{'sessionId':sid,'event':{'type':'turn/end','data':{'reason':{'kind':'error' if text=='fail' else 'completed'}}}}}),flush=True)
 print(json.dumps({'jsonrpc':'2.0','id':r['id'],'result':out}),flush=True)
 if m=='shutdown':break
''')
        self.service = self.module.AgentChat(self.root/'chats', self.root, [sys.executable,str(peer)], lambda:{})

    def tearDown(self):
        if hasattr(self, 'service'):
            self.service.close()
        if hasattr(self, 'tmp'):
            self.tmp.cleanup()

    def wait(self, sid):
        for _ in range(200):
            data=self.service.get(sid)
            if data['status'] not in {'running','waiting','stopping'}:return data
            time.sleep(.02)
        self.fail('run did not settle')

    def delegation(self):
        refs = [dict(id=n,name=n,url='https://example.org/'+n) for n in ('A','B')]
        targets = [dict(ref=r,label=r['name']) for r in refs]
        return targets, lambda t:(t['ref'], t['label'], 'context-'+t['label'])

    def test_coordinator_collects_only_current_replies_and_does_not_replay(self):
        targets, resolve = self.delegation()
        old = self.service.send(dict(text='old-secret'),bot_ref=targets[0]['ref'])
        self.wait(old['id'])
        task = self.service.send(dict(text='汇总私信'),delegation=(targets,resolve))
        done = self.wait(task['id'])
        a,b = done['delegations']
        self.assertEqual(a['chat_id'],old['id'])
        self.assertEqual([a['status'],b['status']],['done','done'])
        report = done['messages'][-1]['text']
        self.assertNotIn('old-secret',report)
        for name in ('A','B'):
            self.assertIn('context-'+name,report)
        self.service.send(dict(id=task['id'],text='分析'))
        answer = self.wait(task['id'])['messages'][-1]['text']
        self.assertIn('context-B',answer)
        self.assertEqual(len(self.service.get(b['chat_id'])['messages']),2)

    def test_stop_coordinator_stops_current_and_skips_next(self):
        task = self.service.send(dict(text='pause-for-test'),delegation=self.delegation())
        for _ in range(100):
            if self.service.get(task['id'])['delegations'][0].get('chat_id'):
                break
            time.sleep(.01)
        self.service.stop(task['id'])
        done = self.wait(task['id'])
        self.assertEqual(done['status'],'stopped')
        self.assertEqual([r['status'] for r in done['delegations']],['stopped','skipped'])

    def test_coordinator_rechecks_each_inbox(self):
        targets, resolve = self.delegation()
        def check(t):
            if t == targets[1]:
                raise ValueError('已停用')
            return resolve(t)
        task = self.service.send(dict(text='汇总'),delegation=(targets,check))
        done = self.wait(task['id'])
        self.assertEqual(done['status'],'error')
        self.assertIn('已停用',done['messages'][-1]['text'])
        self.assertNotIn('chat_id',done['delegations'][1])

    def test_literal_prompt_and_durable_followup(self):
        text='你能做什么？ $(touch should-not-exist)'
        first=self.service.send({'text':text})
        done=self.wait(first['id'])
        self.assertEqual(done['status'],'done')
        self.assertEqual(done['messages'][-1]['text'],'reply: '+text)
        second=self.service.send({'id':first['id'],'text':'继续刚才的话题'})
        done=self.wait(second['id'])
        self.assertEqual(done['messages'][-1]['text'],'continued: 继续刚才的话题')
        self.assertEqual(len(done['messages']),4)
        self.assertFalse((self.root/'should-not-exist').exists())

    def test_busy_session_rejects_duplicate_and_can_stop(self):
        first=self.service.send({'text':'wait'})
        with self.assertRaises(ValueError):self.service.send({'id':first['id'],'text':'duplicate'})
        self.service.stop(first['id'])
        self.assertEqual(self.wait(first['id'])['status'],'stopped')

    def test_question_queue_and_stale_answer(self):
        first=self.service.send({'text':'questions'})
        for _ in range(100):
            data=self.service.get(first['id'])
            if data.get('pending'):break
            time.sleep(.02)
        self.assertEqual(data['pending']['rpcId'],'ask-0')
        with self.assertRaises(ValueError):self.service.answer({'id':first['id'],'rpcId':'stale','result':{}})
        self.service.answer({'id':first['id'],'rpcId':'ask-0','result':{'answers':[{'id':'choice','selected':['继续']}]}})
        self.assertEqual(self.service.get(first['id'])['pending']['rpcId'],'ask-1')
        self.service.answer({'id':first['id'],'rpcId':'ask-1','result':{'answers':[{'id':'choice','selected':['继续']}]}})
        self.assertEqual(self.wait(first['id'])['status'],'done')

    def test_terminal_error_is_not_success(self):
        first=self.service.send({'text':'fail'})
        result = self.wait(first['id'])
        self.assertEqual(result['status'], 'error')
        self.assertTrue(result['prompt_dispatched'])

    def test_failed_runtime_start_does_not_dispatch_prompt(self):
        self.service.command = [str(self.root / 'missing-agent-runtime')]
        first = self.service.send({'text': 'This cannot start'})
        result = self.wait(first['id'])
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['turn_id'], first['turn_id'])
        self.assertFalse(result['prompt_dispatched'])

    def test_unknown_session_cannot_be_adopted(self):
        with self.assertRaises(ValueError):self.service.send({'id':'../../secret','text':'hello'})
        self.assertEqual(self.service.list(),[])

    def test_handoff_resume_reuses_the_original_operation_id(self):
        first=self.service.send({'text':'operation-id','operation_id':'search-before-login'})
        done=self.wait(first['id'])
        self.assertIn('search-before-login',done['messages'][-1]['text'])
        self.service.send({'id':first['id'],'text':'operation-id','operation_id':'search-before-login'})
        self.assertIn('search-before-login',self.wait(first['id'])['messages'][-1]['text'])

    def test_duty_conversation_reuses_runtime_session_and_isolated_memory(self):
        first = self.service.send({'text': 'hello'}, unattended=True, session_key='Instagram:michazo')
        self.wait(first['id'])
        second = self.service.send({'text': 'continue'}, unattended=True, session_key='Instagram:michazo')
        done = self.wait(second['id'])
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(first['session'], second['session'])
        self.assertEqual(done['messages'][-1]['text'], 'continued: continue')
        other = self.service.send({'text': 'other'}, unattended=True, session_key='X:michazo')
        self.wait(other['id'])
        self.assertNotEqual(other['id'], first['id'])

    def test_duty_rollover_preserves_logical_chat_and_inherits_current_dossier(self):
        first = self.service.send({'text': 'initial memory'}, unattended=True, session_key='Instagram:alice')
        self.wait(first['id'])
        self.service.chats[first['id']]['context_turns'] = self.module.DUTY_CONTEXT_TURNS
        second = self.service.send({'text': 'Current dossier: confirmed Tuesday, latest message: 3pm'}, unattended=True, session_key='Instagram:alice')
        done = self.wait(second['id'])
        self.assertEqual(first['id'], second['id'])
        self.assertNotEqual(first['session'], second['session'])
        self.assertEqual(done['context_generation'], 2)
        self.assertEqual(done['session_history'][-1]['session'], first['session'])
        self.assertEqual(len(done['messages']), 4)
        self.assertIn('Current dossier: confirmed Tuesday', done['messages'][-1]['text'])
        self.assertNotIn('continued:', done['messages'][-1]['text'])

    def test_turn_usage_sums_calls_without_carrying_over_or_inflating_context(self):
        first = self.service.send({'text':'usage'}, unattended=True, session_key='Instagram:alice')
        done = self.wait(first['id'])
        self.assertEqual(done['context_tokens'],25)
        self.assertEqual(done['runs'][-1]['turn_usage'],dict(calls=2,prompt_tokens=40,completion_tokens=4,prompt_cache_hit_tokens=10))
        second = self.service.send({'text':'next'}, unattended=True, session_key='Instagram:alice')
        self.assertEqual(self.wait(second['id'])['runs'][-1]['turn_usage']['calls'],0)
        self.assertEqual(self.service.duty_usage['calls'],2)

    def test_context_usage_pressure_rotates_only_at_next_duty_turn(self):
        first=self.service.send({'text':'first'},unattended=True,session_key='Instagram:alice')
        self.wait(first['id'])
        for kind,payload in [('request/context',{'contextWindow':1000}),('assistant/message',{'usage':{'inputTokens':100,'cacheReadTokens':650},'message':{'content':[]}})]:
            self.service._notification(first['id'],{'method':'session.event','params':{'sessionId':first['session'],'event':{'type':kind,'data':payload}}})
        self.assertEqual(self.service.get(first['id'])['session'],first['session'])
        second=self.service.send({'text':'Latest dossier and messages'},unattended=True,session_key='Instagram:alice')
        done=self.wait(second['id'])
        self.assertNotEqual(done['session'],first['session'])
        self.assertEqual(len(done['runs']),2)
        self.assertEqual(done['runs'][0]['session'],first['session'])
        self.assertEqual([r['message_end'] for r in done['runs']],[2,4])

    def test_default_reasoning_is_low_and_environment_override_is_honored(self):
        from unittest.mock import patch
        with patch.dict('os.environ', {'CREATOROPS_AGENT_REASONING': 'low'}):
            first = self.service.send({'text': 'effort'})
            self.assertEqual(self.wait(first['id'])['messages'][-1]['text'], 'reply: low')
        with patch.dict('os.environ', {'CREATOROPS_AGENT_REASONING': 'high'}):
            second = self.service.send({'text': 'effort'})
            self.assertEqual(self.wait(second['id'])['messages'][-1]['text'], 'reply: high')

    def test_chat_management_is_durable_and_does_not_change_activity_time(self):
        chat = self.service.send({'text': 'hello'})
        done = self.wait(chat['id'])
        changed = self.service.manage({'id': chat['id'], 'action': 'rename', 'title': '合作计划'})
        self.assertEqual(changed['title'], '合作计划')
        self.service.manage({'id': chat['id'], 'action': 'pin', 'value': True})
        self.service.manage({'id': chat['id'], 'action': 'favorite', 'value': True})
        listing = self.service.list()[0]
        self.assertTrue(listing['pinned'])
        self.assertTrue(listing['favorite'])
        self.assertEqual(listing['updated'], done['updated'])
        saved = json.loads((self.root/'chats'/(chat['id']+'.json')).read_text())
        self.assertEqual(saved['title'], '合作计划')
        self.assertTrue(saved['favorite'])
        self.service.manage({'id': chat['id'], 'action': 'delete'})
        self.assertEqual(self.service.list(), [])
        with self.assertRaises(ValueError): self.service.get(chat['id'])
        self.assertFalse((self.root/'chats'/(chat['id']+'.json')).exists())

    def test_management_rejects_busy_deletion_invalid_title_and_internal_tasks(self):
        chat = self.service.send({'text': 'wait'})
        with self.assertRaises(ValueError): self.service.manage({'id': chat['id'], 'action': 'delete'})
        with self.assertRaises(ValueError): self.service.manage({'id': chat['id'], 'action': 'rename', 'title': '   '})
        self.service.stop(chat['id']); self.wait(chat['id'])
        duty = self.service.send({'text': 'hello'}, unattended=True)
        self.wait(duty['id'])
        with self.assertRaises(ValueError): self.service.manage({'id': duty['id'], 'action': 'delete'})

    def test_resumed_session_uses_the_current_installed_product_directory(self):
        first = self.service.send({'text': 'before migration'})
        self.wait(first['id'])
        self.service.send({'id': first['id'], 'text': 'after migration'})
        self.wait(first['id'])
        record = self.root / 'resumed-cwd.txt'
        self.assertTrue(record.exists(), 'Resuming a migrated session must rebase its old workspace')
        self.assertEqual(record.read_text(), str(self.root))

if __name__=='__main__':unittest.main()
