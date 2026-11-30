import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from autopilot import Autopilot
from test_autopilot import FakeBrowser,FakeChats

class CancelSendTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.chats=FakeChats()
        self.ap=Autopilot(Path(self.tmp.name),start_chat=self.chats.start,chat_status=self.chats.status,browser=FakeBrowser(),stop_chat=lambda actor:self.chats.chats[actor].update(status='stopped'))
        self.ap.configure({'channels':[{'id':'ig','name':'Instagram','url':'https://instagram.com/direct/inbox/'}]})
    def tearDown(self):self.tmp.cleanup()
    def ready(self,name):
        jid=self.ap.dispatch({'channel':'Instagram','recipient':name,'messages':[{'from':'them','text':'hello'}]})['job']
        self.ap.jobs[jid].update(status='ready',reply='Hi',send_after=0)
        return self.ap.jobs[jid]
    def test_waiting_reply_can_be_cancelled_without_automatic_redispatch(self):
        job=self.ready('Alice');result=self.ap.cancel_send(job['id'])
        self.assertEqual(job['status'],'cancelled');self.assertFalse(result['requires_check'])
        self.assertEqual(self.ap.snapshot()['queue'],[])
        again=self.ap.dispatch({'channel':'Instagram','recipient':'Alice','messages':[{'from':'them','text':'hello'}]})
        self.assertTrue(again['ignored'])
        self.assertEqual(self.ap.cancel_send(job['id'])['status'],'cancelled')
    def test_active_sender_stops_and_late_callbacks_cannot_confirm_send(self):
        first=self.ready('Alice');second=self.ready('Bob');self.ap.config['on']=True
        self.ap._start_send([first,second]);actor=self.ap.run['chat_id'];first['send_phase']='submitting'
        result=self.ap.cancel_send(first['id'])
        self.assertTrue(result['requires_check']);self.assertEqual(first['status'],'handoff')
        self.assertEqual(second['status'],'ready');self.assertIsNone(self.ap.run)
        self.assertFalse(self.ap.browser_actor_allowed(actor))
        self.assertTrue(self.ap.sent({'job':first['id'],'chat_id':actor,'ok':True})['ignored'])
        self.ap.config['on']=False
    def test_cancelling_unstarted_batch_item_does_not_claim_active_send_was_cancelled(self):
        first=self.ready('Alice');second=self.ready('Bob');self.ap.config['on']=True
        self.ap._start_send([first,second]);result=self.ap.cancel_send(second['id'])
        self.assertEqual(second['status'],'cancelled');self.assertFalse(result['requires_check'])
        self.assertEqual(first['status'],'handoff')
        self.ap.config['on']=False
    def test_already_sent_cannot_be_relabelled_cancelled(self):
        job=self.ready('Alice');job['status']='sent'
        with self.assertRaises(ValueError):self.ap.cancel_send(job['id'])
        self.assertEqual(job['status'],'sent')
    def test_cancellation_intent_revokes_actor_before_browser_command_finishes(self):
        first=self.ready('Alice');self.ap.config['on']=True;self.ap._start_send([first]);actor=self.ap.run['chat_id']
        result=self.ap.request_cancel_send(first['id'])
        self.assertTrue(result['pending']);self.assertFalse(self.ap.browser_actor_allowed(actor))
        self.assertTrue(self.ap.run['cancel_requested']);self.assertTrue(self.ap._browser_run_busy())
        self.assertTrue(self.ap.sent({'job':first['id'],'ok':True,'chat_id':actor})['ignored'])
        self.ap.cancel_send(first['id']);self.ap.config['on']=False
    def test_cancel_drafting_ignores_late_worker_reply(self):
        job=self.ready('Alice');job.update(status='thinking',worker=None)
        self.ap.cancel_send(job['id'])
        self.assertEqual(job['status'],'cancelled')
        self.assertTrue(self.ap.reply({'job':job['id'],'action':'reply','text':'Late draft'})['ignored'])
    def test_retired_sender_cannot_create_a_late_browser_handoff(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        from test_overview import server
        job=self.ready('Alice');self.ap.config['on']=True;self.ap._start_send([job]);actor=self.ap.run['chat_id']
        self.ap.request_cancel_send(job['id'])
        browser=SimpleNamespace(commands=threading.RLock(),handoff=lambda body:self.fail('Late handoff must not run'))
        with patch.object(server,'BROWSER',browser),patch.object(server,'AUTOPILOT',self.ap):
            with self.assertRaises(ValueError):server.browser_handoff({'chat_id':actor,'reason':'Late'})
        self.ap.cancel_send(job['id']);self.ap.config['on']=False
