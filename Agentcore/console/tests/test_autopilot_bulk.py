import tempfile
from pathlib import Path
import unittest
from test_autopilot import FakeBrowser, FakeChats
from autopilot import Autopilot


class BulkReplyTests(unittest.TestCase):
    def test_bulk_entry_progress_waits_for_delivery_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            chats=FakeChats()
            ap=Autopilot(Path(tmp),start_chat=chats.start,chat_status=chats.status,browser=FakeBrowser())
            ap.configure({'channels':[{'name':'Instagram','url':'https://www.instagram.com/direct/inbox/'}],
                          'pace':{'read_min':0,'read_max':0}})
            ap.config['on']=True
            jid=ap.dispatch({'channel':'Instagram','recipient':'alice','messages':[{'from':'them','text':'Hello'}]})['job']
            ap._tick_desks()
            ap.reply({'job':jid,'action':'reply','text':'A prepared reply'})
            job=ap.jobs[jid];chats.finish(job['worker']);ap._start_send([job]);actor=ap.run['chat_id']
            self.assertEqual(job['sender'],actor)
            ap.browser_progress(actor,'fill',['e3','A prepared reply'])
            self.assertEqual(job['send_phase'],'typing')
            ap.browser_progress(actor,'fill',['e3','A prepared reply'],completed=True)
            self.assertEqual(job['send_phase'],'ready_to_submit')
            self.assertEqual(job['status'],'sending')
            ap.browser_progress(actor,'press',['Enter'],completed=True)
            self.assertEqual(job['send_phase'],'confirming')
            self.assertEqual(job['status'],'sending')
