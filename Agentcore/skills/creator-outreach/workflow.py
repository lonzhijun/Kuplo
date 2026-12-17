#!/usr/bin/env python3
"""Local workflow, browser and autopilot tools for the Kuplo agent."""
import argparse
import base64
import json
import os
from pathlib import Path
import urllib.request
from urllib.parse import urlparse

ROUTES={'research':'/api/research','research-status':'/api/research/status','research-cancel':'/api/research/cancel','brand':'/api/config','document':'/api/doc','shortlist':'/api/creators/shortlist-batch',
        'review':'/api/outreach/inbox','search':'/api/discovery','context':'/api/workspace',
        'creators':'/api/creators?export=1','reviews':'/api/outreach/reviews',
        'browser-status':'/api/browser','browser-start':'/api/browser/start','browser':'/api/browser/command',
        'browser-handoff':'/api/browser/handoff','browser-resume':'/api/browser/resume',
        'browser-thread':'/api/browser/thread','browser-reply':'/api/browser/reply','browser-creators':'/api/browser/creators',
        'duty-update':'/api/autopilot/conversation','duty-status':'/api/autopilot',
        'duty-dispatch':'/api/autopilot/dispatch','duty-reply':'/api/autopilot/reply','duty-sent':'/api/autopilot/sent',
        'content':'/api/content','content-goal':'/api/content/goal','content-style':'/api/content/style','content-doc':'/api/content/doc',
        'secret-set':'/api/secrets','secret-list':'/api/secrets'}


def run(action, data=None):
    base=os.environ.get('CREATOROPS_CONSOLE_URL','http://127.0.0.1:5400').rstrip('/')
    if urlparse(base).hostname not in {'127.0.0.1','localhost','::1'}:
        raise ValueError('工作流工具只连接本机 Kuplo')
    headers={'Content-Type':'application/json'}
    password=os.environ.get('CONSOLE_PASSWORD')
    auth_file=os.environ.get('CREATOROPS_CONSOLE_AUTH_FILE')
    if not password and auth_file:
        try:
            path=Path(auth_file)
            info=path.stat()
            if info.st_uid!=os.getuid() or info.st_mode & 0o077:
                raise ValueError('private capability required')
            auth=json.loads(path.read_text())
            if str(auth.get('url') or '').rstrip('/')!=base or not isinstance(auth.get('password'),str) or not auth['password']:
                raise ValueError('capability does not match this service')
            password=auth['password']
        except (OSError, ValueError, TypeError, AttributeError):
            raise ValueError('本地工具认证已失效，请重启 Kuplo 后重试；不要搜索或读取其他凭证文件') from None
    if password:
        headers['Authorization']='Basic '+base64.b64encode((':'+password).encode()).decode()
    if action in {'browser', 'browser-start', 'browser-reply'}:
        data={**(data or {}),'chat_id':os.environ.get('CREATOROPS_AGENT_CHAT_ID','')}
    if action=='browser-creators':data={**(data or {}),'task_id':os.environ.get('CREATOROPS_AGENT_TASK_ID') or (data or {}).get('task_id'), 'brief':os.environ.get('CREATOROPS_AGENT_TASK_BRIEF') or (data or {}).get('brief','')}
    if action=='browser-handoff':data={**(data or {}),'chat_id':os.environ.get('CREATOROPS_AGENT_CHAT_ID',''),'task_id':os.environ.get('CREATOROPS_AGENT_TASK_ID','')}
    if action=='review':data={**(data or {}),'review':True}
    if action in {'duty-update', 'duty-dispatch', 'duty-reply', 'duty-sent'}:data={**(data or {}),'chat_id':os.environ.get('CREATOROPS_AGENT_CHAT_ID','')}
    req=urllib.request.Request(base+ROUTES[action],data=None if data is None else json.dumps(data).encode(),headers=headers)
    # Human-paced typing of a long reply can take a few minutes.
    with urllib.request.urlopen(req,timeout=900) as response:return json.load(response)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--action',choices=ROUTES,required=True)
    parser.add_argument('--data',help='JSON object; omit for read-only actions')
    args=parser.parse_args()
    try:
        print(json.dumps(run(args.action,json.loads(args.data) if args.data else None),ensure_ascii=False))
    except urllib.error.HTTPError as error:
        print(json.dumps({'error':'本地工具认证已失效，请重启 Kuplo 后重试；不要搜索凭证文件'},ensure_ascii=False) if error.code==401 else error.read().decode());raise SystemExit(1)
    except ValueError as error:
        print(json.dumps({'error':str(error)},ensure_ascii=False));raise SystemExit(1)
