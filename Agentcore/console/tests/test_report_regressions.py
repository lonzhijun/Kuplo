"""Regressions independently reproduced from the November usability report."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_autopilot import FakeBrowser, FakeChats
from autopilot import Autopilot
from test_overview import server
from creatorops import engine
from creatorops.providers.youtube import YouTubeProvider


class ReportRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.browser, self.chats = FakeBrowser(), FakeChats()
        self.ap = Autopilot(Path(self.tmp.name), start_chat=self.chats.start,
                            chat_status=self.chats.status, browser=self.browser, autostart=False)

    def uncertain(self):
        self.ap.conversations['one'] = {'key':'one','recipient':'alice','channel':'Instagram',
            'url':'https://instagram.com/direct/t/one/','status':'active','conversation_type':'direct'}
        self.ap.jobs['j1'] = {'id':'j1','key':'one','recipient':'alice','channel':'Instagram',
            'status':'handoff','created':'2026-11-29T01:00:00+00:00','updated':'2026-11-29T01:00:00+00:00',
            'reason':'发送结果未确认，请核对网页后再处理','send_phase':'confirming','reply':'hello','messages':[]}

    def test_job_handoff_is_visible_even_when_conversation_was_resumed(self):
        self.uncertain()
        with patch.object(server, 'AUTOPILOT', self.ap), patch.object(server, 'browser_bootstrap', return_value={
            'conversations':[],'browser':{'state':'ready'},'account':{}}), patch.object(server.AGENT_CHAT,'list',return_value=[]):
            overview = server.browser_overview()
        self.assertEqual(overview['metrics']['needsHuman'], 1)
        self.assertTrue(overview['handoffs'][0]['requires_check'])
        self.assertEqual(self.ap.snapshot()['counts']['handoff'], 1)
        self.assertEqual(self.ap.directory()['conversations'][0]['status'], 'handoff')
        self.assertFalse(self.ap._eligible(self.ap.jobs['j1']))

    def test_pausing_does_not_hide_unknown_send_and_explicit_verification_is_required(self):
        self.uncertain()
        self.ap.resolve('one', decision='defer')
        self.assertEqual(len(self.ap.handoffs()), 1)
        self.assertTrue(self.ap.handoffs()[0]['requires_check'])
        self.ap.verify_send('j1', 'sent')
        self.assertEqual(self.ap.jobs['j1']['status'], 'sent')
        self.assertEqual(self.ap.handoffs(), [])
        self.assertEqual(self.ap.handled, 1)
        self.ap.verify_send('j1', 'sent')
        self.assertEqual(self.ap.handled, 1)

    def test_verified_not_sent_resumes_duty_without_resending_the_same_job(self):
        self.uncertain()
        self.ap.verify_send('j1', 'not_sent')
        self.assertEqual(self.ap.jobs['j1']['status'], 'cancelled')
        # The person has looked at the page: duty resumes, the old job never resends itself.
        self.assertEqual(self.ap.conversations['one']['status'], 'active')
        self.assertNotIn(self.ap.jobs['j1']['status'], {'ready', 'sending', 'queued'})
        self.ap.resolve('one',decision='resume')
        self.assertEqual(self.ap.jobs['j1']['status'],'queued')

    def test_verification_returns_matching_browser_and_resumes_duty(self):
        from browser_workspace import BrowserWorkspace
        self.uncertain()
        browser=BrowserWorkspace(Path(self.tmp.name)/'browser',cli=[])
        browser.update(state='waiting_for_user', mode='managed', background=True,
                       handoff_chat=None, handoff_task='conversation-review:one')
        with patch.object(server,'AUTOPILOT',self.ap),patch.object(server,'BROWSER',browser),patch.object(server,'STATE',Path(self.tmp.name)),patch.object(browser,'invoke',return_value=''):
            server.verify_autopilot_send({'job':'j1','outcome':'not_sent'})
        self.assertEqual(browser.status()['state'],'ready')
        self.assertEqual(self.ap.conversations['one']['status'],'active')
        self.assertEqual(self.ap.jobs['j1']['status'],'cancelled')

    def test_a_second_uncertain_attempt_requires_a_new_verification(self):
        self.uncertain()
        self.ap.verify_send('j1','not_sent')
        self.ap.resolve('one',decision='resume')
        job=self.ap.jobs['j1']
        self.ap._unknown_send(job)
        self.ap.verify_send('j1','not_sent')
        self.assertEqual(job['status'],'cancelled')
        self.assertFalse(self.ap.handoffs())

    def test_uncertain_send_cannot_be_bypassed_by_force_dispatch_or_new_opener(self):
        self.uncertain()
        self.ap.configure({'channels':[{'id':'ig','name':'Instagram','url':'https://instagram.com/direct/inbox/'}]})
        result=self.ap.dispatch({'recipient':'alice','channel':'Instagram','force':True,'messages':[{'from':'them','text':'new message'}]})
        self.assertIn('skipped',result)
        with self.assertRaisesRegex(ValueError,'核对'):
            self.ap.outreach({'recipient':'alice','channel':'ig'})
        self.assertEqual(len(self.ap.jobs),1)

    def test_legacy_failed_uncertain_send_can_be_verified(self):
        self.uncertain();self.ap.jobs['j1']['status']='failed'
        self.assertTrue(self.ap.handoffs()[0]['requires_check'])
        self.ap.verify_send('j1','not_sent')
        self.assertFalse(self.ap.handoffs())

    def test_submission_failure_and_requeue_never_automatically_retry(self):
        for body in ({'ok':False},{'requeue':True}):
            self.uncertain();self.ap.jobs['j1']['status']='sending'
            result=self.ap.sent({'job':'j1',**body})
            self.assertEqual(result['status'],'handoff')
            self.assertEqual(self.ap.jobs['j1']['status'],'handoff')

    def test_retention_keeps_unresolved_failed_send_evidence(self):
        self.uncertain();self.ap.jobs['j1']['status']='failed'
        for i in range(160):
            self.ap.jobs[str(i)]={'id':str(i),'key':'one','status':'sent','updated':'2026-11-30T01:00:00+00:00'}
        self.ap._persist()
        self.assertIn('j1',self.ap.jobs)
        self.assertTrue(self.ap.handoffs()[0]['requires_check'])

    def test_groups_are_archived_and_not_counted_as_active(self):
        for key, kind in [('group','group'),('maybe','suspected_group'),('direct','direct')]:
            self.ap.conversations[key] = {'key':key,'recipient':key,'channel':'Test','status':'active','conversation_type':kind}
        snap = self.ap.snapshot()
        self.assertEqual(snap['counts']['active'], 1)
        self.assertEqual(snap['counts']['archived'], 2)
        self.assertEqual(next(c for c in snap['conversations'] if c['key']=='group')['status'], 'archived')

    def test_browser_ready_is_not_an_inbox_configuration(self):
        previous = server.ONBOARDING.state['scan'].get('state')
        try:
            with patch.object(server,'AUTOPILOT',self.ap), patch.object(server.BROWSER,'status',return_value={'state':'ready'}):
                self.assertFalse(server.setup_status()['inbox'])
                self.ap.configure({'channels':[{'url':'https://instagram.com/direct/inbox/'}]})
                self.assertFalse(server.setup_status()['inbox'])
                server.ONBOARDING.state['scan']['state'] = 'ready'
                self.assertTrue(server.setup_status()['inbox'])
        finally:
            server.ONBOARDING.state['scan']['state'] = previous

    def test_legacy_audit_event_retains_operation_detail_and_recipient(self):
        event = server.normalize_event({'type':'autopilot_sent','detail':'已回复 @alice',
                                        'recipient':'alice','at':'2026-11-29T01:00:00+00:00'})
        self.assertEqual(event['event'], 'autopilot_sent')
        self.assertEqual(event['note'], '已回复 @alice')
        self.assertEqual(event['recipient'], 'alice')

    def test_monitor_includes_autopilot_unknown_sends(self):
        self.uncertain()
        with patch.object(server,'AUTOPILOT',self.ap):
            jobs = server.monitor_jobs()['jobs']
        self.assertEqual(jobs[0]['state'], 'verify')
        self.assertEqual(jobs[0]['archive_key'], 'one')

    def test_youtube_search_does_not_claim_requested_niche_is_verified(self):
        data={'channelRenderer':{'title':{'simpleText':'Jetstar'},'navigationEndpoint':{'browseEndpoint':{'canonicalBaseUrl':'/@jetstar'}},'subscriberCountText':{'simpleText':'20K subscribers'}}}
        class Response:
            def read(self): return ('var ytInitialData = '+json.dumps(data)+';</script>').encode()
        with patch('creatorops.providers.youtube.urllib.request.urlopen',return_value=Response()):
            row=YouTubeProvider().search({'niche':'food','min_followers':10000,'max_followers':100000},1)[0]
        self.assertFalse(row.get('niche'))

    def test_unqualified_search_results_are_not_labeled_matched_creators(self):
        class Provider:
            platform='youtube'
            def available(self):return True
            def search(self, plan, count):return [{'platform':'youtube','handle':'jetstar','name':'Jetstar','followers':20000,'source':'youtube','bio':'Airline','location':None,'niche':None}]
        with patch.object(engine,'registry',return_value={'youtube':Provider()}):
            result=engine.search('墨尔本美食博主，粉丝1万到10万',providers=['youtube'],store=False)
        self.assertEqual(result['results'], [])
        self.assertEqual(len(result['unverified']),1)



class PermissionRegressions(unittest.TestCase):
    def test_rejected_permission_is_not_requested_again_in_same_turn(self):
        from agent_chat import AgentChat
        class Peer:
            def __init__(self):self.replies=[]
            def write(self, value):self.replies.append(value)
        with tempfile.TemporaryDirectory() as tmp:
            service=AgentChat(Path(tmp),Path(tmp),[],lambda:{})
            peer=Peer()
            service.chats['one']={'id':'one','status':'running'}
            service.active['one']={'runtime':peer,'requests':[]}
            first={'id':'a','method':'approval/request','params':{'toolName':'bash','reason':'escalate sandbox to danger-full-access: backend unavailable'}}
            service._request('one',first)
            self.assertNotIn('danger-full-access',service.get('one')['pending'].get('displayReason',''))
            self.assertIn('权限',service.get('one')['pending'].get('displayReason',''))
            service.answer({'id':'one','rpcId':'a','result':{'outcome':'rejected'}})
            service._request('one',{**first,'id':'b','params':{'toolName':'bash','reason':'another explanation'}})
            self.assertIsNone(service.get('one')['pending'])
            self.assertEqual(peer.replies[-1]['result']['outcome'],'rejected')
            service.active.clear()

class ProfileAndModelRegressions(unittest.TestCase):
    def test_manual_profile_add_requires_real_profile_path(self):
        row=server.creator_profile({'url':'https://www.instagram.com/local.food/','name':'Local Food'})
        self.assertEqual((row['platform'],row['handle']),('instagram','local.food'))
        self.assertIsNone(row.get('followers'))
        for url in ('not a url','https://instagram.com/direct/inbox/','https://youtube.com/watch?v=one'):
            with self.subTest(url=url), self.assertRaises(ValueError):server.creator_profile({'url':url})

    def test_youtube_has_research_status_even_if_inbox_was_added(self):
        from creator_actions import contact_restriction
        self.assertIn('私信', contact_restriction({'platform':'youtube'}))

    def test_model_connection_check_does_not_save_or_echo_entered_key(self):
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return b'{"data":[{"id":"model-one"}]}'
        with tempfile.TemporaryDirectory() as tmp, patch.object(server,'STATE',Path(tmp)), patch.object(server.urllib.request,'urlopen',return_value=Response()):
            result=server.test_model_connection({'key':'fixture-secret'})
            self.assertEqual(result['models'],['model-one'])
            self.assertNotIn('fixture-secret',json.dumps(result))
            self.assertFalse((Path(tmp)/'model.json').exists())

    def test_model_auth_failure_is_actionable_and_does_not_echo_upstream_body(self):
        from urllib.error import HTTPError
        import io
        error=HTTPError('https://api.deepseek.com/models',401,'Unauthorized',{},io.BytesIO(b'fixture-secret'))
        with patch.object(server.urllib.request,'urlopen',side_effect=error):
            with self.assertRaisesRegex(ValueError,'API Key') as caught:server.test_model_connection({'key':'fixture-secret'})
        self.assertNotIn('fixture-secret',str(caught.exception))

class RememberedAnswerTests(unittest.TestCase):
    def test_remembered_answer_is_written_and_recorded_without_deadlocking(self):
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            knowledge = Path(tmp) / 'knowledge'
            knowledge.mkdir()
            class Store:
                def __init__(self): self.knowledge = knowledge
                def write(self, kind, name, text): (self.knowledge / name).write_text(text)
            store, done = Store(), []
            with patch.object(server, 'CONTENT', store), patch.object(server, 'STATE', Path(tmp)):
                worker = threading.Thread(target=lambda: done.append(server.remember_answer(
                    {'question':'周末几点开门？','answer':'周末十点开门','channel':'抖音','recipient':'小王'})), daemon=True)
                worker.start(); worker.join(5)
            self.assertFalse(worker.is_alive(), '记住答复时 LOCK 不可重入，不能在自己的锁里再调 record_event')
            self.assertTrue(done)
            text = (knowledge / server.REMEMBERED_DOC).read_text()
            self.assertIn('## 周末几点开门？', text)
            self.assertIn('周末十点开门', text)
            self.assertIn('@小王', text)
            self.assertIn('knowledge_remembered', (Path(tmp) / 'events.jsonl').read_text())


class ReportHTTPRegressions(unittest.TestCase):
    def test_unknown_pages_show_recovery_link_and_unknown_api_stays_json(self):
        import threading
        from http.server import ThreadingHTTPServer
        from urllib.request import urlopen
        from urllib.error import HTTPError
        http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:
            for path,content_type in [('/nope','text/html'),('/static/nope.html','text/html'),('/api/nope','application/json')]:
                with self.subTest(path=path),self.assertRaises(HTTPError) as caught:
                    urlopen(f'http://127.0.0.1:{http.server_port}'+path)
                self.addCleanup(caught.exception.close)
                self.assertEqual(caught.exception.code,404)
                self.assertEqual(caught.exception.headers.get_content_type(),content_type)
                body=caught.exception.read().decode()
                if content_type=='text/html':self.assertIn('href="/"',body)
                else:self.assertEqual(json.loads(body)['error'],'not found')
        finally:http.shutdown();http.server_close();thread.join()


if __name__ == '__main__': unittest.main()
