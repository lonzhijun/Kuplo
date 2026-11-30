"""Creator review and contact routing, with no external sends."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]));sys.path.insert(0,str(Path(__file__).parents[2]/'lib'))
from autopilot import Autopilot
from creatorops import index
from test_autopilot import FakeBrowser,FakeChats

class CreatorContactTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.env=patch.dict(os.environ,{'CREATOROPS_DB':str(self.root/'creators.db')});self.env.start()
        self.ap=Autopilot(self.root/'ap',start_chat=FakeChats().start,chat_status=lambda _: 'done',browser=FakeBrowser())
        self.ap.configure({'channels':[{'id':'ig','name':'Instagram','url':'https://instagram.com/direct/inbox/'},{'id':'dy','name':'抖音','url':'https://douyin.com/chat'}]})
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def creator(self,platform,handle='person',**extra):
        conn=index.connect()
        try:cid=index.upsert_creator(conn,{'platform':platform,'handle':handle,**extra});conn.commit();return cid
        finally:conn.close()
    def actions(self):
        from creator_actions import CreatorActions
        return CreatorActions(self.root/'actions',index=index,autopilot=self.ap)
    def test_multiple_inboxes_require_explicit_choice_and_invalid_never_falls_back(self):
        for channel in [None,'missing']:
            with self.assertRaises(ValueError):self.ap.outreach({'recipient':'person','channel':channel})
        result=self.ap.outreach({'recipient':'person','channel':'dy'})
        self.assertEqual(self.ap.jobs[result['job']]['channel'],'抖音')
    def test_options_keep_douyin_and_tiktok_separate(self):
        cid=self.creator('douyin',url='https://douyin.com/user/abc')
        options=self.actions().options([cid])['creators'][0]['channels']
        self.assertEqual([c['id'] for c in options],['dy'])
        cid2=self.creator('tiktok',url='https://tiktok.com/@person')
        self.assertEqual(self.actions().options([cid2])['creators'][0]['channels'],[])
    def test_remove_and_restore_keep_history_but_hide_from_lists_and_stats(self):
        cid=self.creator('instagram');actions=self.actions()
        actions.remove([cid]);conn=index.connect()
        try:
            self.assertEqual(index.query_creators(conn),[]);self.assertEqual(index.stats(conn)['creators'],0)
            self.assertEqual(len(index.get_creators(conn,[cid])),1)
        finally:conn.close()
        actions.remove([cid],restore=True);conn=index.connect()
        try:self.assertEqual(len(index.query_creators(conn)),1)
        finally:conn.close()
    def test_contact_requires_confirmation_valid_channel_and_is_idempotent(self):
        cid=self.creator('douyin',url='https://douyin.com/user/abc');actions=self.actions()
        body={'request_id':'batch-1','items':[{'id':cid,'channel':'dy'}]}
        with self.assertRaises(ValueError):actions.contact(body)
        result=actions.contact({**body,'confirmed':True})
        self.assertEqual(len(result['queued']),1);self.assertEqual(len(self.ap.jobs),1)
        again=actions.contact({**body,'confirmed':True})
        self.assertEqual(again['queued'],result['queued']);self.assertEqual(len(self.ap.jobs),1)
        job=next(iter(self.ap.jobs.values()));self.assertEqual(job['inbox'],'https://douyin.com/chat')
        self.assertEqual(job['profile_url'],'https://douyin.com/user/abc')
    def test_incompatible_or_removed_creator_is_never_sent(self):
        cid=self.creator('douyin');actions=self.actions()
        result=actions.contact({'request_id':'bad','confirmed':True,'items':[{'id':cid,'channel':'ig'}]})
        self.assertEqual(len(result['failed']),1);self.assertFalse(self.ap.jobs)
        actions.remove([cid]);result=actions.contact({'request_id':'removed','confirmed':True,'items':[{'id':cid,'channel':'dy'}]})
        self.assertEqual(len(result['failed']),1);self.assertFalse(self.ap.jobs)
    def test_receipt_write_retry_does_not_queue_a_second_job(self):
        cid=self.creator('douyin');actions=self.actions();body={'request_id':'retry','confirmed':True,'items':[{'id':cid,'channel':'dy'}]}
        first=actions.contact(body);(actions.root/'contact-batches.json').unlink()
        second=self.actions().contact(body)
        self.assertEqual(first['queued'],second['queued']);self.assertEqual(len(self.ap.jobs),1)
    def test_contacted_stage_changes_only_after_confirmed_send(self):
        cid=self.creator('douyin');actions=self.actions()
        result=actions.contact({'request_id':'stage','confirmed':True,'items':[{'id':cid,'channel':'dy'}]});job=self.ap.jobs[result['queued'][0]['job']]
        actions.record_sent(job);conn=index.connect()
        try:self.assertEqual(index.get_creators(conn,[cid])[0]['stage'],'new')
        finally:conn.close()
        job['status']='sent';actions.record_sent(job);conn=index.connect()
        try:self.assertEqual(index.get_creators(conn,[cid])[0]['stage'],'contacted')
        finally:conn.close()
    def test_custom_website_matches_by_host_and_conflicting_profile_is_blocked(self):
        self.ap.configure({'channels':[{'id':'custom','name':'自建社区','url':'https://private.example/inbox'}]})
        cid=self.creator('web',url='https://private.example/people/person')
        self.assertEqual(self.actions().options([cid])['creators'][0]['channels'][0]['id'],'custom')
        cid2=self.creator('instagram',url='https://douyin.com/user/person')
        self.assertEqual(self.actions().options([cid2])['creators'][0]['channels'],[])
