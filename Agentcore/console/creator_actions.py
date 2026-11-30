"""Creator list actions and explicit, platform-matched outreach approvals."""
import hashlib
import json
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

ALIASES={'instagram':'instagram','抖音':'douyin','douyin':'douyin','tiktok':'tiktok','tik tok':'tiktok','x':'x','twitter':'x','youtube':'youtube','小红书':'xiaohongshu','xiaohongshu':'xiaohongshu','facebook':'facebook','linkedin':'linkedin'}
DOMAINS={'instagram.com':'instagram','douyin.com':'douyin','tiktok.com':'tiktok','x.com':'x','twitter.com':'x','youtube.com':'youtube','xiaohongshu.com':'xiaohongshu','facebook.com':'facebook','linkedin.com':'linkedin'}
def platform_host(url):
    try:host=(urlsplit(str(url or '')).hostname or '').lower().removeprefix('www.')
    except ValueError:return ''
    return next((platform for domain,platform in DOMAINS.items() if host==domain or host.endswith('.'+domain)),host)
def compatible(creator,channel):
    platform=ALIASES.get(str(creator.get('platform') or '').lower(),str(creator.get('platform') or '').lower())
    profile=platform_host(creator.get('url'))
    if platform in DOMAINS.values() and profile and profile!=platform:return False
    return platform_host(channel.get('url'))==(platform if platform in DOMAINS.values() else profile or platform)

def contact_restriction(creator):
    if str(creator.get('platform') or '').lower() == 'youtube':
        return 'YouTube 仅用于研究，不支持站内私信；请添加已核实的其他平台主页或使用公开商务邮箱'
    return ''

class CreatorActions:
    def __init__(self,root,*,index,autopilot):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.index,self.ap=index,autopilot;self.lock=threading.RLock()
    @staticmethod
    def ids(values):
        if not isinstance(values,list) or not values or len(values)>50:raise ValueError('每次请选择 1–50 位创作者')
        ids=list(dict.fromkeys(int(v) for v in values))
        if any(v<=0 for v in ids):raise ValueError('创作者编号无效')
        return ids
    def options(self,ids):
        ids=self.ids(ids);conn=self.index.connect()
        try:rows=self.index.get_creators(conn,ids)
        finally:conn.close()
        channels=self.ap.snapshot()['config']['channels']
        return {'creators':[{**c,'channels':[{'id':ch['id'],'name':ch['name'],'url':ch['url']} for ch in channels if ch['enabled'] and compatible(c,ch)],'removed':bool(c.get('removed_at')), 'contact_restriction':contact_restriction(c)} for c in rows]}
    def remove(self,ids,restore=False):
        ids=self.ids(ids);conn=self.index.connect()
        try:
            found={c['id'] for c in self.index.get_creators(conn,ids)}
            for cid in found:self.index.set_removed(conn,cid,not restore)
            conn.commit()
        finally:conn.close()
        return {'updated':sorted(found),'failed':[i for i in ids if i not in found]}
    def contact(self,body):
        if body.get('confirmed') is not True:raise ValueError('请先确认联系人和对应收件箱')
        request=str(body.get('request_id') or '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',request):raise ValueError('缺少有效的联系批次，请重新打开确认窗口')
        items=body.get('items');ids=self.ids([i['id'] for i in items] if isinstance(items,list) else None)
        if len(ids)!=len(items):raise ValueError('联系人重复，请重新选择')
        signature=hashlib.sha256(json.dumps({'items':items,'note':body.get('note') or ''},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        with self.lock:
            file=self.root/'contact-batches.json'
            saved=json.loads(file.read_text()) if file.exists() else {}
            previous=saved.get(request)
            if previous:
                if previous['signature']!=signature:raise ValueError('这一批次的联系人已更改，请重新确认')
                return previous['result']
            rows={c['id']:c for c in self.options([i['id'] for i in items])['creators']}
            result={'queued':[],'failed':[],'duty_on':self.ap.snapshot()['config']['on']}
            for item in items:
                cid=int(item['id']);creator=rows.get(cid)
                try:
                    if not creator or creator.get('removed'):raise ValueError('创作者已从名单删除，请刷新')
                    if creator.get('source')=='seed':raise ValueError('演示资料不能用于真实联系')
                    if creator.get('stage') not in {None,'','new'}:raise ValueError('这位创作者已联系，请在私信档案继续跟进')
                    if contact_restriction(creator):raise ValueError(contact_restriction(creator))
                    channel=next((c for c in creator['channels'] if c['id']==item.get('channel')),None)
                    if not channel:raise ValueError('请选择与创作者平台对应的启用收件箱')
                    job=self.ap.outreach({'channel':channel['id'],'recipient':creator['handle'],'profile_url':creator.get('url'),'creator_id':cid,'request_key':request+':'+str(cid),'note':body.get('note') or ''})
                    result['queued'].append({'id':cid,'job':job['job'],'channel':channel['name'],'recipient':creator['handle']})
                except ValueError as error:result['failed'].append({'id':cid,'error':str(error)})
            saved[request]={'signature':signature,'result':result}
            tmp=file.with_suffix('.tmp');tmp.write_text(json.dumps(saved,ensure_ascii=False));tmp.replace(file)
            return result
    def record_sent(self,job):
        if job.get('status')!='sent' or not job.get('creator_id'):return
        conn=self.index.connect()
        try:self.index.set_stage(conn,int(job['creator_id']),'contacted',from_stage='new');conn.commit()
        finally:conn.close()
