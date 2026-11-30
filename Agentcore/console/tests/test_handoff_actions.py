"""Pending actions resolve their blocker instead of bouncing between app lists."""
import unittest
from unittest.mock import patch
from test_overview import server


class HandoffActionTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(callable(getattr(server,'open_handoff',None)),'Pending actions need a resolving endpoint')

    def test_setup_verification_opens_exact_browser_task_without_a_chat(self):
        status={'state':'waiting_for_user','handoff_chat':None,'handoff_task':'inbox-setup:one','handoff_url':'https://example.com/login','message':'登录'}
        with patch.object(server.BROWSER,'status',return_value=status),patch.object(server.BROWSER,'reopen_handoff',return_value=status) as reopen:
            action=server.open_handoff({'kind':'browser_verification','chat_id':None,'task_id':'inbox-setup:one'})
        reopen.assert_called_once_with({'chat_id':None,'task_id':'inbox-setup:one'})
        self.assertTrue(action['onboarding'])
        self.assertNotIn('internal_url',action)
        self.assertEqual(server.browser_verifications(status)[0]['task_id'],'inbox-setup:one')

    def test_stale_verification_does_not_open_home_or_an_unrelated_task(self):
        status={'state':'ready','parked_handoffs':[]}
        with patch.object(server.BROWSER,'status',return_value=status),patch.object(server.BROWSER,'reopen_handoff') as reopen:
            with self.assertRaises(ValueError):server.open_handoff({'kind':'browser_verification','chat_id':None,'task_id':'gone'})
        reopen.assert_not_called()

    def test_manual_takeover_is_not_a_website_verification(self):
        self.assertEqual(server.browser_verifications({
            'state':'waiting_for_user','handoff_task':'manual-takeover',
            'handoff_url':None,'handoff_chat':None,
        }), [])

    def test_manual_conversation_is_one_pending_item_and_handback_releases_its_browser(self):
        current={'state':'waiting_for_user','handoff_task':'conversation-review:one','handoff_chat':None}
        conv={'key':'one'}
        self.assertEqual(server.browser_verifications(current),[])
        with patch.object(server.BROWSER,'status',return_value=current),patch.object(server.BROWSER,'resume') as resume,patch.object(server.AUTOPILOT,'find_conversation',return_value=conv),patch.object(server.AUTOPILOT,'resolve',return_value={'key':'one','status':'active'}):
            self.assertEqual(server.resolve_autopilot_handoff('one')['status'],'active')
        resume.assert_called_once_with(expected={'chat_id':None,'task_id':'conversation-review:one'})

    def test_private_message_opens_saved_conversation_url_in_work_browser(self):
        conv={'key':'one','status':'handoff','url':'https://example.com/messages/alice','recipient':'Alice'}
        with patch.object(server.AUTOPILOT,'find_conversation',return_value=conv),patch.object(server.BROWSER,'open_page_for_user',return_value={'state':'ready'}) as opened,patch.object(server,'release_browser_owner'):
            result=server.open_handoff({'kind':'autopilot','id':'one'})
        opened.assert_called_once_with('https://example.com/messages/alice',task_id='conversation-review:one',reason='请处理这段私信，完成后交还助手')
        self.assertEqual(result['kind'],'autopilot')
        self.assertNotIn('internal_url',result)
