import json
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from test_overview import server


class ChatManagementHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.chat=server.AgentChat(Path(self.tmp.name)/'chats',Path(self.tmp.name),[],lambda:{})
        self.addCleanup(self.chat.close)
        for cid,internal in [('chat-user',False),('chat-worker',True)]:
            data={'id':cid,'title':'测试任务','status':'done','unattended':internal,'updated':1,'messages':[], 'session':'session-test'}
            if internal:data['session_key']='Instagram:alice'
            self.chat.chats[cid]=data;self.chat._save(data)
        self.patch=patch.object(server,'AGENT_CHAT',self.chat);self.patch.start();self.addCleanup(self.patch.stop)
        self.ap=server.Autopilot(Path(self.tmp.name)/'duty',start_chat=lambda *a,**k:None,chat_status=lambda x:'done',browser=None)
        self.ap.conversations={'Instagram:alice':{'key':'Instagram:alice','channel':'Instagram','recipient':'alice','summary':'已确认周二'}}
        self.ap_patch=patch.object(server,'AUTOPILOT',self.ap);self.ap_patch.start();self.addCleanup(self.ap_patch.stop)
        self.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close)
        self.base=f'http://127.0.0.1:{self.http.server_port}'

    def close(self):self.http.shutdown();self.http.server_close();self.thread.join()
    def request(self,path,body=None):
        with urlopen(Request(self.base+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})) as r:return json.load(r)

    def test_management_roundtrip_and_archive_filter_share_actual_routes(self):
        self.request('/api/agent/manage',{'id':'chat-user','action':'rename','title':'新名称'})
        self.request('/api/agent/manage',{'id':'chat-user','action':'favorite','value':True})
        user=next(c for c in self.request('/api/agent/chats')['items'] if c['id']=='chat-user')
        self.assertEqual(user['title'],'新名称');self.assertTrue(user['favorite'])
        archive=self.request('/api/autopilot/conversation?key=Instagram%3Aalice')
        self.assertEqual([s['id'] for s in archive['sessions']],['chat-worker'])
        self.assertEqual(archive['conversation']['summary'],'已确认周二')
        with self.assertRaises(HTTPError) as error:self.request('/api/agent/manage',{'id':'chat-worker','action':'delete'})
        self.assertEqual(error.exception.code,422);error.exception.close()
        self.request('/api/agent/manage',{'id':'chat-user','action':'delete'})
        self.assertEqual([c['id'] for c in self.request('/api/agent/chats')['items']],['chat-worker'])
