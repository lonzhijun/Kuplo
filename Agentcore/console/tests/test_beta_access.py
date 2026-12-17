import json
import os
import unittest
from unittest.mock import patch

import test_workflow_http as workflow

server = workflow.server


class BetaAccess(unittest.TestCase):
    def setUp(self):
        self.case = workflow.WorkflowHTTPTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_plan_and_personal_sources(self):
        plan = self.case.request('/api/entitlements')
        self.assertEqual(plan['subscription'], 'disabled')
        self.assertTrue(plan['features']['byok'])
        for source in ('apify', 'modash', 'tikhub', 'monid'):
            field = server.CONNECTION_FIELDS[source][0]
            token = 'synthetic-value-' + source
            with patch.dict(os.environ):
                self.case.request('/api/connections', {'provider':source, 'values':{field:token}})
                state = self.case.request('/api/providers')
                self.assertTrue(any(p['name']==source and p['available'] for p in state['providers']))
                self.assertNotIn(token, json.dumps(state))
                self.assertNotIn(token, (self.case.root/'connections.json').read_text())
                self.assertNotEqual(os.getenv(field),token)
                self.assertEqual(server.source_key(source),token)
                self.case.request('/api/connections',{'provider':source,'disconnect':True})
                self.assertFalse(server.source_key(source))

    def test_no_implicit_spend(self):
        with patch.object(server.research.tikhub,'fetch') as fetch:
            with self.assertRaises(ValueError):
                server.research.submit(dict(provider='tikhub',mode='accounts',query='tea'),'dummy',sync=True)
            fetch.assert_not_called()
            fetch.return_value=[]
            data=dict(provider='tikhub',mode='accounts',platform='zhihu',query='tea',confirm_cost=True)
            result=server.research.submit(data,'dummy',sync=True)
            self.assertEqual(result['status'],'completed')
            server.research.submit(dict(data,id=result['id']),'dummy',sync=True)
            fetch.assert_called_once_with('zhihu','tea','dummy')
            self.assertNotIn('dummy',json.dumps(result))

    def test_policy_is_checked_locally(self):
        with patch.object(server.entitlements,'current',return_value={'features':{}}),patch.object(server.research,'submit') as submit:
            with self.assertRaises(ValueError):
                server.submit_research({'provider':'tikhub','confirm_cost':True})
            submit.assert_not_called()
