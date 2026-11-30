"""A browser session is the integration boundary, not social API credentials."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
sys.path.insert(0,str(Path(__file__).parents[1]))


class BrowserWorkspaceTests(unittest.TestCase):
    def setUp(self):
        from browser_workspace import BrowserWorkspace
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        peer=self.root/'peer.py'
        peer.write_text('''import json,sys
from pathlib import Path
state=Path(sys.argv[1]);args=sys.argv[2:]
if 'attach' in args:
 assert '--extension=chrome' in args or any(a.startswith('--cdp=') for a in args)
 state.write_text('ready');print('### Browser connected')
elif 'open' in args:
 state.write_text('ready');print('Browser opened')
elif 'detach' in args or 'close' in args:
 state.unlink(missing_ok=True);print('Detached')
elif not state.exists():
 print('Browser is not open');sys.exit(1)
elif 'tab-list' in args:
 print('### Open tabs\\n- 0: (current) [X inbox](https://x.com/messages)\\n- 1: [Other site](https://example.org/inbox)')
elif 'snapshot' in args:
 print('### Page\\n- Page URL: https://x.com/messages\\n- Page Title: X inbox\\n### Snapshot\\n- button "Send" [ref=e1]')
else:
 print('### Ran Playwright code\\nOperation complete')
''')
        self.browser=BrowserWorkspace(self.root/'state',[sys.executable,str(peer),str(self.root/'connected')])

    def connect(self):
        self.browser.connect({'browser':'chrome'})
        deadline=time.time()+3
        while time.time()<deadline:
            state=self.browser.status()
            if state['state']!='connecting':return state
            time.sleep(.02)
        self.fail('Browser connection did not finish')

    def test_existing_browser_can_connect_without_social_credentials(self):
        self.assertEqual(self.connect()['state'],'ready')
        tabs=self.browser.status(refresh=True)['tabs']
        self.assertEqual([t['url'] for t in tabs],['https://x.com/messages','https://example.org/inbox'])

    def test_installed_driver_is_not_reported_as_an_attached_browser(self):
        self.assertEqual(self.browser.status(refresh=True)['state'],'disconnected')

    def test_handoff_blocks_automation_until_user_returns(self):
        self.connect();self.browser.handoff({'reason':'请在网页完成登录'})
        with self.assertRaises(ValueError):self.browser.command({'action':'click','args':['e1']})
        self.assertEqual(self.browser.resume()['state'],'ready')
        self.assertIn('Snapshot',self.browser.command({'action':'snapshot'})['output'])

    def test_disconnect_detaches_without_closing_the_users_browser(self):
        self.connect();result=self.browser.disconnect()
        self.assertEqual(result['state'],'disconnected')
        self.assertFalse((self.root/'connected').exists())

    def test_unsafe_navigation_and_arbitrary_shell_commands_are_rejected(self):
        self.connect()
        for body in [{'action':'goto','args':['file:///etc/passwd']},{'action':'sh','args':['anything']},{'action':'goto','args':['javascript:alert(1)']}]:
            with self.subTest(body=body),self.assertRaises(ValueError):self.browser.command(body)

    def test_observed_threads_support_any_web_platform_and_persist(self):
        from browser_workspace import BrowserWorkspace
        data={'url':'https://x.com/messages/123','recipient':'alex','messages':[{'from':'creator','text':'hello','at':'2026-11-27T01:00:00Z'}]}
        thread=self.browser.record_thread(data)
        self.assertEqual(thread['platform'],'x')
        other=BrowserWorkspace(self.root/'state',self.browser.cli)
        self.assertEqual(other.thread(thread['id'])['messages'][0]['text'],'hello')
        generic=self.browser.record_thread({**data,'url':'https://community.example.org/thread/2'})
        self.assertEqual(generic['platform'],'community.example.org')

    def test_recording_a_draft_does_not_mark_a_web_thread_sent(self):
        t=self.browser.record_thread({'url':'https://x.com/messages/123','recipient':'alex','messages':[]})
        self.browser.save_reply({'id':t['id'],'text':'draft'})
        self.assertEqual(self.browser.thread(t['id'])['status'],'draft_ready')
        self.assertNotIn('sentAt',self.browser.thread(t['id']))

    def test_rereading_unchanged_messages_keeps_an_unsent_followup(self):
        data = {'url': 'https://x.com/messages/123', 'recipient': 'alex',
                'messages': [{'from': 'studio', 'text': 'Are you available?'}]}
        thread = self.browser.record_thread(data)
        draft = self.browser.save_reply({'id': thread['id'], 'revision': thread['revision'],
                                         'text': 'Checking in about availability'})['draft']
        reread = self.browser.record_thread(data)
        self.assertEqual(reread['status'], 'draft_ready')
        self.assertEqual(reread['draft'], draft)

    def test_new_incoming_message_keeps_the_draft_but_rejects_old_approval(self):
        incoming = {'from': 'creator', 'text': 'I can do Tuesday'}
        data = {'url': 'https://x.com/messages/123', 'recipient': 'alex', 'messages': [incoming]}
        thread = self.browser.record_thread(data)
        text = 'Tuesday afternoon works for me'
        draft = self.browser.save_reply({'id': thread['id'], 'revision': thread['revision'], 'text': text})['draft']
        latest = self.browser.record_thread({**data, 'messages': [incoming, {'from': 'creator', 'text': 'I meant Thursday'}]})
        self.assertEqual(latest['status'], 'draft_ready')
        self.assertEqual(latest['draft'], draft)
        self.assertNotEqual(latest['revision'], draft['revision'])
        with self.assertRaisesRegex(ValueError, '会话已更新'):
            self.browser.queue_send({'id': thread['id'], **draft},
                                    lambda *_: self.fail('Stale draft must stop before dispatch'), preflight=lambda: None)

    def test_send_task_completes_when_the_authorized_reply_is_observed(self):
        incoming = {'from': 'creator', 'text': 'Hello'}
        outgoing = {'from': 'studio', 'text': 'Thanks'}
        data = {'url': 'https://x.com/messages/123', 'recipient': 'alex', 'messages': [outgoing, incoming]}
        thread = self.browser.record_thread(data)
        action = {'id': thread['id'], 'revision': thread['revision'], 'text': outgoing['text']}
        dispatch = lambda thread, text: {'id': 'send-chat'}
        self.browser.queue_send(action, dispatch, preflight=lambda: None)
        self.assertEqual(self.browser.record_thread(data)['sendTask']['state'], 'working')

        readback = self.browser.record_thread({**data, 'messages': [outgoing, incoming, outgoing]})
        self.assertEqual(readback['sendTask']['state'], 'confirmed')
        self.assertIsNone(readback['draft'])
        with self.assertRaisesRegex(ValueError, '会话已更新'):
            self.browser.queue_send(action, dispatch, preflight=lambda: None)

    def test_same_url_can_hold_separate_recipient_conversations(self):
        a=self.browser.record_thread({'url':'https://community.example.org/inbox','recipient':'alex','messages':[]})
        b=self.browser.record_thread({'url':'https://community.example.org/inbox','recipient':'sam','messages':[]})
        self.assertNotEqual(a['id'],b['id'])
        self.assertEqual(len(self.browser.threads()),2)

    def test_another_task_cannot_switch_tabs_between_a_snapshot_and_click(self):
        self.connect()
        self.browser.command({'action':'snapshot','chat_id':'task-a'})
        with self.assertRaises(ValueError):self.browser.command({'action':'tab-select','args':['1'],'chat_id':'task-b'})

    def test_handoff_waits_for_an_inflight_command_to_finish(self):
        import threading
        self.connect();started=threading.Event();release=threading.Event();handed=threading.Event();events=[]
        original=self.browser.invoke
        def invoke(action,args=(),timeout=35):
            if action=='click':started.set();release.wait(2);events.append('click_finished');return 'done'
            return original(action,args,timeout)
        self.browser.invoke=invoke
        command=threading.Thread(target=lambda:self.browser.command({'action':'click','args':['e1']}))
        def handoff():self.browser.handoff({'reason':'take over'});events.append('handoff_returned');handed.set()
        command.start();self.assertTrue(started.wait(1));transfer=threading.Thread(target=handoff);transfer.start()
        try:self.assertFalse(handed.wait(.05),'handoff was published before the click finished')
        finally:release.set();command.join();transfer.join()
        self.assertEqual(events,['click_finished','handoff_returned'])

    def test_other_task_cannot_steal_owner_while_waiting_for_user(self):
        self.connect();self.browser.command({'action':'snapshot','chat_id':'task-a'})
        self.browser.handoff({'chat_id':'task-a','reason':'login'})
        self.browser.release_owner('task-a')
        with self.assertRaises(ValueError):self.browser.command({'action':'snapshot','chat_id':'task-b'})
        self.assertEqual(self.browser.status()['owner'],'task-a')

    def test_managed_browser_opens_a_persistent_profile_and_closes_cleanly(self):
        from unittest.mock import patch
        with patch.object(self.browser, 'invoke', wraps=self.browser.invoke) as invoke:
            self.browser.connect({'mode': 'managed', 'url': 'https://x.com/login'})
            deadline = time.time() + 3
            while self.browser.status()['state'] == 'connecting' and time.time() < deadline:
                time.sleep(.02)
            self.assertEqual(self.browser.status()['state'], 'ready')
            action, args = invoke.call_args_list[0].args
            self.assertEqual(action, 'open')
            self.assertIn('--profile=' + str(self.root/'state'/'profile-chrome'), args)
            self.assertIn('https://x.com/login', args)
            self.assertIn('--headed', args)
            self.browser.disconnect()
            self.assertEqual(invoke.call_args.args[0], 'close')

    def test_managed_connect_without_inbox_url_does_not_open_a_blank_window(self):
        from unittest.mock import patch
        with patch.object(self.browser, 'invoke', wraps=self.browser.invoke) as invoke:
            status = self.browser.connect({'mode': 'managed'}, wait=True)
        invoke.assert_not_called()
        self.assertEqual(status['state'], 'disconnected')
        self.assertIn('收件箱网址', status['message'])
        self.assertNotIn('about:blank', status['message'])

    def test_user_open_conversation_selects_exact_page_without_sending(self):
        from unittest.mock import patch
        self.browser.update(state='ready',mode='managed',browser='chrome')
        tabs='- 0: (current) [Inbox](https://example.com/messages)\n- 1: [Alice](https://example.com/messages/alice)'
        with patch.object(self.browser,'invoke',return_value=tabs) as driver:
            self.browser.open_page_for_user('https://example.com/messages/alice',task_id='conversation-review:one',reason='manual review')
        self.assertEqual([c.args[0] for c in driver.call_args_list],['tab-list','tab-select','run-code','tab-list'])
        self.assertEqual(driver.call_args_list[1].args,('tab-select',['1']))
        self.assertEqual(self.browser.status()['state'],'waiting_for_user')
        with self.assertRaises(ValueError):self.browser.command({'action':'snapshot','chat_id':'background-scan'})
        self.browser.update(owner='active-task')
        with patch.object(self.browser,'invoke') as driver,self.assertRaises(ValueError):
            self.browser.open_page_for_user('https://example.com/messages/alice',task_id='conversation-review:one',reason='manual review')
        driver.assert_not_called()

    def test_active_handoff_selects_exact_tab_instead_of_current_inbox(self):
        from unittest.mock import patch
        self.browser.update(mode='managed',browser='chrome')
        self.browser.handoff({'chat_id':'chat-x','task_id':'verify','url':'https://x.com/messages/alice'})
        tabs='- 0: (current) [Inbox](https://x.com/messages)\n- 1: [Alice](https://x.com/messages/alice)'
        with patch.object(self.browser,'invoke',return_value=tabs) as driver:
            self.browser.reopen_handoff({'chat_id':'chat-x','task_id':'verify'})
        self.assertIn(('tab-select',['1']),[call.args for call in driver.call_args_list])
        self.assertFalse(any(call.args[0]=='tab-new' for call in driver.call_args_list))

    def test_missing_handoff_url_never_opens_a_blank_browser(self):
        from unittest.mock import patch
        self.browser.update(state='waiting_for_user',mode='managed',browser='chrome',
                            handoff_chat='one',handoff_task='verify',handoff_url=None)
        with patch.object(self.browser,'invoke') as driver, patch.object(self.browser,'_open_managed') as opened:
            with self.assertRaisesRegex(ValueError, '网址'):
                self.browser.reopen_handoff({'chat_id':'one','task_id':'verify'})
        driver.assert_not_called()
        opened.assert_not_called()

    def test_handoff_records_the_live_page_when_the_agent_omits_a_url(self):
        from unittest.mock import patch
        self.browser.update(state='ready',owner='one')
        with patch.object(self.browser,'invoke',return_value='- 0: (current) [Login](https://example.com/challenge)'):
            result=self.browser.handoff({'chat_id':'one','task_id':'verify'})
        self.assertEqual(result['handoff_url'],'https://example.com/challenge')

    def test_reopen_managed_handoff_keeps_owner_task_and_profile(self):
        from unittest.mock import patch
        self.browser.update(mode='managed', browser='chrome')
        handoff = self.browser.handoff({
            'chat_id': 'chat-x', 'task_id': 'unlock-x',
            'url': 'https://x.com/i/chat/pin/recovery',
            'reason': '请完成 Chat PIN 验证',
        })
        expected = {'chat_id': 'chat-x', 'task_id': 'unlock-x'}
        with patch.object(self.browser, 'invoke', wraps=self.browser.invoke) as invoke:
            result = self.browser.reopen_handoff(expected)
            open_call = invoke.call_args_list[1].args
            self.assertEqual(open_call[0], 'open')
            self.assertIn('https://x.com/i/chat/pin/recovery', open_call[1])
            self.assertIn('--profile=' + str(self.root / 'state' / 'profile-chrome'), open_call[1])
            invoke.reset_mock()
            self.browser.reopen_handoff(expected)
            self.assertIn(('tab-new', ['https://x.com/i/chat/pin/recovery']), [call.args for call in invoke.call_args_list])
            self.assertTrue(any(call.args[0]=='run-code' for call in invoke.call_args_list))

        for key in ('state', 'owner', 'handoff_task', 'handoff_chat', 'message'):
            self.assertEqual(result[key], handoff[key])
        with self.assertRaises(ValueError):
            self.browser.command({'action': 'snapshot', 'chat_id': 'chat-x'})
        with self.assertRaises(ValueError):
            self.browser.reopen_handoff({'chat_id': 'stale', 'task_id': 'stale'})
