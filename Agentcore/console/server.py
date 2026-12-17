#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kuplo 本地工作台。

Agent 通过 Playwright 使用用户允许的现有浏览器，跨网站读取与操作；
autopilot 负责无人值守的私信值班。
"""
from __future__ import annotations

# Every executable entrypoint acquires the same lease before initializing data.
if __name__ == '__main__':
    from launch import main as launch_service
    launch_service()
    raise SystemExit(0)

import argparse
import ipaddress
import base64
import hmac
import json
import os
import shutil
import subprocess
import sys
import threading
import traceback
import uuid
import urllib.request
import urllib.error
import webbrowser
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

CONSOLE = Path(__file__).resolve().parent
AGENTCORE = CONSOLE.parent
sys.path.insert(0, str(CONSOLE))
from app_home import prepare
PATHS = prepare(AGENTCORE)
PRODUCT, STATE = PATHS.product, PATHS.state
sys.path.insert(0, str(AGENTCORE / "lib"))
sys.path.insert(0, str(CONSOLE))

from creatorops import research, platforms as creator_platforms
from creatorops import engine as discovery_engine  # noqa: E402
from creatorops import index as discovery_index  # noqa: E402
from creatorops import outreach as discovery_outreach  # noqa: E402
from creatorops import config as workspace_config  # noqa: E402
from creatorops.providers.base import creator as creator_row, parse_count  # noqa: E402
from browser_workspace import BrowserWorkspace, public_url
from task_routing import plan_task
from duty_bot import DutyBot
from agent_chat import AgentChat  # noqa: E402
from conversation_state import BUSY
from onboarding import Onboarding
from conversation_archive import build_archive  # noqa: E402
from creator_actions import CreatorActions
from autopilot import Autopilot  # noqa: E402
from content import Content  # noqa: E402
from secrets_store import Secrets  # noqa: E402
import entitlements
from vault import default_vault, mask  # noqa: E402
STATIC = CONSOLE / "static"
DEV = os.environ.get("KUPLO_DEV") == "1"
DEV_BOOT = uuid.uuid4().hex[:8]
DSH = AGENTCORE / "runtime" / "node_modules" / ".bin" / "dsh"
os.environ.setdefault("CREATOROPS_BROWSER_STATE", str(STATE / "browser"))
BROWSER = BrowserWorkspace(PATHS.browser)

MEL = timezone(timedelta(hours=11))
LOCK = threading.Lock()



# ---------------------------------------------------------------- utilities

def load_env() -> None:
    # Only the Kuplo home. An install-tree .env or a parent process key must not
    # make a fresh workspace look configured.
    env_file = PATHS.home / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def now() -> datetime:
    return datetime.now(MEL)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def read_json(path: Path, fallback):
    try:
        return json.loads(path.read_text())
    except Exception:
        return fallback


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.chmod(0o600)
    tmp.replace(path)


CONTENT = Content(Path(os.environ.get('CREATOROPS_CONTENT') or (STATE / 'content')))
SECRETS = Secrets(STATE / 'secrets.json', vault=default_vault(PATHS.home, STATE / 'secrets.values.json'))


def write_workflow_auth():
    """Delegate local workflow access without exporting secrets to every shell."""
    path = STATE / '.workflow-auth.json'
    password = os.environ.get('CONSOLE_PASSWORD')
    if not password:
        path.unlink(missing_ok=True)
        os.environ.pop('CREATOROPS_CONSOLE_AUTH_FILE', None)
        return None
    write_json(path, {'url':os.environ['CREATOROPS_CONSOLE_URL'], 'password':password})
    os.environ['CREATOROPS_CONSOLE_AUTH_FILE'] = str(path)
    return path


def clear_workflow_auth():
    filename = os.environ.pop('CREATOROPS_CONSOLE_AUTH_FILE', None)
    if filename:
        Path(filename).unlink(missing_ok=True)


_VAULTS = {}
MODEL_SECRET = 'DEEPSEEK_API_KEY'


def key_vault():
    """Keychain in the installed app, a 0600 file under STATE otherwise."""
    fallback = STATE / 'keys.json'
    vault = _VAULTS.get(fallback)
    if vault is None:
        vault = _VAULTS[fallback] = default_vault(PATHS.home, fallback)
    return vault


def model_status() -> dict:
    saved = read_json(STATE / 'model.json', {})
    saved = saved if isinstance(saved, dict) else {}
    configured = bool(model_key())
    if configured:
        saved = read_json(STATE / 'model.json', {})  # re-read: a legacy key may just have migrated
    return {'configured': configured, 'preview': saved.get('preview') if configured else None,
            'updated': saved.get('updated') if configured else None, 'storage': key_vault().kind}


def model_key() -> str:
    """The only model credential Kuplo will use: the key saved in this home."""
    saved = read_json(STATE / 'model.json', {})
    if not isinstance(saved, dict) or not saved:
        return ''
    key = saved.get('key')
    if isinstance(key, str) and key.strip():
        # Earlier versions stored the key here in plain text; move it to the vault.
        with WORKFLOW_LOCK:
            key_vault().set(MODEL_SECRET, key.strip())
            write_json(STATE / 'model.json', {'preview': mask(key.strip()), 'updated': saved.get('updated') or datetime.now().isoformat(timespec='seconds')})
            (STATE / 'model.json').chmod(0o600)
    key = key_vault().get(MODEL_SECRET)
    if not isinstance(key, str):
        return ''
    key = key.strip()
    if not key or any(c.isspace() for c in key):
        return ''
    return key


def dsh_env() -> dict:
    home = Path(os.environ.get("DSH_HOME") or PATHS.harness)
    env = {"DSH_HOME": str(home), "DSH_AGENTS_HOME": str(home / "agents"),
           "CREATOROPS_CONSOLE_URL": os.environ.get("CREATOROPS_CONSOLE_URL", "http://127.0.0.1:5400"),
           "CREATOROPS_CONNECTIONS": str(STATE / "connections.json"),
           "CREATOROPS_BROWSER_STATE": str(PATHS.browser),
           "CREATOROPS_CONTENT": str(CONTENT.root), **SECRETS.env()}
    # Drop anything inherited. A fresh KUPLO_HOME has no model until the user saves one.
    env.pop('DEEPSEEK_API_KEY', None)
    key = model_key()
    if key:
        env['DEEPSEEK_API_KEY'] = key
    return env


AGENT_CHAT = AgentChat(STATE / 'agent-chats', PRODUCT, [str(DSH), '--profile', 'sdk'],
                      lambda: {**dsh_env(), 'CREATOROPS_HOME': os.environ['CREATOROPS_HOME'],
                               'CREATOROPS_CONNECTIONS': str(STATE / 'connections.json')})


def knowledge_text() -> str:
    out = []
    docs = sorted(CONTENT.knowledge.glob("*.md"))
    for f in docs:
        out.append(f"\n===== knowledge/{f.name} =====\n{f.read_text()[:4000]}")
    return "\n".join(out)[:14000]


def knowledge_corpus() -> str:
    """All knowledge documents for passage selection; bounded only as a safety net."""
    out = []
    for f in sorted(CONTENT.knowledge.glob("*.md")):
        out.append(f"\n===== knowledge/{f.name} =====\n{f.read_text()[:60000]}")
    return "\n".join(out)[:300000]


REMEMBERED_DOC = "用户确认的答复.md"


def remember_answer(item):
    """Append a person-confirmed answer so the same question needs no handoff next time."""
    path = CONTENT.knowledge / REMEMBERED_DOC
    with LOCK:
        text = path.read_text() if path.exists() else "# 用户确认的答复\n\n> 在「需要你处理」里确认回复时勾选「存进知识库」，会记在这里。可以直接修改或删除。\n"
        when = datetime.now().strftime("%Y-%m-%d")
        question = (item.get("question") or "").strip() or "（未写明问题）"
        text += f"\n## {question}\n{item.get('answer','').strip()}\n\n_来源：{item.get('channel') or ''} @{item.get('recipient') or ''}，{when}_\n"
        CONTENT.write("knowledge", REMEMBERED_DOC, text)
    # record_event takes LOCK itself; call it only after releasing it above.
    record_event({"event": "knowledge_remembered", "name": REMEMBERED_DOC, "note": question[:120]})


def library() -> dict:
    """The 知识库 page lists knowledge; the playbook lives on the 剧本 page."""
    return {"items": CONTENT.documents("knowledge")}


def record_event(event):
    with LOCK:
        with (STATE / "events.jsonl").open("a") as stream:
            stream.write(json.dumps({"at":iso(), **event}, ensure_ascii=False) + "\n")


def _autopilot_chat(prompt, title, session_key=None):
    return AGENT_CHAT.send({'text': prompt}, unattended=True, title=title, session_key=session_key)


def _chat_status(chat_id):
    return AGENT_CHAT.get(chat_id)['status']


def chat_busy(chat_id):
    try:
        return _chat_status(chat_id) in BUSY
    except ValueError:
        return False


def conversation_archive_snapshot(key):
    with AUTOPILOT.lock:
        conversation = AUTOPILOT.find_conversation(key)
        if not conversation:
            raise ValueError('私信档案不存在，请重新选择联系人。')
        # Snapshot before taking the chat lock; the scheduler starts chats while
        # holding its own lock, so keep the lock order consistent.
        conversation = AUTOPILOT._public_conversation(conversation)
        jobs = json.loads(json.dumps(list(AUTOPILOT.jobs.values())))
    records = []
    for chat in AGENT_CHAT.list():
        if chat.get('unattended'):
            try:
                records.append(AGENT_CHAT.get(chat['id']))
            except ValueError:
                continue
    return build_archive(conversation, jobs, records)


AUTOPILOT = Autopilot(STATE / 'autopilot', start_chat=_autopilot_chat, chat_status=_chat_status,
                      browser=BROWSER, record=record_event, stop_chat=AGENT_CHAT.stop,
                      identity_for=lambda channel,url: CONTENT.effective_identity(channel,url,AUTOPILOT.config['channels']),
                      knowledge_for=lambda: knowledge_corpus(), goal_for=lambda: CONTENT.goal().get('goal'),
                      remember=remember_answer, bot=DutyBot(CONTENT, model_key), direct_send=True, autostart=False)
CREATOR_ACTIONS = CreatorActions(STATE / 'creator-actions', index=discovery_index, autopilot=AUTOPILOT)
ONBOARDING = Onboarding(STATE / 'onboarding', browser=BROWSER, autopilot=AUTOPILOT, chat_lookup=AGENT_CHAT.get,
                        model_ready=lambda: bool(model_key()),
                        established=lambda: bool(AGENT_CHAT.list() or workspace_config.load().get('brand') or (STATE / 'workspace.json').exists()))
CONNECTION_FIELDS={
    "monid": ["MONID_API_KEY"],
    "tikhub": ["TIKHUB_API_KEY"],
    "apify": ["APIFY_TOKEN"], "modash": ["MODASH_API_KEY", "MODASH_API_URL"],
    "browser": ["CREATOROPS_BROWSER"],
}


# Local workflow state belongs to the product, not to a browser tab.
WORKFLOW_LOCK = threading.RLock()

def save_model(body):
    key = str(body.get('key') or '').strip()
    if not key:
        raise ValueError('请输入模型 API Key')
    if len(key) > 4096 or any(c.isspace() for c in key):
        raise ValueError('API Key 格式不正确')
    with WORKFLOW_LOCK:
        key_vault().set(MODEL_SECRET, key)
        write_json(STATE / 'model.json', {'preview': mask(key), 'updated': datetime.now().isoformat(timespec='seconds')})
        (STATE / 'model.json').chmod(0o600)
    return {'ok': True, 'configured': True, 'preview': mask(key)}


def test_model_connection(body):
    key = str(body.get('key') or '').strip() or dsh_env().get('DEEPSEEK_API_KEY')
    if not key:
        raise ValueError('请输入模型 API Key，或先保存配置')
    if len(key) > 4096 or any(c.isspace() for c in key):
        raise ValueError('API Key 格式不正确')
    request = urllib.request.Request('https://api.deepseek.com/models', headers={'Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            models = json.loads(response.read()).get('data')
        if not isinstance(models, list) or not models:
            raise ValueError('模型服务未返回可用模型，请检查账号权限')
        return {'ok':True, 'models':[m['id'] for m in models if isinstance(m,dict) and isinstance(m.get('id'),str)]}
    except urllib.error.HTTPError as exc:
        if exc.code in {401,403}:
            raise ValueError('API Key 无效或无访问权限，请检查后重试') from None
        raise ValueError('模型服务暂时不可用，请稍后重试（HTTP '+str(exc.code)+'）') from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ValueError('无法连接模型服务，请检查网络后重试') from None
    except (json.JSONDecodeError, AttributeError):
        raise ValueError('模型服务响应无法识别，请稍后重试') from None


def creator_profile(body):
    from creator_actions import platform_host
    url = public_url(str(body.get('url') or '').strip())
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split('/') if p]
    platform = platform_host(url)
    handle = ''
    if platform in {'instagram','x'} and len(parts) == 1 and parts[0].lower() not in {'direct','explore','reels','accounts','home','i','messages','search','login'}:
        handle = parts[0].lstrip('@')
    elif platform in {'tiktok','youtube'} and len(parts) == 1 and parts[0].startswith('@'):
        handle = parts[0][1:]
    elif platform in {'douyin','xiaohongshu'} and len(parts) >= 2 and parts[0] == 'user':
        handle = str(body.get('handle') or '').strip().lstrip('@')
        if not handle:
            raise ValueError('请补充这位创作者的账号名称')
    if not handle or len(handle)>100 or any(c.isspace() for c in handle):
        raise ValueError('请填写创作者个人主页网址，不能使用收件箱或内容页链接')
    return {'platform':platform, 'handle':handle, 'url':url, 'name':str(body.get('name') or '')[:100],
            'followers':None, 'source':'import', 'confidence':0.0}


def browser_send_can_retry(pending):
    if pending.get('state') != 'working' or not pending.get('id') or not pending.get('turn_id'):
        return False
    try:
        chat = AGENT_CHAT.get(pending['id'])
    except ValueError:
        return False
    return (chat.get('turn_id') == pending['turn_id']
            and chat['status'] in {'error', 'stopped'} and chat.get('prompt_dispatched') is False)


def browser_thread_snapshot(thread):
    pending = thread.get('sendTask') or {}
    return {**thread, 'send_retryable': pending.get('revision') == thread['revision'] and browser_send_can_retry(pending)}


def browser_bootstrap(*, browser=None):
    conversations = [browser_thread_snapshot(thread) for thread in BROWSER.threads()]
    browser = BROWSER.status() if browser is None else browser
    return {'mode':'live','transport':'browser','account':{'name':workspace_config.load().get('brand') or '浏览器工作环境','handle':'','stores':[]},
            'stats':{'sentToday':None,'blockedToday':None,'avgSeconds':None,'drafts':sum(bool(c.get('draft')) for c in conversations),
                     'handoff':len(browser_verifications(browser))},
            'conversations':conversations,'warning':None,'browser':browser}


def browser_verifications(browser):
    entries = [(item, True) for item in browser.get('parked_handoffs', [])]
    if browser['state'] == 'waiting_for_user':
        entries.insert(0, (browser, False))
    return [
        {'chat_id': item.get('handoff_chat'), 'task_id':item.get('handoff_task'), 'url':item.get('handoff_url'), 'reason': item.get('message'),
         'site': urlparse(item.get('handoff_url') or '').hostname or '',
         'kind': 'browser_verification', 'parked': parked, 'severity': 'normal' if parked else 'high'}
        for item, parked in entries
        if item.get('handoff_task') != 'manual-takeover'
        if not str(item.get('handoff_task') or '').startswith('conversation-review:')
    ]


def browser_handoff_chat_ids(browser=None):
    return {item['chat_id'] for item in browser_verifications(BROWSER.status() if browser is None else browser) if item['chat_id']}


def agent_chats_snapshot(*, browser=None, chats=None):
    waiting = browser_handoff_chat_ids(browser)
    return {'items': [{**chat, 'browser_handoff': chat['id'] in waiting} for chat in (AGENT_CHAT.list() if chats is None else chats)]}


def app_status():
    """Share successful reads within this request; isolate failed projections."""
    reads = {}
    def read(name, load):
        if name not in reads:
            reads[name] = load()
        return reads[name]
    browser = lambda: read('browser', BROWSER.status)
    chats = lambda: read('chats', AGENT_CHAT.list)
    result = {'errors': {}}
    for name, project in {'duty': lambda: AUTOPILOT.snapshot(browser=browser()),
                          'overview': lambda: browser_overview(browser=browser(), read_chats=chats),
                          'browser': browser, 'chats': lambda: agent_chats_snapshot(browser=browser(), chats=chats())}.items():
        try:
            result[name] = project()
        except Exception as exc:
            result['errors'][name] = str(exc)[:400]
    return result


def operator_chat(bot_id):
    ref, _, _ = AUTOPILOT.operator_context(bot_id)
    chat = AGENT_CHAT.bot_chat(ref)
    if not chat:
        return {'messages': [], 'status':'idle', 'bot_ref':ref}
    return {**chat, 'browser_handoff':chat['id'] in browser_handoff_chat_ids()}


def route_new_task(body):
    text = str(body.get('text') or '').strip()
    if not text or len(text) > 50000:
        raise ValueError('请输入消息，最多 50,000 字。')
    with AUTOPILOT.lock:
        channels = AUTOPILOT.config['channels']
        plan = plan_task(text, channels)
        targets = [{'ref':{k:c[k] for k in ('id','name','url')},
                    'label':c.get('bot_name') or c['name']} for c in plan.targets]
    if plan.question:
        selection = body.get('route_selection')
        if selection is None:
            return {'route_question':plan.question, 'options':targets}
        if selection == 'agent':
            return AGENT_CHAT.send(body)
        if (not isinstance(selection,list) or not selection or any(t not in targets for t in selection)
                or len({t['ref']['id'] for t in selection}) != len(selection)):
            raise ValueError('可用收件箱已变化，请重新选择')
        targets = selection
    elif body.get('route_selection') is not None:
        raise ValueError('分配范围已变化，请重新提交任务')
    if not targets:
        return AGENT_CHAT.send(body)

    def resolve(target):
        expected = target['ref']
        with AUTOPILOT.lock:
            ref, name, context = AUTOPILOT.operator_context(expected['id'])
            if (ref != expected or name != target['label']
                    or not any(c['id']==ref['id'] and c['enabled'] for c in AUTOPILOT.config['channels'])):
                raise ValueError('收件箱已变更或已停用')
            return ref, name, context

    if len(targets) == 1:
        ref, name, context = resolve(targets[0])
        return AGENT_CHAT.send(body,bot_ref=ref,title='私信 · '+name,context=context)
    return AGENT_CHAT.send(body,title='跨平台 · '+text[:36],delegation=(targets,resolve))


def send_operator_message(body):
    sid = body.get('id')
    if not sid and body.get('route_task') is True and 'bot_ref' not in body:
        return route_new_task(body)
    prior = AGENT_CHAT.bot_reference(sid) if sid else None
    ref = body.get('bot_ref', prior)
    if ref is None and prior is None:
        return AGENT_CHAT.send(body)
    if not isinstance(ref, dict) or (sid and prior != ref):
        raise ValueError('Bot 与对话不匹配')
    current, name, context = AUTOPILOT.operator_context(ref.get('id'))
    if current != ref:
        raise ValueError('收件箱已变更，请重新打开 Bot')
    return AGENT_CHAT.send(body, bot_ref=current, title='私信 · ' + name, context=context)


def agent_chat_snapshot(chat_id):
    chat = AGENT_CHAT.get(chat_id)
    reviews = []
    for row in chat.get('delegations', []):
        if row['status'] == 'running' and row.get('chat_id'):
            try:
                row['status'] = AGENT_CHAT.get(row['chat_id'])['status']
            except ValueError:
                row['status'] = 'error'
    if chat['status'] not in BUSY:
        for thread in BROWSER.threads():
            draft = thread.get('draft')
            send = thread.get('sendTask') or {}
            if not draft or (send.get('revision') == thread['revision'] and not browser_send_can_retry(send)):
                continue
            if chat_id in (draft.get('chat_id'), send.get('id')):
                reviews.append({'id': thread['id'], 'recipient': thread['handle']})
    return {**chat, 'review_drafts': reviews, 'browser_handoff': chat_id in browser_handoff_chat_ids()}


def duty_status():
    """Overview-page duty toggle: a view onto the autopilot."""
    snap = AUTOPILOT.snapshot()
    return {'on': bool(snap['config']['on']), 'mode': 'browser', 'status': snap['status'],
            'note': snap['note'], 'handled': snap['handled'], 'last': BROWSER.status().get('updated', 0)}


def normalize_event(event):
    return {**event, 'event': event.get('event') or event.get('type') or 'unknown',
            'note': event.get('note') or event.get('detail') or ''}


def verify_autopilot_send(body):
    with BROWSER.commands:
        job = AUTOPILOT.verify_send(body.get('job'), body.get('outcome'))
        CREATOR_ACTIONS.record_sent(job)
        expected = {'chat_id':None, 'task_id':'conversation-review:'+job['key']}
        current = BROWSER.status()
        if (current['state'] == 'waiting_for_user' and current.get('handoff_task') == expected['task_id']
                and not current.get('handoff_chat')):
            BROWSER.resume(expected=expected)
        record_event({'event':'autopilot_verified', 'recipient':job['recipient'], 'note':'网页核对：'+body['outcome']})
        return {'ok':True, 'job':job}


def debug_snapshot():
    """Debug mode: duty internals, browser state and the chats behind each run."""
    data = AUTOPILOT.debug_snapshot()
    with AGENT_CHAT.lock:
        data['agent_usage'] = AGENT_CHAT.duty_usage.copy()
    browser = BROWSER.status()
    data['browser'] = {k: browser.get(k) for k in ('state', 'mode', 'owner', 'message', 'background', 'handoff_task', 'handoff_url')}
    ids = {j.get(k) for j in data['jobs'] for k in ('worker', 'sender', 'scanner')} | {(data.get('run') or {}).get('chat_id')}
    chats = {}
    for cid in ids - {None, ''}:
        try:
            chat = AGENT_CHAT.get(cid)
        except ValueError:
            continue
        chats[cid] = {'title': chat.get('title'), 'status': chat.get('status'), 'updated': chat.get('updated')}
    data['chats'] = chats
    data['content'] = {'goal': bool(str(CONTENT.goal().get('goal') or '').strip()),
                       'knowledge_docs': len(list(CONTENT.knowledge.glob('*.md')))}
    return data


def monitor_jobs():
    return {'jobs': [{'conversation_id': 'autopilot:' + h['id'], 'archive_key': h['id'],
                      'recipient': h['recipient'], 'platform': h.get('site'),
                      'state': 'verify' if h['requires_check'] else 'review',
                      'result': {'text': h['reason']}} for h in AUTOPILOT.handoffs()]}


def browser_overview(*, browser=None, read_chats=None):
    inbox = browser_bootstrap(browser=browser)
    threads, browser = inbox['conversations'], inbox['browser']
    handoffs = browser_verifications(browser) + AUTOPILOT.handoffs()
    busy=AUTOPILOT.config['on'] or any(c.get('status') in BUSY for c in (read_chats or AGENT_CHAT.list)())
    return {'mode':'live','transport':'browser','account':inbox['account'],'browser':browser,
            'automation':'browser_agent','duty':{'on':busy,'mode':'browser','last':browser.get('updated',0)},
            'metrics':{'creators':len(threads),'messagesToday':None,'agentRepliesToday':None,
                       'needsHuman':len(handoffs),'processing':sum(c['status'] in {'new','draft_ready'} for c in threads),'waiting':sum(c['status']=='waiting' for c in threads)},
            'handoffs':handoffs,'activity':[]}


def open_handoff(body):
    kind=body.get('kind')
    if kind=='browser_verification':
        expected={'chat_id':body.get('chat_id'),'task_id':body.get('task_id')}
        with BROWSER.commands:
            matches=[h for h in browser_verifications(BROWSER.status())
                     if h['chat_id']==expected['chat_id'] and h['task_id']==expected['task_id']]
            if not matches:raise ValueError('这项网页交接已变化，请刷新待处理列表')
            release_browser_owner()
            browser=BROWSER.reopen_handoff(expected)
        return {'kind':kind,'browser':browser,'onboarding':str(expected['task_id'] or '').startswith('inbox-setup:')}
    if kind=='autopilot':
        with AUTOPILOT.lock:
            conversation=AUTOPILOT.find_conversation(body.get('id'))
            if not conversation or (conversation.get('status') != 'handoff' and not any(h['id'] == conversation['key'] for h in AUTOPILOT.handoffs())):raise ValueError('这段对话已不再等待人工处理，请刷新列表')
            url=conversation.get('url');key=conversation['key'];reason=conversation.get('handoff_reason') or '请处理这段私信，完成后交还助手'
        if not url:raise ValueError('这段对话还没有可打开的网页，请从私信档案核对联系人')
        with BROWSER.commands:
            release_browser_owner()
            expected={'chat_id':None,'task_id':'conversation-review:'+key}
            current=BROWSER.status()
            if current['state']=='waiting_for_user' and current.get('handoff_task')==expected['task_id'] and not current.get('handoff_chat'):
                browser=BROWSER.reopen_handoff(expected)
            else:
                browser=BROWSER.open_page_for_user(url,task_id=expected['task_id'],reason=reason)
        return {'kind':kind,'browser':browser}
    raise ValueError('未找到这项待处理操作，请刷新列表后重试')


def approve_autopilot_handoff(body):
    with AUTOPILOT.lock:
        conversation = AUTOPILOT.find_conversation(body.get('key', ''))
        if not conversation:
            raise ValueError('这段私信已不存在，请刷新列表')
        key = conversation['key']
    with BROWSER.commands:
        current = BROWSER.status()
        expected = {'chat_id': None, 'task_id': 'conversation-review:' + key}
        if current['state'] == 'waiting_for_user' and current.get('handoff_task') == expected['task_id'] and not current.get('handoff_chat'):
            BROWSER.resume(expected=expected)
    return AUTOPILOT.approve(key, body.get('text', ''), remember=bool(body.get('remember')), job_id=str(body.get('job') or '') or None)


def resolve_autopilot_handoff(key, status='active', *, note='', decision='resume', remember=False):
    with AUTOPILOT.lock:
        conversation=AUTOPILOT.find_conversation(key)
        if not conversation:raise ValueError('这段私信已不存在，请刷新列表')
        key=conversation['key']
    with BROWSER.commands:
        current=BROWSER.status()
        expected={'chat_id':None,'task_id':'conversation-review:'+key}
        if current['state']=='waiting_for_user' and current.get('handoff_task')==expected['task_id'] and not current.get('handoff_chat'):
            BROWSER.resume(expected=expected)
        return AUTOPILOT.resolve(key,status, note=note, decision=decision, remember=remember) if note or decision != 'resume' else AUTOPILOT.resolve(key,status)


def take_user_control():
    # Revoke permission before taking the browser command lock: a slow driver
    # must not prevent the user's stop request from being accepted.
    current = BROWSER.status()
    owner = current.get('owner')
    AUTOPILOT.set_on(False)
    if owner:
        with AUTOPILOT.lock:
            if owner not in AUTOPILOT.retired_scans:
                AUTOPILOT.retired_scans.append(owner)
            AUTOPILOT._persist()
        try:
            AGENT_CHAT.stop(owner)
        except ValueError:
            pass
    return BROWSER.update(state='waiting_for_user', owner=None, handoff_chat=None,
                          handoff_task='manual-takeover',
                          handoff_url=next((t.get('url') for t in current.get('tabs', []) if t.get('current')), None),
                          message='自动操作已停止，控制权已交给你；已提交的发送请在网页核对')


def start_task_browser(body):
    chat_id = body.get('chat_id')
    if not isinstance(chat_id, str) or not chat_id or AGENT_CHAT.get(chat_id)['status'] != 'running':
        raise ValueError('请在工作台发起网页任务')
    with BROWSER.commands:
        if not AUTOPILOT.browser_actor_allowed(chat_id):
            raise ValueError('这项自动任务已取消，不能继续打开浏览器')
        status = BROWSER.status()
        if status['state'] != 'disconnected' or status.get('mode') == 'existing' or status.get('disabled_by_user'):
            return status
        return BROWSER.connect({'mode': 'managed', 'browser': status.get('browser') or 'chrome',
                                'url': body.get('url'),
                                'background': True}, wait=True)


def browser_handoff(body):
    with BROWSER.commands:
        if not AUTOPILOT.browser_actor_allowed(body.get('chat_id')):
            raise ValueError('这项自动任务已取消，不能再创建网页交接')
        return BROWSER.handoff(body)


def browser_command(body):
    with BROWSER.commands:
        status = BROWSER.status()
        if status['state'] == 'waiting_for_user':
            raise ValueError('等待用户完成网页操作，请从原任务交还控制后继续')
        actor = body.get('chat_id')
        if not AUTOPILOT.browser_actor_allowed(actor):
            raise ValueError('这项自动任务已取消或结束，不能继续操作网页')
        if actor and any(item.get('handoff_chat') == actor for item in status.get('parked_handoffs', [])):
            raise ValueError('这项任务已暂存，请先在工作台恢复交接。')
        if actor:
            try:
                read_only = AGENT_CHAT.get(actor).get('browser_read_only')
            except ValueError:
                read_only = False
            if read_only and body.get('action') not in {'goto', 'tab-new', 'tab-select', 'tab-list', 'snapshot'}:
                raise ValueError('核对发送结果时只能查看网页')
            if AUTOPILOT.is_worker(actor):
                raise ValueError('工位不操作浏览器：只需用 duty-reply 提交决定')
        owner = status.get('owner')
        if owner and owner != actor:
            if chat_busy(owner):
                raise ValueError('浏览器正在执行另一个任务，请先完成或停止该任务')
            BROWSER.release_owner(owner)
        action, args = body.get('action'), body.get('args') or []
        AUTOPILOT.authorize_browser_action(actor, action, args)
        AUTOPILOT.browser_progress(actor, action, args)
        try:
            result = BROWSER.command(body)
        except Exception:
            AUTOPILOT.browser_progress(actor, action, args, failed=True)
            raise
        AUTOPILOT.browser_progress(actor, action, args, completed=True)
        AUTOPILOT.observe_send_result(actor, action, result)
        return result


def release_browser_owner():
    status = BROWSER.status()
    owner = status.get('owner')
    if owner and status['state'] in {'ready', 'disconnected'}:
        if chat_busy(owner):
            raise ValueError('浏览器正在处理另一项任务，任务结束后可以恢复交接。')
        BROWSER.release_owner(owner)


def resume_browser_task(body):
    if str(body.get('task_id') or '').startswith('conversation-review:') and not body.get('chat_id'):
        resolve_autopilot_handoff(body['task_id'].split(':',1)[1])
        return BROWSER.status()
    def dispatch(chat_id, operation_id, handoff_url):
        host = urlparse(handoff_url).hostname if handoff_url else None
        text = '我已交还浏览器控制。请重新读取页面，确认所需操作是否已完成，再继续原任务。'
        if host:
            text += f'请先在打开的标签页中找到 {host} 的原任务页面。'
        return send_operator_message({'id': chat_id, 'operation_id': operation_id, 'text': text})
    with BROWSER.commands:
        release_browser_owner()
        return BROWSER.resume(expected=body, dispatch=dispatch)


def browser_reply_task(body):
    thread=BROWSER.thread(body.get('id'))
    if body.get('action') in {'resolve','skip'}:return BROWSER.resolve(thread['id'])
    if body.get('action') not in {'send', 'verify'}:raise ValueError('请在助手里说明需要处理的网页任务')
    def preflight(*, allow_reopen=False):
        status = BROWSER.status()
        if status['state'] == 'waiting_for_user':
            raise ValueError('浏览器正在等待人工操作。交还控制并完成原任务后，可以再次确认发送。')
        can_reopen = (allow_reopen and status['state'] == 'disconnected'
                      and status.get('mode') != 'existing' and not status.get('disabled_by_user'))
        if status['state'] != 'ready' and not can_reopen:
            raise ValueError('浏览器尚未就绪，请先打开工作浏览器，再继续。')
        owner = status.get('owner')
        if owner and chat_busy(owner):
            raise ValueError('浏览器正在处理另一项任务。任务结束后，可以再次确认发送。')

    def dispatch(thread,text):
        prompt=('用户已在审核界面明确授权：使用 browser-workspace 的 Playwright 会话，在 '+thread['url']+
                ' 向 '+thread['handle']+' 发送以下逐字确认的正文：\n'+text+
                '\n发送前重新读取网页，核对对象和完整上下文。收件人不一致或页面状态不明时停止并说明原因。'+
                '当前已审核消息：'+json.dumps(thread['messages'],ensure_ascii=False)+
                '。通过 python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" 调用 browser 和 browser-thread。'
                '若确认是原收件人，但网页消息有变化（包括已发出的相同消息），不要发送。用 browser-thread 保存该收件人的最新可见会话，'
                '再告诉用户到「私信」查看最新消息和保留的草稿，一次重新确认。'
                '发送后重新读取网页，只有看到新增的逐字回复才用 browser-thread 保存完整可见会话。'
                '工具返回含该回复的会话记录即完成，直接报告结果；无需检查服务源码、文件或内部任务状态。')
        chat = AGENT_CHAT.send({'text': prompt})
        BROWSER.update(owner=chat['id'])
        return chat

    def verify(thread):
        pending = thread.get('sendTask') or {}
        if (body.get('revision') != thread['revision'] or pending.get('revision') != thread['revision']
                or pending.get('state') == 'confirmed'):
            raise ValueError('会话已更新，请查看最新网页记录。')
        original = pending.get('id')
        if original and chat_busy(original):
            return {'ok': True, 'status': 'working', 'agent_chat': original}
        preflight(allow_reopen=True)
        prompt = (
            f'只读核对私信发送结果。通过 browser-workspace 打开 {thread["url"]}，核实收件人 {thread["handle"]}。'
            '只读取页面，不填写、点击或发送。'
            '通过 python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py" 调用 browser 和 browser-thread。'
            f'发送前已审核的消息是 {json.dumps(thread["messages"], ensure_ascii=False)}。'
            f'需要核对的逐字发送正文是 {json.dumps(pending["text"], ensure_ascii=False)}。'
            '如果能明确看到在已审核记录后新增的同文发出消息，用 browser-thread 保存同一收件人完整可见会话。'
            '只有工具返回 sendTask.state 为 confirmed 时才报告发送已核对。'
            '如果只能看到旧消息或页面不完整，说明发送结果仍未确认，保留草稿。网站要求登录或验证时按正常浏览器流程交接。'
            '根据网页快照和工具返回直接报告。无需读取源码、会话文件或工作台内部状态。'
        )
        chat = AGENT_CHAT.send({'text': prompt}, browser_read_only=True)
        BROWSER.update(owner=chat['id'])
        return {'ok': True, 'status': 'working', 'agent_chat': chat['id']}

    with BROWSER.commands:
        if body.get('action') == 'verify':
            return verify(BROWSER.thread(thread['id']))
        outreach_review = outreach_origin(thread)
        return BROWSER.queue_send(body, dispatch, preflight=preflight, outreach_review=outreach_review,
                                  can_retry=browser_send_can_retry)


def setup_status():
    model = bool(model_key())
    cfg = workspace_config.load()
    channels = [c for c in AUTOPILOT.snapshot()['config']['channels'] if c.get('enabled', True) and c.get('url')]
    inbox = bool(channels) and ONBOARDING.state['scan'].get('state') == 'ready'
    labels = {'model': '模型密钥还没保存在这个 Kuplo 里', 'inbox': '还没有一份已登录、可读取的收件箱'}
    missing = []
    if not model:
        missing.append('model')
    if not inbox:
        missing.append('inbox')
    return {'model': model, 'brand': bool(cfg.get('brand') and cfg.get('offer')),
            'inbox': inbox, 'missing': [{'id': item, 'text': labels[item]} for item in missing],
            'mode': 'live', 'transport': 'browser'}


def workspace_state(patch=None, replace_discovery=False):
    with WORKFLOW_LOCK:
        path = STATE / 'workspace.json'
        saved = read_json(path, {})
        if patch is not None:
            for key in ('discovery', 'recent_chat', 'input', 'document_draft', 'template_draft'):
                if key not in patch:
                    continue
                value = patch[key]
                if key == 'discovery' and isinstance(value, dict):
                    current = saved.get(key) or {}
                    drafts = dict(current.get('drafts') or {})
                    stamps = dict(current.get('draftUpdated') or {})
                    for name, text in (value.get('drafts') or {}).items():
                        stamp = (value.get('draftUpdated') or {}).get(name, 0)
                        if name not in drafts or stamp >= stamps.get(name, 0):
                            drafts[name], stamps[name] = text, stamp
                    if not replace_discovery and current.get('taskId') and value.get('taskId') != current['taskId']:
                        value = current
                    value = {**value, 'drafts': drafts, 'draftUpdated': stamps}
                saved[key] = value
            write_json(path, saved)
        return saved


def outreach_reviews():
    with WORKFLOW_LOCK:
        path = STATE / 'outreach-review.json'
        items = read_json(path, {})
        if any(item['status'] == 'review' and item.get('browser_preparation') for item in items.values()):
            receipts = {
                review_id: receipt
                for thread in BROWSER.threads()
                for review_id, receipt in thread.get('confirmedOutreach', {}).items()
            }
            if reconcile_outreach_receipts(receipts):
                items = read_json(path, {})
        return {'items': list(items.values())}


def outreach_origin(thread):
    draft = thread.get('draft') or {}
    if not draft.get('chat_id'):
        return None

    def site(url):
        host = (urlparse(url).hostname or '').removeprefix('www.')
        return 'x.com' if host == 'twitter.com' else host

    for item in outreach_reviews()['items']:
        prepared = item.get('browser_preparation') or {}
        if (item['status'] == 'review' and prepared.get('chat_id') == draft['chat_id']
                and prepared.get('text') == draft['text'] and site(item['url']) == site(thread['url'])
                and item['handle'].lstrip('@').casefold() == thread['handle'].lstrip('@').casefold()):
            return {'id': item['id'], 'draft': draft}
    return None


def reconcile_outreach_receipts(receipts):
    if not receipts:
        return
    with WORKFLOW_LOCK:
        path = STATE / 'outreach-review.json'
        saved = read_json(path, {})
        updates = [(saved[rid], result) for rid, result in receipts.items()
                   if rid in saved and saved[rid]['status'] == 'review']
        if not updates:
            return
        with closing(discovery_index.connect()) as conn:
            for item, result in updates:
                discovery_index.set_stage(conn, item['creator_id'], 'contacted', from_stage='new')
                item.update(status='sent_browser', text=result['text'], updated=result['at'])
            conn.commit()
        write_json(path, saved)
        return True


def save_outreach_review(body):
    with WORKFLOW_LOCK:
        path = STATE / 'outreach-review.json'
        saved = read_json(path, {})
        ids = []
        for draft in body.get('drafts', []):
            text = str(draft.get('text') or '').strip()
            cid = draft.get('creator_id')
            if not text or not cid:
                continue
            with closing(discovery_index.connect()) as conn:
                people = discovery_index.get_creators(conn, [int(cid)])
            if not people:
                raise ValueError('创作者已不存在，请重新选择')
            person = people[0]
            existing = next((d for d in saved.values() if d['creator_id'] == int(cid) and d['status'] == 'review'), None)
            rid = existing['id'] if existing else 'review-' + uuid.uuid4().hex
            saved[rid] = {'id': rid, 'creator_id': int(cid), 'handle': person['handle'],
                          'platform': person['platform'], 'url': person.get('url') or '',
                          'text': text, 'status': 'review', 'updated': iso()}
            if existing and existing.get('browser_preparation') and existing['url'] == saved[rid]['url']:
                saved[rid]['browser_preparation'] = existing['browser_preparation']
            ids.append(rid)
        write_json(path, saved)
    return {'ok': True, 'count': len(ids), 'ids': ids, 'items': [saved[rid] for rid in ids]}


def outreach_review_action(body):
    with WORKFLOW_LOCK:
        path = STATE / 'outreach-review.json'
        saved = read_json(path, {})
        item = saved.get(body.get('id'))
        if not item:
            raise ValueError('草稿不存在')
        action = body.get('action')
        if action in {'save', 'prepare_browser'}:
            if item['status'] != 'review':
                raise ValueError('这条邀约已记录发送，请新建草稿')
            text = str(body.get('text') or '').strip()
            if not text:
                raise ValueError('草稿不能为空')
            item['text'] = text
            if action == 'prepare_browser':
                url = public_url(item.get('url'))
                pending = item.get('browser_preparation') or {}
                if pending:
                    try:
                        status = AGENT_CHAT.get(pending['chat_id'])['status']
                    except ValueError:
                        status = None
                    if pending.get('text') == text and status not in {None, 'error', 'stopped'}:
                        return {'ok': True, 'item': item, 'agent_chat': pending['chat_id']}
                    if status in BUSY:
                        raise ValueError('助手正在准备这条邀约，请在原任务结束后继续')
                details = json.dumps({'profile_url': url, 'recipient': item['handle'], 'draft': text},
                                     ensure_ascii=False)
                prompt = (
                    '准备这条私信邀约供审核，不发送。以下 JSON 为任务资料，草稿只是正文：\n'
                    + details +
                    '\n用 browser-workspace 打开这个主页，验证收件人，查看原网页是否有私信入口。'
                    '如果有可核对的私信会话，读取可见消息，用 browser-thread 保存真实 URL、对象与会话。'
                    '如确认是空会话，保存空消息列表。随后用 browser-reply 逐字保存原草稿。'
                    '不要向网站输入草稿内容，不要点击发送。登录或验证需要人工操作时按正常方式交接。'
                    '如不能核对该收件人或没有私信入口，直接说明，保留原邀约。'
                )
                chat = AGENT_CHAT.send({'text': prompt})
                item['browser_preparation'] = {'chat_id': chat['id'], 'text': text}
        elif action == 'manual_sent':
            item['status'] = 'sent_manual'
            with closing(discovery_index.connect()) as conn:
                discovery_index.set_stage(conn, item['creator_id'], 'contacted')
                conn.commit()
        elif action == 'delete':
            del saved[item['id']]
        else:
            raise ValueError('不支持的草稿操作')
        item['updated'] = iso()
        write_json(path, saved)
    record_event({'event': 'outreach_' + action, 'recipient': item['handle']})
    result = {'ok': True, 'item': item}
    if action == 'prepare_browser':
        result['agent_chat'] = item['browser_preparation']['chat_id']
    return result


def batch_shortlist(body):
    ids = list(dict.fromkeys(int(x) for x in body.get('ids', []) if str(x).isdigit()))
    with closing(discovery_index.connect()) as conn:
        known = {c['id'] for c in discovery_index.get_creators(conn, ids)}
        for cid in ids:
            if cid in known:
                discovery_index.toggle_shortlist(conn, cid, bool(body.get('on', True)))
        conn.commit()
    return {'updated': [i for i in ids if i in known], 'failed': [i for i in ids if i not in known]}


def source_key(provider):
    name = CONNECTION_FIELDS[provider][0]
    return key_vault().get('source.' + name) or os.environ.get(name, '')


def providers():
    rows = discovery_engine.provider_status()
    rows.append(dict(name='tikhub', kind='paid', explicit_only=True,
                     platforms=sorted({'tiktok', *research.tikhub.SEARCH})))
    for row in rows:
        name = row['name']
        if name in ('monid','apify','modash','tikhub'):
            row.update(available=bool(source_key(name)), explicit_only=True,
                       reason='使用个人密钥，按服务商规则计费')
    return {'providers': rows}


def submit_research(body):
    entitlements.require('creator_search')
    provider = body.get('provider','monid')
    if provider == 'kuplo':
        return research.submit(body,None)
    entitlements.require('byok')
    if provider not in ('tikhub','monid'):
        raise ValueError('不支持的搜索来源')
    return research.submit(body,source_key(provider))


def save_connection(body):
    provider=body.get("provider")
    if provider not in CONNECTION_FIELDS:
        raise ValueError("不支持的连接")
    with WORKFLOW_LOCK:
        file=STATE / "connections.json"
        values=read_json(file,{})
        key=CONNECTION_FIELDS[provider][0]
        value=str(body.get("values",{}).get(key,"")).strip()
        if provider=='browser':
            value='' if body.get("disconnect") else value
            values[key]=os.environ[key]=value
        else:
            if body.get("disconnect"):
                key_vault().delete('source.' + key)
            else:
                entitlements.require('byok')
                if not value or not value.isascii() or not value.isprintable() or ' ' in value or len(value)>4096:
                    raise ValueError("请填写有效的密钥")
                key_vault().set('source.' + key,value)
            # Clear legacy plaintext only for the source explicitly edited.
            for field in CONNECTION_FIELDS[provider]:
                values[field]=''
                os.environ.pop(field,None)
        write_json(file, values)
    record_event({"event":"connection_configured","provider":provider})
    return {"ok":True,"provider":provider}


def save_document(body: dict) -> dict:
    name = str(body.get("name", "")).strip()
    kind = body.get("kind", "knowledge")
    if kind not in {"knowledge", "playbook"} or not name or Path(name).name != name or ".." in name or "\\" in name:
        raise ValueError("请输入有效的文档名称")
    if not name.endswith(".md"):
        name += ".md"
    if body.get("delete"):
        CONTENT.delete(kind, name)
        return {"deleted": name}
    CONTENT.write(kind, name, body.get("content", ""))
    return doc(kind, name)


def resource_assistant(body: dict) -> dict:
    key = dsh_env().get("DEEPSEEK_API_KEY")
    if not key:
        raise ValueError("尚未配置模型服务，请在连接与设置的模型服务中填写 API Key")
    scope = body.get("scope", "library")
    system = "你是 Kuplo 的运营助手。用中文简明回答，每轮最多问两个关键问题，不捏造资料。"
    if scope == 'onboarding':
        system += "你是帮助新用户搭建品牌资料和值班剧本的值班长。每轮最多问两个关键问题，先了解品牌、产品或服务、目标受众与合作目标，再了解合作权益、限制和必须转交人工的情况。"
        system += "只整理用户明确提供或已有资料确认的事实，不编造价格、优惠、条款；不足处标记待补充。随着对话更新草稿，不自动保存、不发送私信。"
        system += '\n仅返回 JSON：{"message":"给用户的回复", "document":{"name":"品牌资料.md","content":"品牌知识 Markdown"}, "config":{"brand":"品牌名","offer":"已确认的权益"}, "playbook":{"goal":"目标","stages":["阶段"],"done":"完成条件","handoff":["必须人工处理的情况"]}}。未明确的 document/config/playbook 返回 null，不以空字段覆盖已有信息。'
        system += '\n现有剧本：' + json.dumps(CONTENT.goal(), ensure_ascii=False)
    else:
        if scope == "connections":
            system += "引导用户说明公司、品类、目标、城市、受众、人设、合作方式。资料足够后提出配置建议，不自动保存。"
        else:
            system += "帮助用户阅读、整理和起草知识文档。引用已有文档名称；新增事实须由用户提供。提出可编辑的文档草稿，不自动保存。"
        system += '\n返回 JSON：{"message":"回答", "document":null, "config":null}。文档建议格式 {"name":"标题.md","content":"Markdown"}；配置建议字段 brand,city,sender,offer,category,goals,persona,target_audience。'
    system += "\n已保存的配置：" + json.dumps(workspace_config.load(), ensure_ascii=False)
    system += "\n知识库：" + knowledge_text()
    messages = [{"role":"system", "content":system}]
    messages += [{"role":m["role"],"content":str(m["content"])} for m in body.get("messages", [])[-20:] if m.get("role") in {"user","assistant"}]
    request = urllib.request.Request("https://api.deepseek.com/chat/completions", data=json.dumps({"model":"deepseek-chat","messages":messages,"response_format":{"type":"json_object"}}).encode(), headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result=json.loads(response.read())
    except urllib.error.HTTPError as error:
        if error.code == 401:
            raise ValueError("模型凭证无效，请在连接与设置的模型服务中检查 API Key") from error
        raise
    return json.loads(result["choices"][0]["message"]["content"])


def doc(kind: str, name: str) -> dict:
    if "/" in name or ".." in name:
        raise ValueError("bad name")
    f = CONTENT._dir(kind) / name
    if not f.exists():
        raise FileNotFoundError(name)
    return {"name": name, "content": f.read_text(), "lines": len(f.read_text().splitlines())}

# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _local_host_ok(self):
        address, port = self.server.server_address[:2]
        if not ipaddress.ip_address(address).is_loopback:
            return True
        names = {'localhost', '127.0.0.1'}
        names.add(f'[{address}]' if ':' in address else address)
        allowed = {f'{name}:{port}' for name in names}
        if port == 80:
            allowed.update(names)
        hosts = self.headers.get_all('Host', [])
        return len(hosts) == 1 and hosts[0].lower() in allowed

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self) -> bool:
        password = os.environ.get("CONSOLE_PASSWORD", "")
        if not password:
            return True
        if self.path.split("?")[0] == "/api/health":
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(header[6:]).decode("utf-8")
        except Exception:
            return False
        _, _, given = decoded.partition(":")
        return hmac.compare_digest(given, password)

    def _unauthorized(self) -> None:
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Kuplo"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode())

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode() or "{}")

    def _dev_version(self):
        """Changing value for the dev reload script: static mtime plus process id."""
        stamp = 0
        for path in STATIC.rglob("*"):
            if path.is_file() and path.suffix in {".html", ".css", ".js", ".mjs"}:
                try:
                    stamp = max(stamp, path.stat().st_mtime_ns)
                except OSError:
                    pass
        return f"{os.getpid()}:{DEV_BOOT}:{stamp}"

    def _page(self, path):
        body = path.read_bytes()
        if DEV:
            marker = b"</body>"
            script = b'<script src="/static/dev-reload.js"></script>'
            body = body.replace(marker, script + marker, 1) if marker in body else body + script
        return self._send(200, body, "text/html; charset=utf-8")

    def _not_found(self, path):
        if path.startswith('/api/'):
            return self._json({'error':'not found'}, 404)
        return self._send(404, (STATIC / 'not-found.html').read_bytes(), 'text/html; charset=utf-8')

    def do_GET(self):
        if not self._local_host_ok():
            return self._json({'error': '请使用本机工作台地址'}, 403)
        if not self._auth_ok():
            return self._unauthorized()
        u = urlparse(self.path)
        q = parse_qs(u.query, keep_blank_values=True)
        try:
            # Keep the navigation shell alive. Frames and non-browser clients still
            # receive the original document, with its own scripts and lifecycle.
            app_pages = {'/', '/overview', '/rules', '/autopilot', '/bots', '/discovery',
                         '/static/web.html', '/static/index.html', '/static/rules.html',
                         '/static/autopilot.html', '/static/bots.html', '/static/discovery.html', '/static/workbench.html'}
            if (u.path in app_pages and self.headers.get('Sec-Fetch-Dest') == 'document'
                    and 'embed' not in q):
                return self._send(200, (STATIC / 'shell.html').read_bytes(), 'text/html; charset=utf-8')
            # Evaluate only the selected route, after request validation.
            routes = {
                '/api/browser': lambda: BROWSER.status(refresh=q.get('refresh', ['0'])[0]=='1'),
                '/api/browser/window': lambda: BROWSER.window_state(),
                '/api/status': lambda: app_status(),
                '/api/agent/chats': lambda: agent_chats_snapshot(),
                '/api/onboarding': lambda: ONBOARDING.snapshot(check_login=q.get('check_login',['0'])[0]=='1'),
                '/api/setup': lambda: setup_status(),
                '/api/workspace': lambda: workspace_state(),
                '/api/outreach/reviews': lambda: outreach_reviews(),
                '/api/agent/chat': lambda: operator_chat(q['bot'][0]) if 'bot' in q else agent_chat_snapshot(q.get('id', [''])[0]),
                '/api/autopilot': lambda: AUTOPILOT.snapshot(),
                '/api/autopilot/directory': lambda: AUTOPILOT.directory(),
                '/api/debug': lambda: debug_snapshot(),
                '/api/autopilot/conversation': lambda: conversation_archive_snapshot(q.get('key', [''])[0]),
                '/api/content': lambda: CONTENT.overview(),
                '/api/content/doc': lambda: CONTENT.read(q.get('kind', ['playbook'])[0], q.get('name', [''])[0]),
                '/api/secrets': lambda: SECRETS.list(),
                '/api/model': lambda: model_status(),
                '/api/monitor': lambda: monitor_jobs(),
                '/api/overview': lambda: browser_overview(),
                '/api/bootstrap': lambda: browser_bootstrap(),
                '/api/thread': lambda: browser_thread_snapshot(BROWSER.thread(q.get("id", [""])[0])),
                '/api/duty': lambda: duty_status(),
                '/api/library': lambda: library(),
                '/api/doc': lambda: doc(q.get("kind", ["playbook"])[0], q.get("name", [""])[0]),
                '/api/creators/contact-options': lambda: CREATOR_ACTIONS.options([int(i) for i in q.get('ids', [''])[0].split(',') if i.isdigit()]),
                '/api/providers': providers,
                '/api/entitlements': entitlements.current,
                '/api/health': lambda: {"ok": True, "mode": "live", "transport": "browser"},
            }
            if u.path in routes:
                return self._json(routes[u.path]())
            if u.path == "/api/dev/version":
                if not DEV:
                    return self._not_found(u.path)
                if not globals().get("_DEV_RELOAD_SEEN"):
                    globals()["_DEV_RELOAD_SEEN"] = True
                    print("[dev] 页面已连上自动刷新", flush=True)
                return self._json({"version": self._dev_version()})
            html_page = {'/debug': 'debug.html', '/dossier': 'dossier.html', '/rules': 'rules.html', '/autopilot': 'autopilot.html', '/bots': 'bots.html', '/discovery': 'discovery.html'}.get(u.path)
            if html_page:
                return self._page(STATIC / html_page)
            if u.path in {"/", "/overview"}:
                page = "index.html" if u.path == "/overview" or "embed" in q else "web.html"
                return self._page(STATIC / page)
            if u.path.startswith("/static/"):
                rel = u.path[len("/static/"):]
                f = (STATIC / rel).resolve()
                if not str(f).startswith(str(STATIC.resolve())) or not f.is_file():
                    return self._not_found(u.path)
                ctype = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2",
                         ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp"}.get(f.suffix, "application/octet-stream")
                return self._send(200, f.read_bytes(), ctype)
            if u.path == "/api/events":
                file=STATE / "events.jsonl"
                with LOCK:
                    events = [json.loads(line) for line in file.read_text().splitlines()][-200:] if file.exists() else []
                events.extend(BROWSER.send_events())
                events = [normalize_event(event) for event in events]
                events.sort(key=lambda event: datetime.fromisoformat(event['at']).timestamp(), reverse=True)
                return self._json({'items': events[:200]})
            if u.path == "/api/creators":
                with closing(discovery_index.connect()) as conn:
                    rows = discovery_index.query_creators(
                        conn,
                        q=q.get("q", [""])[0],
                        platform=q.get("platform", [""])[0],
                        min_followers=int(q.get("min", ["0"])[0] or 0),
                        max_followers=int(q.get("max", ["0"])[0] or 0),
                        has_email=q.get("email", [""])[0] == "1",
                        shortlisted=(q.get("shortlist", [""])[0] == "1") if q.get("shortlist") else None,
                        limit=-1 if q.get('export') else min(int(q.get('limit', ['50'])[0] or 50), 200),
                        offset=max(0, int(q.get('offset', ['0'])[0])),
                        ids=[int(i) for i in q.get('ids', [''])[0].split(',') if i.isdigit()] if 'ids' in q else None,
                    )
                    stats = discovery_index.stats(conn)
                return self._json({"creators": rows, "stats": stats})
            if u.path == "/api/creators/stats":
                with closing(discovery_index.connect()) as conn:
                    return self._json(discovery_index.stats(conn))
            if u.path == "/api/config":
                cfg = workspace_config.load()
                cfg["exists"] = workspace_config.exists()
                return self._json(cfg)
            return self._not_found(u.path)
        except Exception as exc:
            traceback.print_exc()
            return self._json({"error": str(exc)[:400]}, 500)

    def do_POST(self):
        if not self._local_host_ok():
            return self._json({'error': '请使用本机工作台地址'}, 403)
        if not self._auth_ok():
            return self._unauthorized()
        u = urlparse(self.path)
        try:
            if u.path.startswith('/api/'):
                origin = self.headers.get('Origin')
                if origin and (urlparse(origin).netloc != self.headers.get('Host') or urlparse(origin).scheme not in {'http', 'https'}):
                    return self._json({'error': '请从 Kuplo 工作台发起请求'}, 403)
                if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                    return self._json({'error': '需要 JSON 请求'}, 415)
            body = self._body()
            if not isinstance(body, dict):
                raise ValueError("需要 JSON 对象")
            # Evaluate only the selected route, after request validation.
            routes = {
                '/api/onboarding': lambda: ONBOARDING.update(body),
                '/api/onboarding/connect': lambda: ONBOARDING.connect(body),
                '/api/onboarding/inbox': lambda: ONBOARDING.start_inboxes(body),
                '/api/browser/take-control': lambda: take_user_control(),
                '/api/browser/connect': lambda: BROWSER.connect(body),
                '/api/browser/start': lambda: start_task_browser(body),
                '/api/browser/disconnect': lambda: BROWSER.disconnect(),
                '/api/browser/command': lambda: browser_command(body),
                '/api/handoffs/open': lambda: open_handoff(body),
                '/api/browser/handoff': lambda: browser_handoff(body),
                '/api/browser/park-handoff': lambda: BROWSER.park_handoff(body),
                '/api/browser/resume': lambda: resume_browser_task(body),
                '/api/autopilot': lambda: AUTOPILOT.configure(body),
                '/api/autopilot/toggle': lambda: AUTOPILOT.set_on(bool(body.get('on'))),
                '/api/autopilot/wake': lambda: AUTOPILOT.wake(body.get('channel'), '你手动让助手现在检查'),
                '/api/content/goal': lambda: CONTENT.save_goal(body),
                '/api/content/style': lambda: CONTENT.save_style(body),
                '/api/content/doc': lambda: CONTENT.write(body.get('kind', 'playbook'), body.get('name', ''), body.get('text', '')),
                '/api/content/doc/delete': lambda: CONTENT.delete(body.get('kind', 'playbook'), body.get('name', '')),
                '/api/content/reset': lambda: CONTENT.reset(),
                '/api/research': lambda: submit_research(body),
                '/api/research/status': lambda: research.status(body.get('id')),
                '/api/research/cancel': lambda: research.status(body.get('id'),cancel=True),
                '/api/secrets': lambda: SECRETS.set(body),
                '/api/secrets/delete': lambda: SECRETS.delete(body.get('name')),
                '/api/autopilot/dispatch': lambda: AUTOPILOT.dispatch(body),
                '/api/autopilot/outreach': lambda: AUTOPILOT.outreach(body),
                '/api/autopilot/reply': lambda: AUTOPILOT.reply(body),
                '/api/autopilot/classify': lambda: AUTOPILOT.classify_conversation(body.get('key', ''), body.get('conversation_type')),
                '/api/autopilot/resolve': lambda: resolve_autopilot_handoff(body.get('key', ''), body.get('status', 'active'), note=body.get('note', ''), decision=body.get('decision', 'resume'), remember=bool(body.get('remember'))),
                '/api/autopilot/approve': lambda: approve_autopilot_handoff(body),
                '/api/model/test': lambda: test_model_connection(body),
                '/api/model': lambda: save_model(body),
                '/api/workspace': lambda: workspace_state(body),
                '/api/outreach/review-action': lambda: outreach_review_action(body),
                '/api/creators/remove': lambda: CREATOR_ACTIONS.remove(body.get('ids'), restore=body.get('restore') is True),
                '/api/creators/contact': lambda: CREATOR_ACTIONS.contact(body),
                '/api/creators/shortlist-batch': lambda: batch_shortlist(body),
                '/api/connections': lambda: save_connection(body),
                '/api/assistant': lambda: resource_assistant(body),
                '/api/autopilot/verify-send': lambda: verify_autopilot_send(body),
                '/api/agent/chat': lambda: send_operator_message(body),
                '/api/agent/manage': lambda: AGENT_CHAT.manage(body),
                '/api/agent/stop': lambda: AGENT_CHAT.stop(body.get('id')),
                '/api/agent/answer': lambda: AGENT_CHAT.answer(body),
                '/api/action': lambda: browser_reply_task(body),
                '/api/outreach/inbox': lambda: save_outreach_review(body),
            }
            if u.path in routes:
                return self._json(routes[u.path]())
            if u.path == '/api/browser/present':
                return self._json(BROWSER.present_beside(body.get('bounds')))
            if u.path == '/api/browser/minimize':
                return self._json(BROWSER.minimize_window())
            if u.path == '/api/browser/open':
                return self._json(BROWSER.open_or_present(body.get('bounds')))
            if u.path == '/api/browser/background':
                with BROWSER.commands:
                    release_browser_owner()
                    return self._json(BROWSER.set_background(body.get('background')))
            if u.path == '/api/browser/reopen-handoff':
                with BROWSER.commands:
                    release_browser_owner()
                    return self._json(BROWSER.reopen_handoff(body))
            if u.path == '/api/autopilot/cancel-send':
                requested = AUTOPILOT.request_cancel_send(body.get('job'))
                if not requested.get('pending'):
                    return self._json(requested)
                with BROWSER.commands:
                    result = AUTOPILOT.cancel_send(body.get('job'))
                return self._json(result)
            if u.path == '/api/autopilot/sent':
                result = AUTOPILOT.sent(body)
                CREATOR_ACTIONS.record_sent(AUTOPILOT.jobs.get(body.get('job'), {}))
                return self._json(result)
            if u.path == '/api/autopilot/conversation':
                conv = AUTOPILOT.update_conversation(body)
                if body.get('chat_id'):
                    conv['chat_id'] = body['chat_id']
                return self._json(conv)
            if u.path == '/api/browser/thread':
                thread = BROWSER.record_thread(body)
                reconcile_outreach_receipts(thread.get('confirmedOutreach'))
                return self._json(thread)
            if u.path == '/api/browser/reply':
                if body.get('chat_id'):
                    AGENT_CHAT.get(body['chat_id'])
                return self._json(BROWSER.save_reply(body))
            if u.path == '/api/creators/profile':
                row = creator_profile(body)
                with closing(discovery_index.connect()) as conn:
                    cid = discovery_index.upsert_creator(conn, row)
                    conn.commit()
                return self._json({'ok':True, 'id':cid})
            if u.path == "/api/connections/test":
                provider = body.get("provider")
                required = CONNECTION_FIELDS.get(provider)
                if not required:
                    raise ValueError("未知连接")
                if not source_key(provider):
                    raise ValueError("连接配置尚未填写完整")
                if provider == "monid":
                    research.inspect_price(source_key("monid"),"accounts")
                    return self._json({"ok":True,"message":"已验证账号搜索报价，未购买数据"})
                if provider == "browser":
                    if os.environ.get("CREATOROPS_BROWSER") != "1" or not shutil.which("ego-browser"):
                        raise ValueError("请启用浏览器发现并安装 ego-browser")
                return self._json({"ok":True,"message":"配置完整；实际可用性将在首次检索时验证"})
            if u.path == "/api/doc":
                result=save_document(body)
                record_event({"event":"document_deleted" if body.get("delete") else "document_saved","name":body.get("name")})
                return self._json(result)
            if u.path == "/api/duty":
                AUTOPILOT.set_on(bool(body.get("on")))
                return self._json(duty_status())
            if u.path == "/api/discovery":
                brief = (body.get("brief") or "").strip()
                if not brief:
                    return self._json({"error": "brief required"}, 400)
                providers = body.get("providers") or None
                limit = int(body.get("limit") or 12)
                entitlements.require("creator_search")
                if providers and any(name in providers for name in ("modash","apify")):
                    entitlements.require("byok")
                result = discovery_engine.search(brief, limit=limit, providers=providers, store=True, source_key=source_key)
                previous = workspace_state().get('discovery', {})
                result['task_id'] = 'search-' + uuid.uuid4().hex
                workspace_state({'discovery': {**previous, 'taskId': result['task_id'], 'brief': brief, 'resultIds': [c['id'] for c in result['results']],
                                               'offset': 0, 'platform': '', 'query': '', 'filter': 'all', 'selected': [], 'selectedInfo': {}}}, replace_discovery=True)
                return self._json(result)
            if u.path == "/api/config":
                config = workspace_config.save(body)
                record_event({"event": "brand_config_saved", "name": config.get("brand", "")})
                return self._json(config)
            if u.path in {"/api/outreach", "/api/outreach/email"}:
                ids = [int(x) for x in (body.get("ids") or []) if str(x).isdigit()]
                if not ids:
                    return self._json({"error": "ids required"}, 400)
                with closing(discovery_index.connect()) as conn:
                    rows = discovery_index.get_creators(conn, ids)
                if u.path == "/api/outreach/email":
                    drafts = [discovery_outreach.email(r, brief=body.get("brief") or "", knowledge=knowledge_text()) for r in rows]
                else:
                    drafts = discovery_outreach.compose(
                        rows, brief=body.get("brief") or "", use_llm=bool(body.get("llm")),
                        knowledge=knowledge_text(),
                    )
                return self._json({"drafts": drafts})
            if u.path in {"/api/creators/import", "/api/browser/creators"}:
                rows = body.get("rows") or []
                if not isinstance(rows, list) or (not rows and u.path != '/api/browser/creators'):
                    return self._json({"error": "rows required"}, 400)
                imported_ids=[]
                imported = 0
                with closing(discovery_index.connect()) as conn:
                    for r in rows[:500]:
                        if not isinstance(r, dict):
                            continue
                        handle = str(r.get("handle") or "").strip().lstrip("@")
                        if not handle:
                            continue
                        platform = str(r.get("platform") or "instagram").strip().lower()
                        if u.path == '/api/browser/creators':
                            host=urlparse(public_url(r.get('url'))).hostname.removeprefix('www.')
                            platform=creator_platforms.platform_for_host(host)
                        followers = r.get("followers")
                        if isinstance(followers, str):
                            followers = parse_count(followers)
                        creator_id=discovery_index.upsert_creator(conn, creator_row(
                            handle, platform=platform, name=r.get("name") or "", bio=r.get("bio") or "",
                            url=r.get("url") or "", followers=followers, email=(r.get("email") or "").strip() or None,
                            location=r.get("location") or "", niche=r.get("niche") or "", language=None,
                            confidence=0.7, source="browser" if u.path == "/api/browser/creators" else "import",
                        ))
                        imported_ids.append(creator_id)
                        imported += 1
                    conn.commit()
                if u.path == '/api/browser/creators':
                    previous=workspace_state().get('discovery',{})
                    task_id=str(body.get('task_id') or ('browser-'+uuid.uuid4().hex))[:256]
                    prior=(previous.get('resultIds') or []) if previous.get('taskId')==task_id else []
                    ids=list(dict.fromkeys(prior+imported_ids))
                    workspace_state({'discovery':{**previous,'taskId':task_id,'resultIds':ids,'brief':str(body.get('brief') or previous.get('brief') or ''),
                                                  'query':'','filter':'all','platform':'','offset':0,'selected':[],'selectedInfo':{}}},replace_discovery=True)
                return self._json({"ok": True, "imported": imported, "ids":imported_ids})
            if u.path == "/api/creators/stage":
                cid = int(body.get("id") or 0)
                stage = (body.get("stage") or "").strip()
                if not cid or stage not in {"new", "contacted", "replied", "booked", "closed"}:
                    return self._json({"error": "id and valid stage required"}, 400)
                with closing(discovery_index.connect()) as conn:
                    discovery_index.set_stage(conn, cid, stage)
                    conn.commit()
                return self._json({"ok": True, "id": cid, "stage": stage})
            if u.path == "/api/creators/shortlist":
                cid = int(body.get("id") or 0)
                on = bool(body.get("on"))
                if not cid:
                    return self._json({"error": "id required"}, 400)
                with closing(discovery_index.connect()) as conn:
                    discovery_index.toggle_shortlist(conn, cid, on)
                    conn.commit()
                return self._json({"ok": True, "id": cid, "shortlisted": on})
            return self._not_found(u.path)
        except PermissionError as exc:
            return self._json({"error": str(exc)}, 403)
        except ValueError as exc:
            return self._json({'error': str(exc), 'fields': getattr(exc, 'fields', [])}, 422)
        except Exception as exc:
            traceback.print_exc()
            return self._json({"error": str(exc)[:400]}, 500)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="accepted for compatibility; live is the only mode")
    ap.add_argument("--port", type=int, default=int(os.environ.get("CONSOLE_PORT", "5400")))
    ap.add_argument("--host", default=os.environ.get("CONSOLE_HOST", "127.0.0.1"))
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()
    load_env()
    os.environ.update(read_json(STATE / "connections.json", {}))
    if args.host == 'localhost':
        args.host = '127.0.0.1'
    try:
        local_address = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        local_address = False
    if not local_address:
        ap.error('使用已登录浏览器的工作台只能监听本机地址，例如 127.0.0.1')
    BROWSER.status(refresh=True)
    desktop = os.environ.get('KUPLO_DESKTOP') == '1' and args.port == 0
    preferred = read_json(PATHS.home / 'desktop.json', {}).get('port', 0) if desktop else args.port
    if not isinstance(preferred, int) or not 0 <= preferred <= 65535:
        preferred = 0
    try:
        srv = ThreadingHTTPServer((args.host, preferred), Handler)
    except OSError as exc:
        if desktop:
            srv = ThreadingHTTPServer((args.host, 0), Handler)
        else:
            print(f"Port {args.port} is busy ({exc}). Try: --port {args.port + 1}", file=sys.stderr, flush=True)
            raise SystemExit(1)
    if desktop:
        write_json(PATHS.home / 'desktop.json', {'port': srv.server_port})
    url = f"http://{args.host}:{srv.server_port}/"
    os.environ["CREATOROPS_CONSOLE_URL"] = url.rstrip('/')
    write_workflow_auth()
    research.recover(source_key("monid"))
    ready_file = os.environ.get('KUPLO_READY_FILE')
    if ready_file:
        write_json(Path(ready_file), {'pid': os.getpid(), 'url': url})
    if AUTOPILOT.config['on']:
        AUTOPILOT._spawn()
    print(f"Kuplo\n  {url}\n  Ctrl-C to stop", flush=True)
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        AUTOPILOT.close()
        AGENT_CHAT.close()
        clear_workflow_auth()
        srv.server_close()
