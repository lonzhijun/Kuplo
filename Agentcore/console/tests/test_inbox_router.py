"""Noisy group rooms never consume a reply desk or another inbox's context."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
from autopilot import Autopilot
from test_autopilot import FakeBrowser,FakeChats

class RouterChats(FakeChats):
    def start(self,prompt,title,session_key=None):
        return super().start(prompt,title)
    def stop(self,cid):
        self.chats[cid]['status']='stopped'

class InboxRouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.browser=FakeBrowser();self.chats=RouterChats()
        self.ap=Autopilot(Path(self.tmp.name),start_chat=self.chats.start,chat_status=self.chats.status,browser=self.browser,stop_chat=self.chats.stop)
        self.ap.configure({'channels':[{'id':'ig','name':'Instagram','url':'https://instagram.com/direct/inbox/'},{'id':'dy','name':'抖音','url':'https://douyin.com/chat'}]})
        self.ap.config['on']=True
    def tearDown(self):self.ap.config['on']=False;self.tmp.cleanup()
    def dispatch(self,name,channel='Instagram',**extra):
        return self.ap.dispatch({'channel':channel,'recipient':name,'messages':[{'from':'them','text':'Hello'}],**extra})
    def test_group_and_suspected_group_do_not_queue_even_when_forced(self):
        for name,extra in [('Room',{'conversation_type':'group'}),('粉丝群',{'force':True})]:
            result=self.dispatch(name,**extra)
            self.assertIn('skipped',result)
        self.assertEqual(len(self.ap.jobs),0)
        c=next(c for c in self.ap.conversations.values() if c['recipient']=='粉丝群')
        self.ap.classify_conversation(c['key'],'direct')
        self.assertIn('job',self.dispatch('粉丝群'))
    def test_late_group_detection_blocks_existing_reply_and_followup(self):
        jid=self.dispatch('Room')['job'];job=self.ap.jobs[jid];job.update(status='ready',reply='Draft')
        self.ap.update_conversation({'channel':'Instagram','recipient':'Room','conversation_type':'group'})
        self.assertFalse(self.ap._eligible(job))
        c=self.ap.conversations[job['key']];c.update(last_out='2020-01-01T00:00:00',last_in='2019-01-01T00:00:00')
        self.assertFalse(self.ap._followups_due(self.ap.config['channels'][0]))
    def test_desk_slots_are_shared_between_inboxes(self):
        for i in range(6):self.dispatch('IG'+str(i))
        self.dispatch('DY','抖音');self.ap._tick_desks()
        active=[j for j in self.ap.jobs.values() if j['status']=='thinking']
        self.assertIn('抖音',[j['channel'] for j in active])
    def test_scan_context_never_includes_another_inbox_jobs(self):
        self.dispatch('PRIVATE-DY-CONTEXT','抖音')
        prompt=self.ap.scan_prompt(self.ap.config['channels'][0],'new event')
        self.assertNotIn('PRIVATE-DY-CONTEXT',prompt)
        self.assertIn('群聊',prompt)
    def test_group_preview_changes_do_not_wake_model(self):
        page={'kind':'inbox','items':[{'recipient':'Friends','conversation_type':'group','conversation_id':'g','url':'https://douyin.com/chat','preview':'noise'}]}
        def command(body):return {'output':json.dumps(page) if body['action']=='eval' else ''}
        self.browser.command=command
        ch=self.ap.config['channels'][1];first=self.ap._probe(ch)
        page['items'][0]['preview']='more noise'
        self.assertEqual(first,self.ap._probe(ch))
        page['items'].append({'recipient':'Alice','conversation_type':'direct','conversation_id':'a','url':'https://douyin.com/chat','preview':'hello'})
        self.assertNotEqual(first,self.ap._probe(ch))
    def test_ready_inbox_turns_are_fair(self):
        now=time.time()
        for ch in self.ap.config['channels']:self.ap.watch[ch['id']]={'wake_at':now-1,'last_scan':now if ch['id']=='ig' else 0}
        self.ap._tick_watch(now)
        self.assertEqual(self.ap.run['channel'],'抖音')

    def test_dispatch_payload_is_bounded_without_dropping_latest_message(self):
        result=self.ap.dispatch({'channel':'Instagram','recipient':'Alice','messages':[{'from':'them','text':str(i)+('x'*1999)} for i in range(40)]})
        messages=self.ap.jobs[result['job']]['messages']
        self.assertLessEqual(sum(len(m['text']) for m in messages),12000)
        self.assertTrue(messages[-1]['text'].startswith('39'))
    def test_scanner_cannot_downgrade_known_group(self):
        self.dispatch('Room',conversation_type='group')
        self.assertIn('skipped',self.dispatch('Room',conversation_type='direct',force=True))
    def test_scan_dispatch_batch_is_bounded(self):
        self.ap._start_scan(self.ap.config['channels'][0],'manual')
        actor=self.ap.run['chat_id']
        for i in range(3):self.assertIn('job',self.dispatch('Person'+str(i),chat_id=actor))
        self.assertTrue(self.dispatch('Fourth',chat_id=actor)['ignored'])
        self.assertEqual(len(self.ap.jobs),3)
    def test_group_only_inventory_does_not_start_initial_scan(self):
        self.browser.command=lambda body: {'output':json.dumps({'kind':'inbox','items':[{'recipient':'粉丝群','conversation_type':'group'}]}) if body['action']=='eval' else ''}
        self.ap._tick_watch(time.time())
        self.assertTrue(all('wake_at' not in w for w in self.ap.watch.values()))
    def test_manual_single_chat_confirmation_overrides_name_hint_in_probe(self):
        c=self.ap._dossier('抖音','个人群','https://douyin.com/chat',conversation_id='a')
        self.ap.classify_conversation(c['key'],'direct')
        self.browser.command=lambda body: {'output':json.dumps({'kind':'inbox','items':[{'recipient':'个人群','conversation_type':'suspected_group','url':'https://douyin.com/chat','conversation_id':'a','preview':'Hello'}]}) if body['action']=='eval' else ''}
        self.ap._probe(self.ap.config['channels'][1])
        self.assertEqual(len(self.ap.watch['dy']['candidates']),1)

    def test_probe_group_observation_persists_and_cancels_old_ready_reply(self):
        jid=self.dispatch('Room','抖音',url='https://douyin.com/chat',conversation_id='g')['job']
        job=self.ap.jobs[jid];job.update(status='ready',reply='Must not send')
        self.browser.command=lambda body:{'output':json.dumps({'kind':'inbox','items':[{'recipient':'Room','conversation_type':'group','url':'https://douyin.com/chat','conversation_id':'g','preview':'Group noise'}]}) if body['action']=='eval' else ''}
        self.ap._probe(self.ap.config['channels'][1])
        self.assertEqual(self.ap.conversations[job['key']]['conversation_type'],'group')
        self.assertEqual(job['status'],'skipped')
        self.assertFalse(self.ap._eligible(job))
    def test_sender_requeue_keeps_message_budget(self):
        jid=self.dispatch('Alice')['job'];job=self.ap.jobs[jid];job.update(status='sending',reply='Draft')
        self.ap.sent({'job':jid,'requeue':True,'messages':[{'from':'them','text':str(i)+'x'*1999} for i in range(40)]})
        self.assertLessEqual(sum(len(m['text']) for m in job['messages']),12000)
    def test_group_classification_survives_identity_merge(self):
        from conversation_identity import merge_records
        from inbox_routing import room_type
        old={'key':'old','recipient':'Room','status':'active','conversation_type':'direct'}
        group={'key':'new','recipient':'Alias','status':'active','conversation_type':'group'}
        self.assertEqual(room_type(merge_records(old,group)),'group')
        corrected={'key':'corrected','recipient':'个人群','status':'active','conversation_type':'direct','type_confirmed_by_user':True}
        suspect={'key':'suspect','recipient':'个人群','status':'active','conversation_type':'suspected_group'}
        self.assertEqual(room_type(merge_records(corrected,suspect)),'direct')

    def test_group_correction_does_not_permanently_deduplicate_pending_message(self):
        first=self.dispatch('Room')['job']
        self.ap.update_conversation({'channel':'Instagram','recipient':'Room','conversation_type':'suspected_group'})
        self.assertEqual(self.ap.jobs[first]['status'],'skipped')
        self.ap.classify_conversation(self.ap.jobs[first]['key'],'direct')
        result=self.dispatch('Room')
        self.assertIn('job',result)
        self.assertNotEqual(result['job'],first)
        self.assertEqual(self.ap.jobs[result['job']]['status'],'queued')
        self.assertTrue(self.ap._eligible(self.ap.jobs[result['job']]))

    def test_scan_time_budget_excludes_manual_verification(self):
        self.ap._start_scan(self.ap.config['channels'][0],'manual')
        self.ap.run['started']=time.time()-600
        self.browser.state['state']='waiting_for_user'
        self.assertTrue(self.ap._browser_run_busy())
        actor=self.ap.run['chat_id']
        self.assertEqual(self.chats.status(actor),'running')
        self.ap.run['human_wait_started']=time.time()-600
        self.browser.state['state']='ready'
        self.assertTrue(self.ap._browser_run_busy())
        self.assertEqual(self.ap.run['chat_id'],actor)
