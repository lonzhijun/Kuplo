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

    def test_bot_chat_bound_to_inbox_and_separate_from_workers(self):
        shop = dict(id='ig',name='Instagram',url='https://example.org/inbox')
        other = dict(id='red',name='小红书',url='https://example.org/red')
        self.ap.config['channels'] = [{**shop,'enabled':True,'bot_instruction':'先问颜色'}, {**other,'enabled':True}]
        path = '/api/agent/chat'
        self.assertEqual(self.request(path+'?bot=ig')['messages'], [])
        def finish(sid, text, control):
            with self.chat.lock:
                item = self.chat.chats[sid]
                item['status'] = 'done'
                self.chat._save(item)
                self.chat.active.pop(sid)
        with patch.object(self.chat,'_run',side_effect=finish) as run:
            first = self.request(path,dict(bot_ref=shop,text='看看进度'))
            self.assertNotIn('unattended',first)
            self.assertEqual(first['messages'][0]['text'],'看看进度')
            self.assertNotEqual(first['id'],'chat-worker')
            self.assertIn('先问颜色',run.call_args.args[1])
            self.assertNotIn('小红书',run.call_args.args[1])
            self.assertEqual(self.request(path+'?bot=ig')['id'],first['id'])
            self.assertEqual(self.request(path+'?bot=red')['messages'],[])
            second = self.request(path,dict(id=first['id'],text='继续'))
            self.assertEqual(second['session'],first['session'])
            self.assertIn('Instagram',run.call_args.args[1])
            self.assertEqual(self.request(path,dict(bot_ref=shop,text='再看一次'))['id'],first['id'])
            routed = self.request(path,dict(route_task=True,text='看看 IG 私信'))
            self.assertEqual(routed['id'],first['id'])
            self.assertIn('先问颜色',run.call_args.args[1])
            plain = self.request(path,dict(route_task=True,text='找十位 Instagram 达人并联系'))
            self.assertNotIn('bot_ref',plain)
            query = dict(route_task=True,text='帮我查看未读私信')
            count = run.call_count
            options = self.request(path,query)['options']
            self.assertEqual(run.call_count,count)
            choice = dict(query,route_selection=options[:1])
            self.assertEqual(self.request(path,choice)['id'],first['id'])
            self.ap.config['channels'][0]['enabled'] = False
            self.assertEqual(run.call_count,count+1)
            with self.assertRaises(HTTPError) as stale:
                self.request(path,choice)
            self.assertEqual(stale.exception.code,422)
            stale.exception.close()
            self.ap.config['channels'][0]['enabled'] = True
            for ref, sid in [(other,first['id']),(shop,'chat-worker'),({**shop,'url':'https://wrong'},None)]:
                with self.assertRaises(HTTPError) as error:
                    self.request(path,dict(id=sid,bot_ref=ref,text='不能执行'))
                self.assertEqual(error.exception.code,422)
                error.exception.close()
            self.assertEqual(run.call_count,count+1)
            self.assertEqual(self.chat.get('chat-worker')['messages'],[])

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
