"""Regression coverage for the audited user journeys; no external sends."""
import json
import os
from pathlib import Path
import tempfile
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from test_overview import server
from creatorops import config, index, outreach


class ProductWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, {'CREATOROPS_HOME': str(self.root/'index'), 'CREATOROPS_CONFIG': str(self.root/'config.json')})
        self.env.start(); self.addCleanup(self.env.stop)
        self.state = patch.object(server, 'STATE', self.root)
        self.state.start(); self.addCleanup(self.state.stop)
        self.creator = {'handle':'alex','platform':'instagram','name':'Alex','followers':12345}

    def brand(self):
        config.save({'brand':'Paper Studio','city':'Shanghai','offer':'a paid stationery review','sender':'Sam'})

    def test_missing_brand_returns_fields_instead_of_broken_draft(self):
        for fn in (outreach.template, outreach.email):
            with self.subTest(fn=fn.__name__), self.assertRaises(ValueError) as raised:
                fn(self.creator)
            self.assertEqual(raised.exception.fields, ['brand','offer'])

    def test_unknown_creator_city_uses_brand_identity_without_industry_claims(self):
        self.brand()
        text=outreach.template(self.creator)
        self.assertIn('Paper Studio',text)
        self.assertIn('Shanghai',text)
        self.assertNotIn('treatment',text)
        text=outreach.template({**self.creator,'location':'Sydney'})
        self.assertNotIn('from Paper Studio in Sydney',text)
        self.assertIn('paid stationery review',outreach.email(self.creator)['text'])

    def test_brand_fields_can_be_cleared(self):
        self.brand()
        self.assertEqual(config.save({'city':''})['city'],'')

    def test_disconnect_removes_stored_credentials_and_disables_use(self):
        with patch.dict(os.environ,{},clear=False):
            server.save_connection({'provider':'apify','values':{'APIFY_TOKEN':'test-secret'}})
            server.save_connection({'provider':'apify','disconnect':True})
            self.assertFalse(os.environ.get('APIFY_TOKEN'), 'disconnected provider retained its token')
            self.assertEqual(json.loads((self.root/'connections.json').read_text())['APIFY_TOKEN'], '')
            self.assertNotIn('test-secret',(self.root/'connections.json').read_text())

    def test_simultaneous_connection_updates_preserve_both_providers(self):
        first_read = threading.Event()
        second_read = threading.Event()
        original_read = server.read_json

        def overlapping_read(path, fallback):
            result = original_read(path, fallback)
            if path.name == 'connections.json':
                if not first_read.is_set():
                    first_read.set()
                    second_read.wait(0.2)
                else:
                    second_read.set()
            return result

        with patch.dict(os.environ), patch.object(server, 'read_json', side_effect=overlapping_read):
            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(server.save_connection, {'provider': 'apify', 'values': {'APIFY_TOKEN': 'fake-apify'}})
                self.assertTrue(first_read.wait(1))
                second = executor.submit(server.save_connection, {'provider': 'modash', 'values': {'MODASH_API_KEY': 'fake-modash', 'MODASH_API_URL': 'https://example.test'}})
                first.result(timeout=2)
                second.result(timeout=2)
        stored = json.loads((self.root / 'connections.json').read_text())
        self.assertEqual(stored, {'APIFY_TOKEN': '', 'MODASH_API_KEY': '', 'MODASH_API_URL': ''})
        self.assertEqual(server.source_key('apify'), 'fake-apify')
        self.assertEqual(server.source_key('modash'), 'fake-modash')

    def test_failed_or_stopped_preparation_can_be_retried_without_editing_text(self):
        for status in ('error', 'stopped'):
            with self.subTest(status=status):
                server.write_json(self.root / 'outreach-review.json', {'review': {
                    'id': 'review', 'creator_id': 1, 'handle': 'alex', 'url': 'https://x.com/alex',
                    'status': 'review', 'text': 'Hello',
                    'browser_preparation': {'chat_id': 'old-chat', 'text': 'Hello'},
                }})
                with patch.object(server.AGENT_CHAT, 'get', return_value={'id': 'old-chat', 'status': status}), \
                     patch.object(server.AGENT_CHAT, 'send', return_value={'id': 'retry-chat'}):
                    result = server.outreach_review_action({'id': 'review', 'action': 'prepare_browser', 'text': 'Hello'})
                self.assertEqual(result['agent_chat'], 'retry-chat')
                stored = json.loads((self.root / 'outreach-review.json').read_text())
                self.assertEqual(stored['review']['browser_preparation']['chat_id'], 'retry-chat')

    def test_review_is_persistent_and_does_not_mean_contacted(self):
        self.brand(); conn=index.connect()
        cid=index.upsert_creator(conn,self.creator);conn.commit();conn.close()
        result=server.save_outreach_review({'drafts':[{'creator_id':cid,'handle':'alex','platform':'instagram','text':'Reviewed text'}]})
        self.assertEqual(result['count'],1)
        restored=server.outreach_reviews()['items'][0]
        self.assertEqual(restored['text'],'Reviewed text')
        conn=index.connect();self.assertEqual(index.get_creators(conn,[cid])[0]['stage'],'new');conn.close()
        server.outreach_review_action({'id':restored['id'],'action':'manual_sent'})
        conn=index.connect();self.assertEqual(index.get_creators(conn,[cid])[0]['stage'],'contacted');conn.close()
        self.assertEqual(server.outreach_reviews()['items'][0]['status'],'sent_manual')

    def test_index_paginates_and_can_filter_a_search_result_set(self):
        conn=index.connect()
        ids=[index.upsert_creator(conn,{**self.creator,'handle':f'person{i}','followers':i}) for i in range(205)];conn.commit()
        self.assertEqual(len(index.query_creators(conn,limit=200,offset=200)),5)
        self.assertEqual([x['id'] for x in index.query_creators(conn,ids=[ids[0]])],[ids[0]])
        self.assertEqual(index.query_creators(conn,ids=[]),[])
        conn.close()

    def test_batch_shortlist_reports_unknown_ids_and_updates_known_people(self):
        conn=index.connect();cid=index.upsert_creator(conn,self.creator);conn.commit();conn.close()
        result=server.batch_shortlist({'ids':[cid,999],'on':True})
        self.assertEqual(result['updated'],[cid]);self.assertEqual(result['failed'],[999])
        conn=index.connect();self.assertEqual(len(index.shortlist_rows(conn)),1);conn.close()

    def test_model_configuration_is_saved_without_returning_the_key(self):
        result=server.save_model({'key':'local-test-key'})
        self.assertNotIn('local-test-key',json.dumps(result))
        self.assertEqual(server.dsh_env()['DEEPSEEK_API_KEY'],'local-test-key')
        self.assertEqual((self.root/'model.json').stat().st_mode & 0o777,0o600)

    def test_new_model_key_recovers_from_broken_legacy_credentials(self):
        self.brand()
        (self.root/'.credentials.yaml').write_text('broken fixture')
        server.save_model({'key':'replacement-test-key'})
        with patch.dict(os.environ,{'DSH_HOME':str(self.root)}),patch.object(server.subprocess,'run',side_effect=AssertionError('Legacy parser must not block recovery')):
            self.assertEqual(server.dsh_env()['DEEPSEEK_API_KEY'],'replacement-test-key')

    def test_outreach_uses_the_saved_language(self):
        self.brand();config.save({'language':'zh'})
        self.assertIn('合作',outreach.template(self.creator))
        self.assertIn('合作',outreach.email(self.creator)['subject'])
        draft=outreach.template(self.creator,'# 内部\n样品免费，不需要押金。\n这是一段超过八十字所以不能整段塞进私信正文的说明，用来确认长文不会被当成可以对外发送的事实。\n')
        self.assertIn('样品免费，不需要押金。',draft)
        self.assertNotIn('超过八十字',draft)


if __name__=='__main__':unittest.main()
