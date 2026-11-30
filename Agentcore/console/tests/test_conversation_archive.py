import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).parents[1]))
from conversation_archive import build_archive


class ConversationArchiveTests(unittest.TestCase):
    def test_archive_links_runs_without_mixing_handles_platforms_or_user_tasks(self):
        conversation = {'key':'Instagram:alice','channel':'Instagram','recipient':'alice'}
        jobs = [{'id':'job-a','key':'Instagram:alice','worker':'a','sender':'b','created':'2026-01-01'},
                {'id':'job-b','key':'X:alice','worker':'other','created':'2026-01-01'}]
        chats = [
            {'id':'a','unattended':True,'session_key':'Instagram:alice','updated':2},
            {'id':'b','unattended':True,'updated':3},
            {'id':'old','unattended':True,'updated':1,'messages':[{'role':'user','text':'【自动值班 · 工位】任务 job-old：Instagram 上 @alice 的私信。\nCurrent dossier'}]},
            {'id':'wrong','unattended':True,'messages':[{'role':'user','text':'【自动值班 · 工位】任务 job-other：Instagram 上 @alice2 的私信。'}]},
            {'id':'other','unattended':True,'session_key':'X:alice'},
            {'id':'user','unattended':False,'session_key':'Instagram:alice'},
        ]
        archive = build_archive(conversation, jobs, chats)
        self.assertEqual([s['id'] for s in archive['sessions']], ['b','a','old'])
        self.assertEqual([j['id'] for j in archive['jobs']], ['job-a'])
        self.assertEqual(archive['sessions'][0]['roles'], ['发送'])

    def test_historic_batch_sender_uses_job_identity_and_malformed_logs_are_ignored(self):
        c={'key':'Instagram:alice','channel':'Instagram','recipient':'alice'}
        jobs=[{'id':'job-a','key':c['key']}]
        chats=[{'id':'send','unattended':True,'messages':[{'role':'user','text':'【自动值班 · 发送】\n[{"job":"job-a","recipient":"alice"}]'}]},
               {'id':'malformed','unattended':True,'messages':[{'role':'user','text':'【自动值班 · 发送】\nnot JSON'}]}]
        self.assertEqual([s['id'] for s in build_archive(c,jobs,chats)['sessions']],['send'])
