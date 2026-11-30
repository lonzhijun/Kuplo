"""Public workflow routes behave the same in the live workspace."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from test_overview import server


class WorkflowHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.product=patch.object(server,'PRODUCT',self.root/'product');self.product.start();self.addCleanup(self.product.stop)
        self.state=patch.object(server,'STATE',self.root);self.state.start();self.addCleanup(self.state.stop)
        self.env=patch.dict(os.environ,{'CREATOROPS_HOME':str(self.root/'index'),'CREATOROPS_CONFIG':str(self.root/'config.json'),'CONSOLE_PASSWORD':''});self.env.start();self.addCleanup(self.env.stop)
        self.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.close_server)
        self.base=f'http://127.0.0.1:{self.http.server_port}'

    def close_server(self):
        self.http.shutdown();self.http.server_close();self.thread.join()

    def request(self,path,body=None):
        req=Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urlopen(req) as r:return json.load(r)

    def test_shared_status_preserves_views_and_isolates_partial_failures(self):
        status = self.request('/api/status')
        self.assertEqual(status['errors'], {})
        self.assertEqual(status['overview'], self.request('/api/overview'))
        self.assertEqual(status['duty'], self.request('/api/autopilot'))
        self.assertEqual(status['browser'], self.request('/api/browser'))
        self.assertEqual(status['chats'], self.request('/api/agent/chats'))
        with patch.object(server.AUTOPILOT, 'snapshot', side_effect=ValueError('duty unavailable')):
            partial = self.request('/api/status')
        self.assertEqual(partial['errors'], {'duty': 'duty unavailable'})
        self.assertNotIn('duty', partial)
        self.assertIn('browser', partial)
        self.assertIn('overview', partial)

    def test_browser_window_routes_report_and_minimize_without_page_actions(self):
        with patch.object(server.BROWSER, 'window_state', return_value={'ok': True, 'exists': True, 'minimized': False}) as state:
            self.assertFalse(self.request('/api/browser/window')['minimized'])
        state.assert_called_once_with()
        with patch.object(server.BROWSER, 'minimize_window', return_value={'ok': True, 'exists': True, 'minimized': True}) as minimize:
            self.assertTrue(self.request('/api/browser/minimize', {})['ok'])
        minimize.assert_called_once_with()
        bounds = {'left': 720, 'top': 24, 'width': 680, 'height': 860}
        with patch.object(server.BROWSER, 'open_or_present', return_value={'ok': True}) as opened:
            self.assertTrue(self.request('/api/browser/open', {'bounds': bounds})['ok'])
        opened.assert_called_once_with(bounds)

    def test_browser_present_uses_existing_browser_and_projection_routes_are_removed(self):
        bounds = {'left': 720, 'top': 24, 'width': 680, 'height': 860}
        with patch.object(server.BROWSER, 'present_beside', return_value={'ok': True}) as present:
            self.assertTrue(self.request('/api/browser/present', {'bounds': bounds})['ok'])
        present.assert_called_once_with(bounds)
        for body in (None, {'action': 'input', 'kind': 'click', 'x': 1, 'y': 1}):
            with self.assertRaises(HTTPError) as caught:
                self.request('/api/browser/mirror', body)
            self.assertEqual(caught.exception.code, 404)

    def test_live_review_roundtrip_and_edited_draft_are_durable(self):
        self.request('/api/creators/import',{'rows':[{'handle':'alex','platform':'instagram'}]})
        cid=self.request('/api/creators')['creators'][0]['id']
        queued=self.request('/api/outreach/inbox',{'drafts':[{'creator_id':cid,'text':'first draft'}]})
        rid=queued['ids'][0]
        self.request('/api/outreach/review-action',{'id':rid,'action':'save','text':'edited draft'})
        self.assertEqual(self.request('/api/outreach/reviews')['items'][0]['text'],'edited draft')
        self.assertEqual(self.request('/api/creators')['creators'][0]['stage'],'new')

    def test_reimporting_creator_keeps_existing_match_score(self):
        person = {'handle': 'ranked-alex', 'platform': 'instagram', 'url': 'https://www.instagram.com/ranked-alex/'}
        imported = self.request('/api/creators/import', {'rows': [person]})
        cid = imported['ids'][0]
        conn = server.discovery_index.connect()
        try:
            conn.execute('UPDATE creators SET score = 80 WHERE id = ?', (cid,))
            conn.commit()
        finally:
            conn.close()
        for endpoint in ('/api/creators/import', '/api/browser/creators'):
            with self.subTest(endpoint=endpoint):
                self.request(endpoint, {'rows': [person]})
                self.assertEqual(self.request('/api/creators')['creators'][0]['score'], 80)

    def test_outreach_review_opens_agent_preparation_without_marking_contacted(self):
        url = 'https://x.com/fixture-alex'
        self.request('/api/creators/import', {'rows': [{'handle': 'fixture-alex', 'platform': 'x', 'url': url}]})
        creator = self.request('/api/creators')['creators'][0]
        saved = self.request('/api/outreach/inbox', {'drafts': [{'creator_id': creator['id'], 'text': 'Initial'}]})
        review_id = saved['ids'][0]
        body = {'id': review_id, 'action': 'prepare_browser', 'text': 'Edited draft'}
        with \
             patch.object(server.AGENT_CHAT, 'get', return_value={'id': 'chat-prepare', 'status': 'running'}), \
             patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'chat-prepare'}) as send:
            first = self.request('/api/outreach/review-action', body)
            second = self.request('/api/outreach/review-action', body)
            send.assert_called_once()
        self.assertEqual(first['agent_chat'], 'chat-prepare')
        self.assertEqual(second['agent_chat'], 'chat-prepare')
        prompt = send.call_args.args[0]['text']
        for expected in (url, 'fixture-alex', 'Edited draft', '不发送', 'browser-reply'):
            self.assertIn(expected, prompt)
        self.assertEqual(self.request('/api/creators')['creators'][0]['stage'], 'new')
        self.assertEqual(self.request('/api/outreach/reviews')['items'][0]['text'], 'Edited draft')

    def test_outreach_contact_status_updates_only_after_confirmed_browser_send(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        browser.update(state='ready')
        profile = 'https://x.com/fixture-alex'
        person = {'handle': 'fixture-alex', 'platform': 'x', 'url': profile}
        data = {'url': 'https://x.com/i/chat/fixture', 'recipient': 'fixture-alex', 'messages': []}
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'send', side_effect=[{'id': 'prep-chat'}, {'id': 'send-chat'}]), \
             patch.object(server.AGENT_CHAT, 'get', return_value={'status': 'done'}):
            self.request('/api/creators/import', {'rows': [person]})
            creator = self.request('/api/creators')['creators'][0]
            review = self.request('/api/outreach/inbox', {'drafts': [{'creator_id': creator['id'], 'text': 'Initial'}]})
            self.request('/api/outreach/review-action', {'id': review['ids'][0], 'action': 'prepare_browser', 'text': 'Initial'})
            thread = self.request('/api/browser/thread', data)
            self.request('/api/browser/reply', {'id': thread['id'], 'revision': thread['revision'],
                                                'text': 'Initial', 'chat_id': 'prep-chat'})
            self.request('/api/action', {'id': thread['id'], 'revision': thread['revision'],
                                         'action': 'send', 'text': 'Final edited text'})
            self.assertEqual(self.request('/api/creators')['creators'][0]['stage'], 'new')
            self.assertEqual(self.request('/api/outreach/reviews')['items'][0]['status'], 'review')
            self.request('/api/browser/thread', {**data, 'messages': [{'from': 'studio', 'text': 'Final edited text'}]})
            self.assertEqual(self.request('/api/creators')['creators'][0]['stage'], 'contacted')
            item = self.request('/api/outreach/reviews')['items'][0]
            self.assertEqual(item['status'], 'sent_browser')
            self.assertEqual(item['text'], 'Final edited text')

    def test_local_workflow_helper_saves_brand_without_manual_form(self):
        path=Path(__file__).parents[2]/'skills/creator-outreach/workflow.py'
        spec=importlib.util.spec_from_file_location('workflow_cli',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with patch.dict(os.environ,{'CREATOROPS_CONSOLE_URL':self.base}):
            module.run('brand',{'brand':'Stationery Studio','offer':'paid review'})
            module.run('document',{'kind':'knowledge','name':'brand-notes','content':'A user supplied fact'})
        self.assertEqual(self.request('/api/config')['brand'],'Stationery Studio')
        self.assertEqual(self.request('/api/doc?kind=knowledge&name=brand-notes.md')['content'],'A user supplied fact')

    def test_cross_origin_model_write_is_rejected(self):
        req=Request(self.base+'/api/model',data=b'{"key":"must-not-save"}',headers={'Content-Type':'application/json','Origin':'https://unrelated.invalid'})
        with self.assertRaises(HTTPError) as caught:urlopen(req)
        self.assertEqual(caught.exception.code,403)
        caught.exception.close()
        self.assertFalse((self.root/'model.json').exists())

    def test_local_listener_requires_a_local_host_for_reads_and_writes(self):
        headers = {'Host': 'unrelated.invalid', 'Content-Type': 'application/json'}
        for path, data in [('/api/workspace', None), ('/api/agent/chat', b'{}')]:
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as caught:
                    urlopen(Request(self.base + path, data=data, headers=headers))
                self.assertEqual(caught.exception.code, 403)
                caught.exception.close()
        with urlopen(self.base.replace('127.0.0.1', 'localhost') + '/api/health') as response:
            self.assertEqual(response.status, 200)

    def test_workspace_patches_preserve_other_task_data(self):
        self.request('/api/workspace',{'discovery':{'resultIds':[10]},'input':'unfinished'})
        self.request('/api/workspace',{'recent_chat':'chat-a'})
        saved=self.request('/api/workspace')
        self.assertEqual(saved['discovery']['resultIds'],[10])
        self.assertEqual(saved['input'],'unfinished')
        self.assertEqual(saved['recent_chat'],'chat-a')

    def test_old_page_autosave_cannot_replace_a_new_agent_search(self):
        server.workspace_state({'discovery':{'taskId':'new-search','resultIds':[20],'drafts':{}}},replace_discovery=True)
        self.request('/api/workspace',{'discovery':{'taskId':'old-search','resultIds':[10],'drafts':{'old-task:1':'edited'}}})
        latest=self.request('/api/workspace')['discovery']
        self.assertEqual(latest['resultIds'],[20])
        self.assertEqual(latest['drafts']['old-task:1'],'edited')

    def test_empty_result_ids_never_fall_back_to_all_creators(self):
        self.request('/api/creators/import',{'rows':[{'handle':'existing_person','platform':'instagram'}]})
        self.assertEqual(self.request('/api/creators?ids=')['creators'],[])

    def test_draft_merge_keeps_the_latest_edit_across_task_recovery(self):
        server.workspace_state({'discovery':{'taskId':'task-a','drafts':{'task-a:1':'server old'},'draftUpdated':{'task-a:1':100}}},replace_discovery=True)
        self.request('/api/workspace',{'discovery':{'taskId':'task-a','drafts':{'task-a:1':'offline new'},'draftUpdated':{'task-a:1':200}}})
        self.request('/api/workspace',{'discovery':{'taskId':'task-a','drafts':{'task-a:1':'late stale save'},'draftUpdated':{'task-a:1':150}}})
        self.assertEqual(self.request('/api/workspace')['discovery']['drafts']['task-a:1'],'offline new')

    def test_live_inbox_defaults_to_browser_without_platform_tokens(self):
        from browser_workspace import BrowserWorkspace
        with patch.object(server,'BROWSER',BrowserWorkspace(self.root/'browser',cli=[])):
            result=self.request('/api/bootstrap')
            self.assertEqual(result['transport'],'browser')
            self.assertEqual(result['conversations'],[])
            self.assertNotIn('Instagram',result.get('warning') or '')

    def test_web_conversation_record_is_visible_in_the_inbox(self):
        from browser_workspace import BrowserWorkspace
        with patch.object(server,'BROWSER',BrowserWorkspace(self.root/'browser',cli=[])):
            created=self.request('/api/browser/thread',{'url':'https://x.com/messages/5','recipient':'alex','messages':[{'from':'creator','text':'Hello'}]})
            loaded=self.request('/api/thread?id='+created['id'])
            self.assertEqual(loaded['platform'],'x')
            self.assertEqual(self.request('/api/bootstrap')['conversations'][0]['id'],created['id'])

    def test_running_web_task_can_open_managed_chrome_without_a_setup_click(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        url = 'https://community.example.org/inbox'
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'get', return_value={'status': 'running'}), \
             patch.object(browser, '_open_managed') as opened, \
             patch.object(browser, 'invoke', return_value=f'- 0: (current) [Inbox]({url})'):
            ready = self.request('/api/browser/start', {'chat_id': 'agent-task', 'url': url})
            self.assertEqual(ready['state'], 'ready')
            self.assertEqual(ready['tabs'][0]['url'], url)
            self.request('/api/browser/start', {'chat_id': 'agent-task', 'url': 'https://other.example.org/'})
            opened.assert_called_once_with('chrome', url, background=True)

            for state, mode, disabled in [
                ('waiting_for_user', 'managed', False),
                ('disconnected', 'existing', False),
                ('disconnected', 'managed', True),
            ]:
                with self.subTest(state=state, mode=mode):
                    browser.update(state=state, mode=mode, disabled_by_user=disabled)
                    result = self.request('/api/browser/start', {'chat_id': 'agent-task', 'url': url})
                    self.assertEqual(result['state'], state)
                    opened.assert_called_once()

    def test_web_send_queues_the_exact_authorized_task_instead_of_claiming_sent(self):
        from browser_workspace import BrowserWorkspace
        browser=BrowserWorkspace(self.root/'browser',cli=[])
        browser.update(state='ready')
        thread=browser.record_thread({'url':'https://x.com/messages/5','recipient':'alex','messages':[{'from':'creator','text':'Hello'}]})
        with patch.object(server,'BROWSER',browser),patch.object(server.AGENT_CHAT,'send',return_value={'id':'chat-send-review'}) as agent:
            result=server.browser_reply_task({'id':thread['id'],'action':'send','revision':thread['revision'],'text':'Confirmed body'})
        self.assertEqual(result['status'],'working')
        self.assertEqual(result['agent_chat'],'chat-send-review')
        prompt=agent.call_args[0][0]['text']
        self.assertIn('alex',prompt);self.assertIn('Confirmed body',prompt)
        self.assertEqual(browser.thread(thread['id'])['status'],'draft_ready')

    def test_agent_chat_links_only_drafts_ready_for_its_review(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        browser.update(state='ready')
        data = {'url': 'https://x.com/messages/5', 'recipient': 'alex',
                'messages': [{'from': 'creator', 'text': 'Hello'}]}
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'get', side_effect=lambda sid: {'id': sid, 'status': 'done'}), \
             patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'chat-send'}):
            thread = self.request('/api/browser/thread', data)
            draft = {'id': thread['id'], 'revision': thread['revision'], 'text': 'Thanks', 'chat_id': 'chat-draft'}
            self.request('/api/browser/reply', draft)
            review_items = [{'id': thread['id'], 'recipient': 'alex'}]
            self.assertEqual(self.request('/api/agent/chat?id=chat-draft')['review_drafts'], review_items)
            self.assertEqual(self.request('/api/agent/chat?id=chat-other')['review_drafts'], [])
            self.request('/api/action', {**draft, 'action': 'send'})
            self.assertEqual(self.request('/api/agent/chat?id=chat-draft')['review_drafts'], [])
            self.assertEqual(self.request('/api/agent/chat?id=chat-send')['review_drafts'], [])

            latest = self.request('/api/browser/thread', {
                **data, 'messages': [*data['messages'], {'from': 'creator', 'text': 'New question'}],
            })
            self.assertEqual(self.request('/api/agent/chat?id=chat-send')['review_drafts'], review_items)
            self.request('/api/action', {**draft, 'action': 'resolve', 'revision': latest['revision']})
            self.assertEqual(self.request('/api/agent/chat?id=chat-send')['review_drafts'], [])

    def test_agent_history_and_snapshot_identify_pending_browser_verification(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        states = [{'id': sid, 'status': 'done'} for sid in ('chat-x', 'chat-instagram', 'other')]
        x = {'chat_id': 'chat-x', 'task_id': 'verify-x'}
        browser.handoff(x)
        browser.park_handoff(x)
        browser.handoff({'chat_id': 'chat-instagram', 'task_id': 'verify-instagram'})
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'list', return_value=states), \
             patch.object(server.AGENT_CHAT, 'get', side_effect=lambda sid: next(c for c in states if c['id'] == sid)):
            history = self.request('/api/agent/chats')['items']
            self.assertEqual([item['browser_handoff'] for item in history], [True, True, False])
            for item in history:
                current = self.request('/api/agent/chat?id=' + item['id'])
                self.assertEqual(current['browser_handoff'], item['browser_handoff'])
                self.assertEqual(current['status'], 'done')

    def test_browser_overview_lists_active_and_parked_verification_tasks(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        x = {'chat_id': 'chat-x', 'task_id': 'verify-x'}
        browser.handoff({**x, 'url': 'https://x.com/i/chat', 'reason': 'Verify X'})
        browser.park_handoff(x)
        browser.handoff({'chat_id': 'chat-ig', 'task_id': 'verify-ig',
                         'url': 'https://www.instagram.com/accounts/login/', 'reason': 'Sign in'})
        with patch.object(server, 'BROWSER', browser):
            payload = self.request('/api/overview')
        self.assertEqual(payload['metrics']['needsHuman'], 2)
        self.assertEqual([(item['chat_id'], item['site'], item['parked']) for item in payload['handoffs']],
                         [('chat-ig', 'www.instagram.com', False), ('chat-x', 'x.com', True)])

    def test_duplicate_web_send_reuses_the_same_authorized_task(self):
        from browser_workspace import BrowserWorkspace
        browser=BrowserWorkspace(self.root/'browser',cli=[])
        browser.update(state='ready')
        thread=browser.record_thread({'url':'https://x.com/messages/5','recipient':'alex','messages':[{'from':'creator','text':'Hello'}]})
        body={'id':thread['id'],'action':'send','revision':thread['revision'],'text':'Exact body'}
        with patch.object(server,'BROWSER',browser),patch.object(server.AGENT_CHAT,'send',side_effect=[{'id':'chat-one'},{'id':'chat-two'}]) as agent:
            first=server.browser_reply_task(body);second=server.browser_reply_task(body)
        self.assertEqual(first['agent_chat'],second['agent_chat'])
        self.assertEqual(agent.call_count,1)

    def test_can_confirm_again_only_if_original_send_never_reached_the_model(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        browser.update(state='ready')
        thread = browser.record_thread({'url': 'https://x.com/messages/5', 'recipient': 'alex', 'messages': []})
        approved = {'id': thread['id'], 'revision': thread['revision'], 'text': 'Thanks', 'action': 'send'}
        first = {'id': 'chat-one', 'turn_id': 'send-turn-one'}
        snapshot = {**first, 'status': 'error', 'prompt_dispatched': True}
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'send', side_effect=[first, {'id': 'chat-two'}]) as send, \
             patch.object(server.AGENT_CHAT, 'get', return_value=snapshot):
            self.assertEqual(self.request('/api/action', approved)['agent_chat'], 'chat-one')
            self.assertFalse(self.request('/api/thread?id=' + thread['id'])['send_retryable'])
            self.assertEqual(self.request('/api/action', approved)['agent_chat'], 'chat-one')
            snapshot.update(turn_id='later-turn', prompt_dispatched=False)
            self.assertFalse(self.request('/api/thread?id=' + thread['id'])['send_retryable'])
            snapshot['turn_id'] = first['turn_id']
            snapshot.update(prompt_dispatched=False)
            self.assertTrue(self.request('/api/thread?id=' + thread['id'])['send_retryable'])
            self.assertEqual(self.request('/api/action', approved)['agent_chat'], 'chat-two')
            self.assertEqual(send.call_count, 2)

    def test_unknown_send_result_starts_read_only_verification(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        browser.update(state='ready')
        data = {'url': 'https://x.com/messages/5', 'recipient': 'alex',
                'messages': [{'from': 'creator', 'text': 'Hello'}]}
        thread = browser.record_thread(data)
        approved = {'id': thread['id'], 'revision': thread['revision'], 'text': 'Thanks', 'action': 'send'}
        browser.queue_send(approved, lambda *_: {'id': 'chat-send'}, preflight=lambda: None)
        def get_chat(sid):
            return {'status': 'error'} if sid == 'chat-send' else {'status': 'running', 'browser_read_only': True}
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'get', side_effect=get_chat), \
             patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'chat-check'}) as start, \
             patch.object(browser, 'command', return_value={'ok': True}) as driver:
            checked = self.request('/api/action', {**approved, 'action': 'verify'})
            self.assertEqual(checked['agent_chat'], 'chat-check')
            self.assertTrue(start.call_args.kwargs['browser_read_only'])
            for action in ['click', 'fill', 'press', 'eval']:
                with self.subTest(action=action), self.assertRaises(HTTPError) as error:
                    self.request('/api/browser/command', {'action': action, 'chat_id': 'chat-check'})
                self.assertEqual(error.exception.code, 422)
                error.exception.close()
            self.assertEqual(self.request('/api/browser/command', {'action': 'snapshot', 'chat_id': 'chat-check'}), {'ok': True})
            driver.assert_called_once()
            self.assertEqual(browser.thread(thread['id'])['sendTask']['id'], 'chat-send')
            reread = self.request('/api/browser/thread', {
                **data, 'messages': [*data['messages'], {'from': 'studio', 'text': 'Thanks'}],
            })
            self.assertEqual(reread['sendTask']['state'], 'confirmed')

    def test_browser_send_activity_requires_confirmed_readback_and_is_recorded_once(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        url = 'https://x.com/messages/5'
        data = {'url': url, 'recipient': 'alex', 'messages': [{'from': 'creator', 'text': 'Hello'}]}
        with patch.object(server, 'BROWSER', browser):
            thread = self.request('/api/browser/thread', data)
            draft = {'id': thread['id'], 'revision': thread['revision'], 'text': 'Thanks'}
            browser.queue_send(draft, lambda *_: {'id': 'chat-send'}, preflight=lambda: None)
            self.assertEqual(self.request('/api/events')['items'], [])
            readback = {**data, 'messages': [*data['messages'], {'from': 'studio', 'text': 'Thanks'}]}
            self.request('/api/browser/thread', readback)
            latest = self.request('/api/browser/thread', readback)
            browser.queue_send({'id': thread['id'], 'revision': latest['revision'], 'text': 'Following up'},
                               lambda *_: {'id': 'chat-followup'}, preflight=lambda: None)
            items = self.request('/api/events')['items']
            self.assertEqual(len(items), 1)
            event = items[0]
            self.assertEqual(event['event'], 'message_sent')
            self.assertEqual(event['conversation_id'], thread['id'])
            self.assertEqual(event['recipient'], 'alex')
            self.assertEqual(event['platform'], 'x')
            self.assertNotIn('text', event)

    def test_can_reopen_parked_verification_without_resuming_agent(self):
        from browser_workspace import BrowserClosed, BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        ids = {'chat_id': 'chat-x', 'task_id': 'pin-x'}
        url = 'https://x.com/i/chat/pin/recovery'
        browser.update(state='ready', mode='managed', browser='chrome')
        browser.handoff({**ids, 'url': url})
        browser.park_handoff(ids)
        with patch.object(server, 'BROWSER', browser), \
             patch.object(browser, 'invoke', side_effect=[
                 BrowserClosed('Browser is not open'), f'- 0: (current) [Verify]({url})', '',
             ]), patch.object(browser, '_open_managed') as opened, \
             patch.object(server.AGENT_CHAT, 'send') as send:
            result = self.request('/api/browser/reopen-handoff', ids)
        opened.assert_called_once_with('chrome', url)
        send.assert_not_called()
        self.assertEqual(result['state'], 'waiting_for_user')
        self.assertEqual(result['handoff_task'], 'pin-x')
        self.assertEqual(result['owner'], 'chat-x')
        self.assertEqual(result['parked_handoffs'], [])

    def test_browser_candidate_results_replace_old_task_and_support_zero_results(self):
        self.request('/api/browser/creators',{'task_id':'web-search-a','brief':'first task','rows':[{'url':'https://x.com/alex','handle':'alex','followers':10000}]})
        first=self.request('/api/workspace')['discovery']
        self.assertEqual(first['taskId'],'web-search-a');self.assertEqual(len(first['resultIds']),1)
        self.request('/api/browser/creators',{'task_id':'web-search-b','brief':'nothing qualified','rows':[]})
        self.assertEqual(self.request('/api/workspace')['discovery']['resultIds'],[])

    def test_resume_retries_failed_dispatch_and_preserves_original_task(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        browser.handoff({'chat_id': 'chat-original', 'task_id': 'operation-original'})
        with patch.object(server, 'BROWSER', browser), \
             patch.object(browser, 'invoke', return_value='- 0: [X](https://x.com/)'), \
             patch.object(server.AGENT_CHAT, 'send', side_effect=[
                 ValueError('暂时无法启动原任务'), {'id': 'chat-original'},
             ]) as dispatch:
            request = {'chat_id': 'chat-original', 'task_id': 'operation-original'}
            with self.assertRaises(HTTPError) as failure:
                self.request('/api/browser/resume', request)
            self.assertEqual(failure.exception.code, 422)
            failure.exception.close()
            self.assertEqual(browser.status()['state'], 'waiting_for_user')
            self.assertEqual(browser.status()['handoff_task'], 'operation-original')

            result = self.request('/api/browser/resume', request)
            self.assertEqual(result['state'], 'ready')
            self.assertEqual(result['agent_chat'], 'chat-original')
            self.assertEqual(dispatch.call_args.args[0]['id'], 'chat-original')
            self.assertEqual(dispatch.call_args.args[0]['operation_id'], 'operation-original')
            with self.assertRaises(HTTPError) as duplicate:
                self.request('/api/browser/resume', request)
            duplicate.exception.close()
            self.assertEqual(dispatch.call_count, 2)

    def test_reply_waits_for_browser_without_consuming_approval(self):
        from browser_workspace import BrowserWorkspace
        browser = BrowserWorkspace(self.root / 'browser', cli=[])
        thread = browser.record_thread({
            'url': 'https://www.instagram.com/direct/t/example/',
            'recipient': 'alex', 'messages': [{'from': 'creator', 'text': 'Hello'}],
        })
        browser.handoff({'chat_id': 'chat-x', 'task_id': 'unlock-x'})
        reply = {'id': thread['id'], 'action': 'send', 'revision': thread['revision'], 'text': 'Reviewed reply'}
        with patch.object(server, 'BROWSER', browser), \
             patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'chat-send'}) as dispatch:
            with self.assertRaises(HTTPError) as failure:
                self.request('/api/action', reply)
            self.assertEqual(failure.exception.code, 422)
            failure.exception.close()
            dispatch.assert_not_called()
            self.assertNotIn('sendTask', browser.thread(thread['id']))
            self.assertEqual(browser.status()['handoff_task'], 'unlock-x')

            browser.update(state='ready', owner=None)
            result = self.request('/api/action', reply)
            self.assertEqual(result['agent_chat'], 'chat-send')
            self.assertEqual(browser.status()['owner'], 'chat-send')
            dispatch.assert_called_once()

    def test_parked_handoff_survives_other_work_and_resumes_original_task(self):
        from browser_workspace import BrowserWorkspace
        state = self.root / 'browser'
        browser = BrowserWorkspace(state, cli=[])
        ids = {'chat_id': 'chat-x', 'task_id': 'x-check'}
        browser.handoff({**ids, 'url': 'https://x.com/i/chat', 'reason': 'X 要求验证'})
        with patch.object(server, 'BROWSER', browser):
            parked = self.request('/api/browser/park-handoff', ids)
        self.assertEqual(parked['state'], 'ready')
        self.assertIsNone(parked['owner'])
        self.assertEqual(parked['parked_handoffs'][0]['handoff_task'], 'x-check')

        restored = BrowserWorkspace(state, cli=[])
        restored.update(owner='chat-instagram')
        with patch.object(server, 'BROWSER', restored), \
             patch.object(restored, 'invoke', return_value='- 0: [X](https://x.com/i/chat)'), \
             patch.object(server.AGENT_CHAT, 'get', return_value={'status': 'running'}), \
             patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'chat-x'}) as dispatch:
            with self.assertRaises(HTTPError) as busy:
                self.request('/api/browser/resume', ids)
            self.assertEqual(busy.exception.code, 422)
            busy.exception.close()
            dispatch.assert_not_called()
            restored.release_owner('chat-instagram')
            resumed = self.request('/api/browser/resume', ids)
            self.assertEqual(resumed['agent_chat'], 'chat-x')
            self.assertEqual(resumed['owner'], 'chat-x')
            self.assertEqual(resumed['parked_handoffs'], [])
            self.assertEqual(dispatch.call_args.args[0]['operation_id'], 'x-check')
