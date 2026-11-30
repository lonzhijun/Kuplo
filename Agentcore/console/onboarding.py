"""Persistent first-run setup and a bounded, browser-authenticated inbox inventory."""
import copy
import json
from pathlib import Path
import threading
import time
import uuid
from urllib.parse import urlsplit
from browser_workspace import public_url
from conversation_identity import thread_refs

SCAN_SCRIPT = (Path(__file__).with_name('inbox_scan.js')).read_text()


def scan_result(output):
    if isinstance(output, dict):
        return output
    text = str(output or '').strip()
    if '### Result\n' in text:
        text = text.split('### Result\n', 1)[1].lstrip()
    try:
        result, _ = json.JSONDecoder().raw_decode(text)
        if isinstance(result, str): result = json.loads(result)
        if isinstance(result, dict) and result.get('kind'): return result
    except ValueError:
        pass
    raise ValueError('页面读取未返回有效的收件箱结果，请重试')


class Onboarding:
    def __init__(self, root, *, browser, autopilot, established=lambda: False, chat_lookup=None, model_ready=lambda: False):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.browser,self.ap=browser,autopilot
        self.chat_lookup=chat_lookup
        self.model_ready=model_ready
        self.lock=threading.RLock();self.worker=None;self.login_probe=threading.Lock()
        try:self.state=json.loads((self.root/'setup.json').read_text())
        except (OSError,ValueError):self.state={'established':bool(established() or autopilot.snapshot()['config']['channels']),'completed':False,'dismissed':False,'step':'browser','scan':{'state':'idle'},'brand':{'status':'new','messages':[]}}
        self.state['brand'].setdefault('document_name', '品牌资料-'+uuid.uuid4().hex[:8]+'.md')
        self._save()
        if self.state['scan']['state'] in {'scanning','connecting'}:
            self.state['scan'].update(state='interrupted',message='上次搭建中断了，可以继续重试')
            self._save()

    def _save(self):
        path=self.root/'setup.json';tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.state,ensure_ascii=False,indent=2));tmp.chmod(0o600);tmp.replace(path)

    def _availability(self):
        # The browser lease outlives individual commands. Only reclaim a lease
        # after the owning chat is known to have finished, under the command lock.
        s=self.browser.status()
        if not self.browser.commands.acquire(blocking=False):
            return s,'浏览器正在执行网页操作，请稍后重试'
        try:
            s=self.browser.status()
            owner=s.get('owner');chat=None
            if owner and self.chat_lookup and s['state'] in {'ready','disconnected'}:
                try:chat=self.chat_lookup(owner)
                except ValueError:chat={'status':'missing'}
                if chat.get('status') in {'done','stopped','error','missing'}:
                    self.browser.release_owner(owner)
                    s=self.browser.status()
            if s.get('owner'):
                title=str((chat or {}).get('title') or '').strip()
                return s,('浏览器正在处理：'+title+'。完成后可重试聘请' if title else '浏览器仍由其他任务使用，请稍后重试')
            if s['state']=='waiting_for_user':return s,'浏览器正在等待登录或验证，请先完成后交还控制'
            if s['state']=='connecting':return s,'浏览器正在连接，请连接完成后重试'
            if s['state']=='working':return s,'浏览器正在执行网页操作，请稍后重试'
            if self.ap.snapshot()['queue']:return s,'私信队列中还有待处理的回复，请处理完后重试聘请'
            return s,''
        finally:self.browser.commands.release()

    def _refresh_login(self):
        observe=getattr(self.browser,'observe_setup_page',None)
        if not observe or not self.login_probe.acquire(blocking=False):return
        acquired=self.browser.commands.acquire(blocking=False)
        try:
            if not acquired:return
            s=self.browser.status();channels=self.state['scan'].get('channels',[])
            matching=s['state']=='waiting_for_user' and not s.get('handoff_chat') and any(s.get('handoff_task')=='inbox-setup:'+ch['id'] for ch in channels)
            channel=next((ch for ch in channels if ch.get('name')==self.state['scan'].get('current')),channels[0] if channels else None)
            if not channel:return True
            expected={'chat_id':None,'task_id':s['handoff_task']} if matching else None
            if not matching and (s['state']!='ready' or s.get('owner')):
                if self.state['scan']['state']=='needs_login':self._progress(state='idle',message='')
                return True
            page=None
            for attempt in range(4):
                result=observe(expected,SCAN_SCRIPT) if matching else observe(None,SCAN_SCRIPT,url=channel['url'])
                if not result:return
                page={'kind':'closed'} if result.get('closed') else scan_result(result['output'])
                if page.get('kind') not in {'unknown','loading'} or attempt==3:break
                time.sleep(.4)
            kind=page.get('kind')
            if kind in {'login','verification'}:
                message='还差一步，请在打开的网页中登录' if kind=='login' else '网页需要安全验证，完成后再继续'
                if not matching:
                    self.browser.handoff({'chat_id':None,'task_id':'inbox-setup:'+channel['id'],'url':page.get('url') or channel['url'],'reason':message})
                self._progress(state='needs_login' if kind=='login' else 'needs_verification',message=message)
                return True
            if matching:self.browser.clear_setup_handoff(expected)
            with self.lock:
                if self.state['scan']['state'] in {'needs_login','needs_verification'} or kind in {'closed','inbox','empty'}:
                    self._progress(state='idle',message='')
            return True
        except (ValueError,KeyError):pass
        finally:
            if acquired:self.browser.commands.release()
            self.login_probe.release()

    def snapshot(self, *, check_login=False):
        confirmed=True
        if check_login and self.state['scan']['state'] in {'needs_login','needs_url','needs_verification','idle'}:confirmed=self._refresh_login()
        if self.state['scan']['state']=='busy':
            _,message=self._availability()
            with self.lock:
                if self.state['scan']['state']=='busy':
                    self._progress(state='busy' if message else 'idle',message=message)
        with self.lock:
            result=copy.deepcopy(self.state)
        result['missing']=self.missing()
        result['ready_to_finish']=not result['missing']
        # A saved "done" flag from an older build does not hide missing setup.
        result['should_open']=not result.get('dismissed') and not (result.get('completed') and result['ready_to_finish'])
        result['browser']=self.browser.status()
        if check_login and confirmed is not True:result['scan']['login_check_pending']=True
        return result

    def update(self, body):
        with self.lock:
            action=body.get('action')
            if action=='dismiss':self.state['dismissed']=True
            elif action=='step':
                if body.get('step') not in {'browser','inbox','brand','done'}:raise ValueError('未知引导步骤')
                self.state['step']=body['step']
            elif action=='brand':
                messages=body.get('messages',[])
                if not isinstance(messages,list) or len(messages)>60:raise ValueError('品牌对话过长，请先保存已有资料')
                if any(not isinstance(m,dict) or m.get('role') not in {'user','assistant'} or not isinstance(m.get('content'),str) or len(m['content'])>20000 for m in messages):
                    raise ValueError('品牌对话格式不正确')
                draft=body.get('draft')
                if draft is not None and (not isinstance(draft,dict) or len(json.dumps(draft))>100000):raise ValueError('资料草稿过长')
                self.state['brand'].update(messages=messages,draft=draft,status=body.get('status','draft'),input=str(body.get('input',''))[:20000])
            elif action=='complete':
                if self.state['scan']['state'] in {'scanning','connecting'}:raise ValueError('收件箱仍在搭建，请稍候或稍后继续')
                missing=self.missing()
                if missing:
                    labels={'model':'先在设置里保存模型密钥','inbox':'先添加并登录一个收件箱'}
                    raise ValueError('还不能完成引导：' + '；'.join(labels[item] for item in missing))
                self.state.update(completed=True,step='done',established=True)
                self.state['brand']['status']='saved' if body.get('brand')=='saved' else 'later'
            else:raise ValueError('未知引导操作')
            self._save()
        return self.snapshot()

    def missing(self):
        items=[]
        if not self.model_ready():
            items.append('model')
        channels=[c for c in self.ap.snapshot()['config']['channels'] if c.get('enabled', True)]
        if self.state['scan'].get('state')!='ready' or not channels:
            items.append('inbox')
        return items

    def connect(self, body):
        status=self.browser.status()
        if status['state']=='disconnected':
            payload={'mode':body.get('mode','managed'),'browser':body.get('browser','chrome'),'background':True}
            if body.get('url'):
                payload['url']=body['url']
            self.browser.connect(payload)
        return self.snapshot()

    def start_inboxes(self, body):
        incoming=body.get('channels') or [{'url':body.get('url'),'name':body.get('name')}]
        if not isinstance(incoming,list) or not incoming or len(incoming)>10:raise ValueError('一次最多搭建 10 个收件箱')
        requests=[]
        for item in incoming:
            url=public_url(str(item.get('url') or '').strip())
            requests.append({'url':url,'name':str(item.get('name') or urlsplit(url).hostname)[:40]})
        with self.lock:
            if self.worker and self.worker.is_alive():raise ValueError('正在搭建收件箱，请等本轮完成')
            # Keep existing channels and their enable/disable state intact.
            with self.ap.lock:
                channels=copy.deepcopy(self.ap.config['channels'])
                for request in requests:
                    existing=next((c for c in channels if c['url'].rstrip('/')==request['url'].rstrip('/')),None)
                    if existing:request.update(id=existing['id'],name=existing['name'])
                    else:
                        request['id']='ch-'+uuid.uuid4().hex[:8]
                        channels.append({**request,'enabled':True})
                self.ap.configure({'channels':channels})
            self.state.update(step='inbox')
            self.state['scan']={'state':'scanning','message':'正在为您聘请私信专员','channels':requests,'count':0,'results':[],'started':time.time()}
            self._save()
            self.worker=threading.Thread(target=self._scan,args=(requests,),daemon=True);self.worker.start()
        return self.snapshot()

    def _progress(self, **values):
        with self.lock:self.state['scan'].update(**values);self._save()

    def _scan(self, channels):
        owner='setup-'+uuid.uuid4().hex[:10]
        if not self.browser.commands.acquire(blocking=False):
            self._progress(state='busy',message='浏览器正在处理其他任务，结束后点重试继续搭建');return
        try:
            s=self.browser.status()
            if s['state']=='waiting_for_user' and str(s.get('handoff_task','')).startswith('inbox-setup:') and not s.get('handoff_chat'):
                self.browser.resume(expected={'chat_id':None,'task_id':s['handoff_task']})
                s=self.browser.status()
            s,message=self._availability()
            if message:
                self._progress(state='busy',message=message);return
            if s['state']!='ready':
                try:
                    self.browser.connect({'mode':'managed','browser':s.get('browser') or 'chrome','url':channels[0]['url'],'background':True}, wait=True)
                except ValueError as error:
                    self._progress(state='needs_browser',message=str(error));return
                s=self.browser.status()
            if s['state']!='ready':
                self._progress(state='needs_browser',message=s.get('message') or '先连接浏览器，再继续搭建');return
            self.browser.update(owner=owner)
            total=0;results=[]
            for channel in channels:
                self._progress(current=channel['name'])
                self.browser.command({'chat_id':owner,'action':'tab-new','args':[channel['url']]})
                page=None
                for attempt in range(6):
                    page=scan_result(self.browser.command({'chat_id':owner,'action':'eval','args':[SCAN_SCRIPT]})['output'])
                    if page.get('kind') not in {'loading','unknown'} or attempt==5:break
                    time.sleep(.6)
                kind=page.get('kind')
                if kind not in {'inbox','empty'}:
                    state={'login':'needs_login','verification':'needs_verification','loading':'needs_url'}.get(kind,'needs_url')
                    text={'needs_login':'还差一步，请在打开的网页中登录',
                          'needs_verification':'网页需要安全验证，完成后再继续搭建',
                          'needs_url':'还未找到收件箱列表，请确认网址并等待页面加载后重试'}[state]
                    if state in {'needs_login','needs_verification'}:
                        self.browser.release_owner(owner)
                        handoff={'chat_id':None,'task_id':'inbox-setup:'+channel['id']}
                        self.browser.handoff({**handoff,'url':page.get('url') or channel['url'],'reason':text})
                        if s.get('mode')=='managed' and s.get('background'):
                            self.browser.reopen_handoff(handoff)
                    self._progress(state=state,message=text,count=total,results=results);return
                actual=public_url(page.get('url'))
                if (urlsplit(actual).hostname or '').removeprefix('www.')!=(urlsplit(channel['url']).hostname or '').removeprefix('www.'):
                    self._progress(state='needs_url',message='网页跳到了其他网站，请确认收件箱网址');return
                indexed=set();previews=[]
                with self.ap.lock:
                    for item in page.get('items',[])[:100]:
                        if not isinstance(item,dict):continue
                        url=item.get('url');name=str(item.get('recipient') or '').strip()[:80]
                        if not name or not thread_refs(url,item.get('conversation_id')) or urlsplit(url).hostname!=urlsplit(actual).hostname:continue
                        c=self.ap._dossier(channel['name'],name,url,conversation_id=item.get('conversation_id'))
                        self.ap.record_room_type(c, item)
                        c['inbox_preview']=str(item.get('preview') or '')[:300];c['indexed_at']=time.time()
                        indexed.add(c['key']);previews.append({'key':c['key'],'recipient':name,'url':url})
                    self.ap._persist()
                if kind=='inbox' and not indexed:
                    self._progress(state='needs_url',message='已找到列表，但还无法确认会话标识。请确认收件箱网址后重试');return
                total+=len(indexed);results.append({'channel':channel['name'],'url':channel['url'],'count':len(indexed),'items':previews})
                self._progress(count=total,results=results)
            self._progress(state='ready',message='您的私信箱已搭建好',finished=time.time())
        except Exception as error:
            self._progress(state='error',message=str(error)[:400] or '搭建中断，请重试')
        finally:
            self.browser.release_owner(owner)
            self.browser.commands.release()
