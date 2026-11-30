"""Stable thread identity wins over changing names; ambiguous identities stay apart."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).parents[1]))
from autopilot import Autopilot
from conversation_archive import build_archive


class DossierIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ap = self.load()

    def tearDown(self):
        self.tmp.cleanup()

    def load(self):
        return Autopilot(self.root, start_chat=lambda *a, **k: {}, chat_status=lambda _: 'done', browser=object())

    def dispatch(self, name, url=None, **extra):
        return self.ap.dispatch({'channel':'Instagram', 'recipient':name, 'url':url,
                                 'messages':[{'from':'them','text':'Hello'}], **extra})

    def test_same_thread_reuses_job_and_persists_alias_even_when_input_is_unchanged(self):
        first = self.dispatch('Michazo', 'https://www.instagram.com/direct/t/123/')
        second = self.dispatch('michazo777', 'https://www.instagram.com/direct/t/123/?source=inbox#latest')
        self.assertEqual(first['job'], second['job'])
        self.assertEqual(len(self.ap.conversations), 1)
        c = next(iter(self.load().conversations.values()))
        self.assertIn('michazo777', c.get('aliases', []))
        self.assertEqual(c['key'], 'Instagram:michazo')

    def test_same_name_on_different_threads_or_channels_does_not_merge(self):
        self.dispatch('Sam', 'https://example.com/messages/one')
        self.dispatch('Sam', 'https://example.com/messages/two')
        self.ap.dispatch({'channel':'Other','recipient':'Sam','url':'https://example.com/messages/one',
                          'messages':[{'from':'them','text':'Hello'}]})
        self.assertEqual(len(self.ap.conversations), 3)
        self.assertEqual(len(self.ap.jobs), 3)

    def test_shared_inbox_url_does_not_identify_a_person(self):
        self.dispatch('Alice', 'https://example.com/messages/inbox')
        self.dispatch('Bob', 'https://example.com/messages/inbox')
        self.assertEqual(len(self.ap.conversations), 2)

    def test_context_can_associate_alias_with_evidence_but_cannot_override_thread_conflict(self):
        self.dispatch('Alice')
        self.dispatch('Alicia', archive_key='Instagram:alice', identity_reason='网页资料确认账号改名，历史预约编号一致')
        self.assertEqual(len(self.ap.conversations), 1)
        with self.assertRaises(ValueError):
            self.dispatch('Unknown', archive_key='Instagram:alice')
        self.dispatch('Different', 'https://example.com/chat/one')
        with self.assertRaises(ValueError):
            self.dispatch('Another', 'https://example.com/chat/two', archive_key='Instagram:different', identity_reason='昵称看起来一样')
        with self.assertRaises(ValueError):
            self.dispatch('Cross', archive_key='Other:alice', identity_reason='同名')

    def test_unknown_channel_can_supply_observed_conversation_id(self):
        self.dispatch('Alice', 'https://private.example/workspace', conversation_id='room-9')
        self.dispatch('Alicia', 'https://private.example/workspace', conversation_id='room-9')
        self.assertEqual(len(self.ap.conversations), 1)

    def test_legacy_duplicates_merge_without_losing_jobs_memories_or_session_links(self):
        old = {'key':'Instagram:michazo','channel':'Instagram','recipient':'Michazo','created':'2026-01-01',
               'status':'active','summary':'Original memory','facts':['First fact'], 'url':'https://example.com/chat/123'}
        other = {'key':'Instagram:michazo777','channel':'Instagram','recipient':'michazo777','created':'2026-01-02',
                 'status':'handoff','summary':'Other memory','facts':['Other fact'],'url':'https://example.com/chat/123/'}
        job = {'id':'j','key':other['key'],'recipient':'michazo777','status':'sent','created':'2026-01-02','updated':'2026-01-02'}
        (self.root/'autopilot-state.json').write_text(json.dumps({'conversations':{old['key']:old,other['key']:other},'jobs':{'j':job}}))
        ap = self.load()
        self.assertEqual(len(ap.conversations), 1)
        c = ap.find_conversation(other['key'])
        self.assertEqual(c['key'], old['key'])
        self.assertEqual(c['status'], 'handoff')
        self.assertEqual(set(c['facts']), {'First fact','Other fact'})
        self.assertIn('Other memory', json.dumps(c, ensure_ascii=False))
        self.assertEqual(ap.jobs['j']['key'], old['key'])
        chats = [{'id':'old-native','unattended':True,'session_key':other['key']},
                 {'id':'old-prompt','unattended':True,'messages':[{'role':'user','text':'【自动值班 · 工位】任务 job-old：Instagram 上 @michazo777 的私信。'}]}]
        self.assertEqual({s['id'] for s in build_archive(c,list(ap.jobs.values()),chats)['sessions']}, {'old-native','old-prompt'})
        backup = json.loads(next(self.root.glob('autopilot-state.before-identity-*.json')).read_text())
        self.assertEqual(set(backup['conversations']), {old['key'], other['key']})
        self.assertEqual(backup['jobs']['j']['key'], other['key'])
        self.assertEqual(len(self.load().conversations), 1)

    def test_stable_account_can_span_threads_but_conflicting_accounts_are_rejected(self):
        self.dispatch('Alice', 'https://example.com/chat/one', account_id='account-7')
        self.dispatch('Alicia', 'https://example.com/chat/two', account_id='account-7')
        self.assertEqual(len(self.ap.conversations), 1)
        with self.assertRaises(ValueError):
            self.dispatch('Other', 'https://example.com/chat/two', account_id='account-8')

    def test_context_association_merges_an_existing_unidentified_alias_record(self):
        self.dispatch('Alice')
        self.dispatch('Alicia')
        for j in self.ap.jobs.values():
            j['status'] = 'sent'
        self.ap.update_conversation({'channel':'Instagram','recipient':'Alicia','archive_key':'Instagram:alice',
                                     'identity_reason':'页面个人资料和历史预约编号一致'})
        self.assertEqual(len(self.ap.conversations), 1)
        self.assertEqual({j['key'] for j in self.ap.jobs.values()}, {'Instagram:alice'})
        self.assertEqual(self.ap.find_conversation('Instagram:alicia')['key'], 'Instagram:alice')

    def test_same_display_name_sessions_do_not_cross_known_thread_keys(self):
        self.dispatch('Sam', 'https://example.com/chat/one')
        self.dispatch('Sam', 'https://example.com/chat/two')
        one, two = self.ap.conversations.values()
        chats=[{'id':'wrong','unattended':True,'session_key':two['key'],
                'messages':[{'role':'user','text':'【自动值班 · 工位】任务 unknown：Instagram 上 @Sam 的私信。'}]}]
        self.assertEqual(build_archive(one, list(self.ap.jobs.values()), chats)['sessions'], [])

    def test_new_stable_thread_cannot_claim_old_unidentified_namesake_without_evidence(self):
        self.dispatch('Sam')
        self.dispatch('Sam', 'https://example.com/chat/two')
        self.assertEqual(len(self.ap.conversations), 2)

    def test_legacy_concurrent_jobs_defer_merge_until_they_finish(self):
        self.dispatch('Alice', 'https://example.com/chat/one')
        original = next(iter(self.ap.conversations.values()))
        duplicate = {**original, 'key':'Instagram:alicia', 'recipient':'Alicia', 'created':'9999'}
        self.ap.conversations[duplicate['key']] = duplicate
        job = next(iter(self.ap.jobs.values()))
        self.ap.jobs['second'] = {**job,'id':'second','key':duplicate['key']}
        self.ap._persist()
        self.ap._reconcile_dossiers()
        self.assertEqual(len(self.ap.conversations), 2)
        for job in self.ap.jobs.values(): job['status'] = 'sent'
        self.ap._reconcile_dossiers()
        self.assertEqual(len(self.ap.conversations), 1)
        self.assertEqual(len(self.ap.jobs), 2)
