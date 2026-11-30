"""First-run setup performs bounded reads, persists progress, and never enables sending."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
from autopilot import Autopilot
try:
    from onboarding import Onboarding
except ImportError:
    Onboarding = None


class Browser:
    def __init__(self):
        self.commands=threading.RLock();self.calls=[];self.s={'state':'ready','installed':True,'mode':'managed'}
        self.page={'url':'https://example.com/messages/inbox','title':'Inbox','kind':'inbox','items':[
            {'recipient':'Alice','url':'https://example.com/messages/room-1','preview':'Hello'},
            {'recipient':'Alicia','url':'https://example.com/messages/room-1','preview':'Hello'}]}
    def status(self,refresh=False):return dict(self.s)
    def threads(self):return []
    def handoff(self,body):self.s.update(state="waiting_for_user",handoff_task=body["task_id"],handoff_chat=body.get("chat_id"))
    def reopen_handoff(self,body):self.s["background"]=False
    def resume(self,expected=None):self.s.update(state="ready",handoff_task=None,handoff_chat=None)
    def connect(self,body):self.calls.append(('connect',body));self.s['state']='ready';return self.status()
    def command(self,body):
        self.calls.append((body['action'],body['args']))
        if body['action']=='eval':return {'output':json.dumps(self.page)}
        return {'output':''}
    def update(self,**kw):self.s.update(kw);return self.status()
    def release_owner(self,owner):
        if self.s.get('owner')==owner:self.s.pop('owner',None)


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.browser=Browser()
        self.ap=Autopilot(self.root/'ap',start_chat=lambda *a,**k:None,chat_status=lambda _: 'done',browser=self.browser)
        self.assertIsNotNone(Onboarding,'First-run setup service must exist')
        self.setup=Onboarding(self.root/'setup',browser=self.browser,autopilot=self.ap)

    def scan(self,**body):
        self.setup.start_inboxes(body or {'url':'https://example.com/messages/inbox','name':'Example'})
        self.setup.worker.join(4)
        self.assertFalse(self.setup.worker.is_alive())
        return self.setup.snapshot()

    def test_first_run_and_skip_are_persistent_without_reopening_for_existing_users(self):
        self.assertTrue(self.setup.snapshot()['should_open'])
        self.setup.update({'action':'dismiss'})
        reloaded=Onboarding(self.root/'setup',browser=self.browser,autopilot=self.ap)
        self.assertFalse(reloaded.snapshot()['should_open'])
        self.assertFalse(reloaded.snapshot()['completed'])
        other=Onboarding(self.root/'legacy',browser=self.browser,autopilot=self.ap)
        self.ap.configure({'channels':[{'url':'https://example.com/messages/inbox'}]})
        snap=other.snapshot()
        self.assertTrue(snap['should_open'])
        self.assertIn('inbox', snap['missing'])
        self.assertIn('model', snap['missing'])

    def test_scan_saves_channel_and_one_canonical_archive_without_dispatch_or_send(self):
        s=self.scan()
        self.assertEqual(s['scan']['state'],'ready')
        self.assertEqual(s['scan']['count'],1)
        self.assertEqual(len(self.ap.conversations),1)
        self.assertIn('Alicia',next(iter(self.ap.conversations.values()))['aliases'])
        self.assertEqual(self.ap.jobs,{})
        self.assertFalse(self.ap.config['on'])
        self.assertEqual([a for a,_ in self.browser.calls],['tab-new','eval'])
        self.assertFalse(self.browser.s.get('owner'))
        self.assertTrue(Onboarding(self.root/'setup',browser=self.browser,autopilot=self.ap).snapshot()['scan']['count'])

    def test_login_and_unknown_pages_do_not_claim_inbox_is_ready(self):
        self.browser.page.update(kind='login',items=[])
        self.assertEqual(self.scan()['scan']['state'],'needs_login')
        self.assertEqual(self.ap.conversations,{})
        self.browser.page.update(kind='unknown')
        self.assertEqual(self.scan()['scan']['state'],'needs_url')
        self.assertEqual(self.ap.jobs,{})

    def test_explicit_empty_inbox_is_a_success(self):
        self.browser.page.update(items=[],kind='empty')
        s=self.scan();self.assertEqual(s['scan']['state'],'ready');self.assertEqual(s['scan']['count'],0)

    def test_busy_browser_does_not_get_stolen_or_block_http(self):
        self.browser.s.update(owner='other',state='working')
        self.setup.start_inboxes({'url':'https://example.com/messages/inbox'})
        self.setup.worker.join(4)
        self.assertEqual(self.setup.snapshot()['scan']['state'],'busy')
        self.assertEqual(self.browser.calls,[])
        self.assertEqual(self.browser.s['owner'],'other')

    def test_stopped_owner_is_released_and_inbox_can_scan(self):
        self.setup.chat_lookup=lambda _: {'status':'stopped','title':'旧搜索任务'}
        self.browser.s.update(owner='old-chat')
        self.assertEqual(self.scan()['scan']['state'],'ready')
        self.assertFalse(self.browser.s.get('owner'))

    def test_live_owner_is_named_and_preserved(self):
        self.setup.chat_lookup=lambda _: {'status':'running','title':'搜索音乐博主'}
        self.browser.s.update(owner='live-chat')
        scan=self.scan()['scan']
        self.assertEqual(scan['state'],'busy')
        self.assertIn('搜索音乐博主',scan['message'])
        self.assertEqual(self.browser.s['owner'],'live-chat')
        self.assertEqual(self.browser.calls,[])

    def test_busy_notice_clears_after_owner_finishes_without_starting_scan(self):
        chat={'status':'running','title':'搜索音乐博主'}
        self.setup.chat_lookup=lambda _: chat
        self.browser.s.update(owner='live-chat')
        self.assertEqual(self.scan()['scan']['state'],'busy')
        chat['status']='done'
        self.assertEqual(self.setup.snapshot()['scan']['state'],'idle')
        self.assertFalse(self.browser.s.get('owner'))
        self.assertEqual(self.browser.calls,[])

    def test_unknown_owner_without_lookup_and_handoff_are_not_reclaimed(self):
        self.browser.s.update(owner='unrecognized')
        self.assertEqual(self.scan()['scan']['state'],'busy')
        self.assertEqual(self.browser.s['owner'],'unrecognized')
        self.setup.chat_lookup=lambda _: {'status':'done'}
        self.browser.s.update(state='waiting_for_user',handoff_chat='unrecognized')
        self.assertEqual(self.scan()['scan']['state'],'busy')
        self.assertEqual(self.browser.s['owner'],'unrecognized')
        self.assertEqual(self.browser.calls,[])

    def test_closed_login_page_restores_setup_without_navigation_or_dispatch(self):
        self.browser.page.update(kind='login',items=[])
        self.assertEqual(self.scan()['scan']['state'],'needs_login')
        self.browser.observe_setup_page=lambda expected,script: {'closed':True}
        self.browser.clear_setup_handoff=lambda expected:self.browser.s.update(state='ready',handoff_task=None,handoff_chat=None)
        self.assertEqual(self.setup.snapshot()['scan']['state'],'needs_login')
        self.assertEqual(self.setup.snapshot(check_login=True)['scan']['state'],'idle')
        self.assertEqual(self.browser.s['state'],'ready')
        self.assertEqual([a for a,_ in self.browser.calls],['tab-new','eval'])
        self.assertEqual(self.ap.jobs,{})

    def test_login_modal_disappearing_clears_prompt_but_visible_login_keeps_it(self):
        self.browser.page.update(kind='login',items=[])
        self.assertEqual(self.scan()['scan']['state'],'needs_login')
        self.browser.observe_setup_page=lambda expected,script: {'output':json.dumps(self.browser.page)}
        self.browser.clear_setup_handoff=lambda expected:self.browser.s.update(state='ready',handoff_task=None,handoff_chat=None)
        self.assertEqual(self.setup.snapshot(check_login=True)['scan']['state'],'needs_login')
        self.browser.page['kind']='loading'
        self.assertEqual(self.setup.snapshot(check_login=True)['scan']['state'],'idle')

    def test_unavailable_login_probe_is_not_a_fresh_login_confirmation(self):
        self.browser.page.update(kind='login',items=[])
        self.assertEqual(self.scan()['scan']['state'],'needs_login')
        self.browser.observe_setup_page=lambda expected,script:None
        self.assertTrue(self.setup.snapshot(check_login=True)['scan']['login_check_pending'])
        self.assertNotIn('login_check_pending',self.setup.snapshot()['scan'])

    def test_initial_scan_waits_for_login_dialog_after_unknown_loading_page(self):
        from unittest.mock import patch
        original=self.browser.command
        kinds=iter(['unknown','loading','login'])
        def delayed(body):
            if body['action']=='eval':self.browser.page['kind']=next(kinds)
            return original(body)
        with patch.object(self.browser,'command',side_effect=delayed),patch('onboarding.time.sleep'):
            self.assertEqual(self.scan()['scan']['state'],'needs_login')

    def test_entering_failed_inbox_step_rechecks_newly_visible_login(self):
        self.setup.state['scan']={'state':'needs_url','channels':[{'id':'one','name':'Example','url':'https://example.com/messages/inbox'}]}
        self.browser.observe_setup_page=lambda expected,script,**kwargs:{'output':json.dumps({'kind':'login','url':'https://example.com/messages/inbox'})}
        self.assertEqual(self.setup.snapshot(check_login=True)['scan']['state'],'needs_login')
        self.assertEqual(self.browser.s['state'],'waiting_for_user')
        self.assertEqual(self.browser.calls,[])

    def test_new_inbox_preserves_existing_channels_and_rejects_duplicate_start(self):
        self.ap.configure({'channels':[{'name':'Old','url':'https://old.example/messages/inbox'}]})
        self.scan();self.assertEqual(len(self.ap.config['channels']),2)
        self.scan();self.assertEqual(len(self.ap.config['channels']),2)
        with self.assertRaises(ValueError):self.setup.start_inboxes({'url':'file:///etc/passwd'})

    def test_completion_and_brand_chat_are_persisted(self):
        self.setup.update({'action':'brand','messages':[{'role':'user','content':'我们是护理品牌'}],
                           'draft':{'message':'整理好了','document':{'name':'品牌资料.md','content':'用户确认的资料'}}})
        with self.assertRaisesRegex(ValueError, '还不能完成引导'):
            self.setup.update({'action':'complete','brand':'later'})
        self.assertFalse(self.setup.snapshot()['completed'])
        self.scan()
        self.setup.model_ready=lambda: True
        self.setup.update({'action':'complete','brand':'later'})
        s=Onboarding(self.root/'setup',browser=self.browser,autopilot=self.ap,model_ready=lambda: True).snapshot()
        self.assertTrue(s['completed']);self.assertTrue(s['established']);self.assertEqual(s['brand']['status'],'later')
        self.assertEqual(s['missing'],[])
        self.assertFalse(s['should_open'])
        self.assertEqual(s['brand']['messages'][0]['content'],'我们是护理品牌')

    def test_existing_workspace_does_not_hide_missing_inbox_and_model(self):
        setup=Onboarding(self.root/'established',browser=self.browser,autopilot=self.ap,established=lambda:True)
        self.assertTrue(setup.snapshot()['should_open'])
        self.assertIn('inbox', setup.snapshot()['missing'])
        self.assertIn('model', setup.snapshot()['missing'])

    def test_edited_draft_and_unsent_message_survive_reload(self):
        self.setup.update({'action':'brand','messages':[],'input':'尚未发出的品牌介绍',
                           'draft':{'config':{'offer':''},'playbook':{'handoff':[]},'document':{'content':'手动编辑'}}})
        brand=Onboarding(self.root/'setup',browser=self.browser,autopilot=self.ap).snapshot()['brand']
        self.assertEqual(brand['input'],'尚未发出的品牌介绍')
        self.assertEqual(brand['draft']['config']['offer'],'')
        self.assertEqual(brand['draft']['playbook']['handoff'],[])
        self.assertEqual(brand['draft']['document']['content'],'手动编辑')

    def test_cli_result_wrapper_is_decoded_and_unrecognized_rows_are_not_success(self):
        from onboarding import scan_result
        self.assertEqual(scan_result('### Result\n{"kind":"empty","items":[]}\n### Ran Playwright code')['kind'],'empty')
        self.browser.page['items']=[{'recipient':'Unknown','url':'https://other.example/chat/one'}]
        self.assertEqual(self.scan()['scan']['state'],'needs_url')

    def test_login_in_background_browser_requests_visible_handoff_and_retry_resumes(self):
        self.browser.s.update(background=True,background_preference=True)
        self.browser.page.update(kind='login',items=[])
        self.assertEqual(self.scan()['scan']['state'],'needs_login')
        self.assertEqual(self.browser.s['state'],'waiting_for_user')
        self.assertFalse(self.browser.s['background'])
        self.assertTrue(self.browser.s['background_preference'])
        self.browser.page.update(kind='empty')
        self.assertEqual(self.scan()['scan']['state'],'ready')
