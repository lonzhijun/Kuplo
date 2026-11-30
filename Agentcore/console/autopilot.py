"""Autopilot: keep watch over any website's direct messages and work every
conversation toward its goal while the user is away.

Pipeline (one browser, many minds):

  watch   no model. Each channel's inbox is snapshotted; only a real change,
          or a follow-up coming due, wakes the duty lead.
  scan    the duty lead (one agent run holding the browser) opens every
          conversation that needs attention and dispatches it as a job with
          the visible transcript. It does not reply.
  think   4–6 desks run in parallel. Each correspondent has one stable chat,
          resumed with the current dossier, live transcript and business rules.
          Each desk retains the correspondent’s session.
  send    the same desk acquires the browser for its prepared reply, verifies
          the draft, submits and confirms the result inside working hours.

Memory per conversation lives in a compact dossier (summary, stage, facts).
The native runtime context can compact or rotate while the chat and dossier
identity remain stable. Every new desk turn includes the current dossier and
latest messages, so it can continue after a context handoff.
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from inbox_routing import room_type, BLOCKED_ROOM_TYPES, fair_jobs, bounded_messages
from conversation_identity import normalized_name, thread_refs, account_refs, conflicting_accounts, references, names, merge_records
from conversation_state import BUSY, reply_text, transcript_digest

DEFAULTS = {
    'on': False,
    'channels': [],            # [{id, name, url, enabled}]
    'goal': '',
    'audience': 'all',         # all | allowlist
    'allowlist': [],
    'workers': 4,              # parallel desks, 1–6
    'hours': {'enabled': False, 'start': '09:00', 'end': '23:00'},
    'pace': {'read_min': 25, 'read_max': 150, 'poll_min': 45, 'poll_max': 110},
    'followup': {'enabled': True, 'after_hours': 24, 'max': 2},
}
OPEN = {'queued', 'thinking', 'ready', 'sending'}
FOLLOWUP_SWEEP = 20 * 60
BROWSER_RUN_LIMIT = 3 * 60
SCAN_RUN_LIMIT = 3 * 60
WORKER_LIMIT = 8 * 60
SEND_BATCH = 1
HELPER = 'python3 "$CREATOROPS_PRODUCT/.dsh/skills/creator-outreach/workflow.py"'


def _merge(base, extra):
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(out.get(key), dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def _iso(ts=None):
    return datetime.fromtimestamp(ts or time.time()).astimezone().isoformat(timespec='seconds')


def _ts(value):
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return 0


def normalize_snapshot(text: str) -> str:
    """Remove element refs and recognizable metadata; preserve message content."""
    text = re.sub(r'\[(ref|cursor)=[^\]]*\]', '', text or '')
    text = re.sub(r'/url: \S+', '', text)
    clock = (r'(?:\d+\s*(?:[smhdw]|seconds?|minutes?|hours?|days?|weeks?)(?:\s+ago)?'
             r'|\d+\s*(?:秒|分钟|小时|天)前|刚刚|昨天)')
    # A time in message prose ("book in 2 days") is meaningful. Only
    # standalone metadata or the separated trailing inbox clock is noise.
    text = re.sub(r'(?im)^(\s*(?:-\s*)?(?:(?:generic|time|status):\s*)?)' + clock + r'\s*$',
                  r'\1#time', text)
    text = re.sub(r'(?im)(·\s*)' + clock + r'\s*(?=["\n]?$)', r'\1#time', text)
    text = re.sub(r'(?im)^(\s*-\s*(?:generic|status):\s*)\d+\s+unread(?: messages?)?\s*$',
                  r'\1#unread', text)
    return re.sub(r'\s+', ' ', text).strip()


class Autopilot:
    def __init__(self, root: Path, *, start_chat, chat_status, browser, record=lambda event: None, stop_chat=None, identity_for=None, knowledge_for=None, autostart=True):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.start_chat, self.chat_status, self.browser, self.record = start_chat, chat_status, browser, record
        self.identity_for = identity_for
        self.knowledge_for = knowledge_for
        self.stop_chat = stop_chat
        self.lock = threading.RLock()
        self.config = _merge(DEFAULTS, self._read('autopilot.json', {}))
        saved = self._read('autopilot-state.json', {})
        self.conversations = copy.deepcopy(saved.get('conversations', {}))   # dossiers, key = channel:recipient
        self.jobs = copy.deepcopy(saved.get('jobs', {}))
        self.activity = saved.get('activity', [])
        self.handled = saved.get('handled', 0)
        self.retired_scans = saved.get('retired_scans', [])
        self.run = saved.get('run')                           # browser run: {kind, chat_id, channel, jobs, started}
        for job in self.jobs.values():                        # a restart ends any in-flight thinking/sending
            if job['status'] == 'thinking':
                job.update(status='queued', worker=None)
            elif job['status'] == 'sending':
                self._unknown_send(job, '服务重启，发送结果需要你核对')
        self.run = None
        self._reconcile_dossiers()
        self.watch = {}
        self.last_desk_channel = None
        self.status, self.note = 'off', ''
        self.thread = None
        self.closed = threading.Event()
        if autostart and self.config['on']:
            self._spawn()

    # ---------- persistence ----------
    def _read(self, name, default):
        try:
            return json.loads((self.root / name).read_text())
        except (OSError, ValueError):
            return default

    def _write(self, name, data):
        path = self.root / name
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        tmp.replace(path)

    def _persist(self):
        with self.lock:
            done = sorted((j for j in self.jobs.values() if j['status'] not in OPEN and (j['status'] not in {'handoff','failed'} or j.get('handoff_resolved'))), key=lambda j: j['updated'], reverse=True)
            for job in done[150:]:
                self.jobs.pop(job['id'], None)
            self._write('autopilot-state.json', {'conversations': self.conversations, 'jobs': self.jobs,
                                                  'activity': self.activity[:200], 'handled': self.handled, 'run': self.run, 'retired_scans': self.retired_scans[-200:]})

    def log(self, kind, text, **extra):
        with self.lock:
            self.activity.insert(0, {'at': _iso(), 'kind': kind, 'text': text, **extra})
            del self.activity[200:]
            self._persist()
        self.record({'event': 'autopilot_' + kind, 'note': text, **extra})

    # ---------- snapshot for the desk view ----------
    @staticmethod
    def _browser_wait(browser):
        if browser.get('handoff_task') == 'manual-takeover':
            return 'paused', '浏览器由你接管，交还助手后继续值班'
        return 'blocked', (browser.get('message') or '请在原网页完成登录或验证') + '；处理后请点“交还助手”'

    def snapshot(self, *, browser=None):
        browser = self.browser.status() if browser is None else browser
        with self.lock:
            handoff = None
            status, note = self.status, self.note
            if browser.get('state') == 'waiting_for_user':
                manual = browser.get('handoff_task') == 'manual-takeover'
                handoff = {'kind':'browser_control' if manual else 'browser_verification',
                           'chat_id':browser.get('handoff_chat'), 'task_id':browser.get('handoff_task'),
                           'url':browser.get('handoff_url'), 'reason':browser.get('message')}
                if self.config['on']:
                    status, note = self._browser_wait(browser)
            elif self.config['on'] and browser.get('state') == 'ready' and status in {'off','paused','blocked'}:
                status, note = 'watching', '正在继续值班'
            jobs = sorted(self.jobs.values(), key=lambda j: j['created'])
            desks = []
            for slot in range(int(self.config['workers'])):
                job = next((j for j in jobs if j['status'] in {'thinking', 'ready', 'sending'} and j.get('desk') == slot), None)
                desks.append({'slot': slot, 'job': self._public_job(job) if job else None})
            convs = sorted((self._public_conversation(c) for c in self.conversations.values()), key=lambda c: c.get('updated', ''), reverse=True)
            run = copy.deepcopy(self.run)
            if run:
                run['jobs'] = [self._public_job(self.jobs[j]) for j in run.get('jobs', []) if j in self.jobs]
            return {
                'config': copy.deepcopy(self.config), 'status': status, 'note': note, 'in_hours': self.in_hours(),
                'browser_handoff': handoff,
                'handled': self.handled, 'lead': run, 'desks': desks,
                'queue': [self._public_job(j) for j in jobs if j['status'] in {'queued', 'ready', 'sending'}],
                'recent': [self._public_job(j) for j in sorted(jobs, key=lambda j: j['updated'], reverse=True) if j['status'] not in OPEN][:30],
                'counts': {s: sum(c.get('status') == s for c in convs) for s in ('active', 'achieved', 'handoff', 'paused', 'archived')},
                'conversations': convs[:300], 'activity': self.activity[:60],
            }

    def directory(self):
        """Complete, lightweight archive index; duty snapshots remain bounded."""
        fields = ('key', 'recipient', 'aliases', 'channel', 'url', 'summary',
                  'last_received', 'stage', 'status', 'updated', 'conversation_type', 'same_name')
        with self.lock:
            rows = sorted((self._public_conversation(c) for c in self.conversations.values()), key=lambda c: c.get('updated', ''), reverse=True)
            return {'conversations': [{**{field: copy.deepcopy(c[field]) for field in fields if field in c}, 'conversation_type': room_type(c)} for c in rows]}

    @staticmethod
    def _public_job(job):
        last_in = next((m.get('text') for m in reversed(job.get('messages') or []) if m.get('from') != 'me'), '')
        return {k: job.get(k) for k in ('id', 'key', 'channel', 'recipient', 'url', 'status', 'followup', 'reply', 'reason',
                                         'stage', 'worker', 'desk', 'created', 'updated', 'send_after', 'send_phase', 'blocker')} | {'last_in': (last_in or '')[:240]}

    # ---------- configuration ----------
    def configure(self, body):
        allowed = {'channels', 'goal', 'audience', 'allowlist', 'hours', 'pace', 'followup', 'workers'}
        with self.lock:
            update = {k: v for k, v in body.items() if k in allowed}
            if 'channels' in update:
                channels = []
                for ch in update['channels'] or []:
                    url = str(ch.get('url') or '').strip()
                    if not re.match(r'^https?://[^/\s]+', url):
                        raise ValueError('渠道需要完整的收件箱网址（http 或 https）')
                    channels.append({'id': ch.get('id') or 'ch-' + uuid.uuid4().hex[:8],
                                     'name': (str(ch.get('name') or '').strip() or url.split('/')[2])[:40],
                                     'url': url, 'enabled': ch.get('enabled', True) is not False})
                update['channels'] = channels
            if 'audience' in update and update['audience'] not in {'all', 'allowlist'}:
                raise ValueError('回复范围只能是全部或指定对象')
            if 'allowlist' in update:
                raw = update['allowlist']
                items = raw if isinstance(raw, list) else re.split(r'[\s,，]+', str(raw))
                update['allowlist'] = [x.strip().lstrip('@') for x in items if x.strip()]
            if 'workers' in update:
                update['workers'] = max(1, min(6, int(update['workers'])))
            self.config = _merge(self.config, update)
            self._write('autopilot.json', self.config)
            self._cancel_restricted()
            self._persist()
        return self.snapshot()

    def set_on(self, on: bool):
        with self.lock:
            if on and not [c for c in self.config['channels'] if c['enabled']]:
                raise ValueError('先添加至少一个要值班的私信收件箱')
            self.config['on'] = bool(on)
            self._write('autopilot.json', self.config)
        if on:
            self.watch = {}
            self.log('on', '开始自动值班')
            self._spawn()
        else:
            with self.lock:
                self._cancel_active()
                self._persist()
            self.status, self.note = 'off', ''
            self.log('off', '已停止自动值班')
        return self.snapshot()

    def wake(self, channel_id=None, reason='你让助手现在检查'):
        if self.browser.status().get('state') == 'waiting_for_user':
            raise ValueError('浏览器仍由你控制，请先交还助手，再检查收件箱')
        with self.lock:
            for ch in self.config['channels']:
                if ch['enabled'] and channel_id in (None, ch['id']):
                    self.watch.setdefault(ch['id'], {}).update(wake_at=time.time(), reason=reason)
        return self.snapshot()

    # ---------- calls from agent runs ----------
    def is_worker(self, chat_id):
        with self.lock:
            return any(j.get('worker') == chat_id and j['status'] == 'thinking' for j in self.jobs.values())

    def _key(self, channel, recipient):
        return f'{channel}:{normalized_name(recipient)}'

    def find_conversation(self, key):
        return self.conversations.get(key) or next((c for c in self.conversations.values() if key in c.get('merged_keys', [])), None)

    def _merge_dossier(self, target, source):
        merge_records(target, source)
        for job in self.jobs.values():
            if job.get('key') == source['key']:
                job['key'] = target['key']
        self.conversations.pop(source['key'], None)

    def _reconcile_dossiers(self):
        with self.lock:
            if not self._coalesce_dossiers():
                return
            backup = self.root / f'autopilot-state.before-identity-{time.time_ns()}.json'
            backup.write_text(json.dumps(self._read('autopilot-state.json', {}), ensure_ascii=False, indent=2))
            self._persist()

    def _coalesce_dossiers(self):
        changed = False
        ordered = sorted(self.conversations.values(), key=lambda c: c.get('created', ''))
        for c in ordered:
            if c['key'] not in self.conversations or not references(c):
                continue
            target = next((other for other in ordered if other['key'] in self.conversations and other is not c
                           and other.get('channel') == c.get('channel') and references(other) & references(c) and not conflicting_accounts(references(other), references(c))), None)
            if target and (target.get('created', ''), target['key']) < (c.get('created', ''), c['key']):
                keys = {target['key'], c['key']}
                # Do not disrupt legacy duplicate runs that are already in flight.
                if sum(j.get('key') in keys and j['status'] in OPEN for j in self.jobs.values()) > 1:
                    continue
                self._merge_dossier(target, c)
                changed = True
        return changed

    def _dossier(self, channel, recipient, url=None, *, conversation_id=None, account_id=None, archive_key=None, identity_reason=None):
        refs = thread_refs(url, conversation_id) | account_refs(url, account_id)
        candidates = [c for c in self.conversations.values() if c.get('channel') == channel]
        exact = [c for c in candidates if refs & references(c)]
        if any(conflicting_accounts(refs, references(c)) for c in exact):
            raise ValueError('账号标识与会话档案冲突，需要先核对身份')
        if len(exact) > 1:
            raise ValueError('存在多个相同会话档案，需要先核对正在运行的任务')
        conv = exact[0] if exact else None
        if archive_key:
            target = self.find_conversation(archive_key)
            if not target or target.get('channel') != channel:
                raise ValueError('关联档案不存在或属于其他渠道')
            if not str(identity_reason or '').strip():
                raise ValueError('上下文关联需要 identity_reason，说明网页和历史记录中的身份依据')
            if conflicting_accounts(refs, references(target)) or (refs and references(target) and not refs & references(target)) or (conv and conv is not target):
                raise ValueError('会话标识冲突，不能仅凭上下文合并；请保留独立档案并交由用户核对')
            sources = [c for c in candidates if c is not target and normalized_name(recipient) in names(c)]
            if len(sources) > 1:
                raise ValueError('同名档案不止一份，需要用户核对后再关联')
            if sources:
                source = sources[0]
                if conflicting_accounts(references(source), references(target)) or (references(source) and references(target) and not references(source) & references(target)):
                    raise ValueError('已有档案的会话标识冲突，需要用户核对')
                keys = {source['key'], target['key']}
                if sum(j.get('key') in keys and j['status'] in OPEN for j in self.jobs.values()) > 1:
                    raise ValueError('两个档案都有正在运行的任务，先核对任务再合并')
                backup = self.root / f'autopilot-state.before-identity-{time.time_ns()}.json'
                backup.write_text(json.dumps(self._read('autopilot-state.json', {}), ensure_ascii=False, indent=2))
                self._merge_dossier(target, source)
            conv = target
        if conv is None:
            same_name = [c for c in candidates if normalized_name(recipient) in names(c)
                         and not (refs and not references(c))
                         and not conflicting_accounts(refs, references(c))
                         and not (refs and references(c) and not refs & references(c))]
            if len(same_name) > 1:
                raise ValueError('同名联系人不止一位，请提供会话网址或明确的 archive_key')
            conv = same_name[0] if same_name else None
        if conv is None:
            key = self._key(channel, recipient)
            if key in self.conversations:
                self.conversations[key]['ambiguous_name'] = True
                key += '~' + uuid.uuid4().hex[:10]
            conv = {'key': key, 'channel': channel, 'recipient': recipient, 'status': 'active', 'followups': 0,
                    'summary': '', 'stage': '', 'facts': [], 'created': _iso()}
            if '~' in key:
                conv['ambiguous_name'] = True
            self.conversations[key] = conv
        if normalized_name(recipient) != normalized_name(conv['recipient']):
            aliases = conv.setdefault('aliases', [])
            if normalized_name(recipient) not in {normalized_name(a) for a in aliases}:
                aliases.append(recipient)
        if archive_key:
            match = {'alias':recipient, 'reason':str(identity_reason)[:1000]}
            if match not in conv.setdefault('identity_matches', []):
                conv['identity_matches'].append(match)
        if refs:
            conv['thread_refs'] = sorted(references(conv) | refs)
        if url:
            conv['url'] = url
        if conversation_id:
            conv['conversation_id'] = str(conversation_id)
        if account_id:
            conv['account_id'] = str(account_id)
        return conv

    def _reported_dossier(self, channel, recipient, body):
        conv = self._dossier(channel, recipient, body.get('url'), conversation_id=body.get('conversation_id'), account_id=body.get('account_id'),
                             archive_key=body.get('archive_key'), identity_reason=body.get('identity_reason'))
        self.record_room_type(conv, body)
        # Identity updates also survive early exits (unchanged input / already handled).
        self._persist()
        return conv

    def record_room_type(self, conv, observed):
        kind = observed.get('conversation_type')
        if conv.get('type_confirmed_by_user') and kind != 'group':
            return
        if kind in BLOCKED_ROOM_TYPES:
            # A later scanner cannot silently downgrade a known group to direct.
            if conv.get('conversation_type') != 'group':
                conv['conversation_type'] = kind
        elif kind == 'direct' and room_type(conv) not in BLOCKED_ROOM_TYPES:
            conv['conversation_type'] = 'direct'
        if 'conversation_type' not in conv:
            conv['conversation_type'] = room_type(conv)

    def classify_conversation(self, key, kind):
        """Explicit user correction, separate from automated scanner observations."""
        if kind not in {'direct', 'group'}:
            raise ValueError('请选择单聊或群聊')
        with self.lock:
            conv = self.find_conversation(key)
            if not conv:
                raise ValueError('档案不存在')
            was_blocked = room_type(conv) in BLOCKED_ROOM_TYPES
            conv.update(conversation_type=kind, type_confirmed_by_user=True)
            if was_blocked and kind == 'direct':
                for ch in self.config['channels']:
                    if ch['enabled'] and ch['name'] == conv['channel']:
                        self.watch.setdefault(ch['id'], {}).update(wake_at=time.time(), reason='已确认单聊，重新检查待处理消息')
            self._cancel_restricted()
            self._persist()
            return conv

    @staticmethod
    def _input_signature(messages):
        # Ignore display clocks and older exchanges that load while scrolling.
        # Anchor at our latest message and retain every incoming message after it,
        # including repetitions, so a genuinely new reply still invalidates drafts.
        start = max((i for i, m in enumerate(messages) if m['from'] == 'me'), default=0)
        return [(m['from'], m['text']) for m in messages[start:]]

    @classmethod
    def _input_fingerprint(cls, messages):
        return transcript_digest(cls._input_signature(messages))

    def dispatch(self, body):
        """The duty lead hands over one conversation that needs attention."""
        recipient = str(body.get('recipient') or '').strip().lstrip('@')
        messages = body.get('messages') or []
        if not recipient or not isinstance(messages, list) or not messages:
            raise ValueError('派单需要对方账号和可见消息')
        channel = str(body.get('channel') or '').strip() or self._channel_for(body.get('url'))
        with self.lock:
            actor = body.get('chat_id')
            run = self.run or {}
            if actor and (actor in self.retired_scans or (run.get('chat_id') == actor and run.get('yielding'))):
                return {'ok': True, 'ignored': True, 'reason': '扫描任务已结束'}
            conv = self._reported_dossier(channel, recipient, body)
            if room_type(conv) in BLOCKED_ROOM_TYPES:
                self._cancel_restricted()
                return {'ok': True, 'skipped': '群聊或疑似群聊仅归档，不自动回复'}
            if any(self._requires_check(j) for j in self._pending_handoffs(conv['key'])):
                return {'ok':True, 'skipped':'发送结果仍需核对，不创建新的回复任务'}
            if conv['status'] in {'handoff', 'paused'} and not body.get('force'):
                return {'ok': True, 'skipped': f'@{recipient} 正由你处理，值班不接手'}
            if not any(self.allowed(n) for n in [recipient, conv['recipient'], *conv.get('aliases', [])]):
                return {'ok': True, 'skipped': f'@{recipient} 不在回复范围内'}
            clean = bounded_messages(messages)
            if not clean:
                raise ValueError('派单需要有效的可见消息')
            if conv.get('cancelled_input') == self._input_fingerprint(clean):
                return {'ok':True, 'ignored':True, 'reason':'你已取消这条回复'}
            conv.pop('cancelled_input', None)
            existing = next((j for j in self.jobs.values() if j['key'] == conv['key'] and j['status'] in OPEN), None)
            if existing:
                if self._input_signature(existing['messages']) == self._input_signature(clean):
                    return {'ok': True, 'job': existing['id'], 'merged': True, 'ignored': True}
                if existing['status'] in {'queued', 'ready', 'thinking'}:
                    worker = existing.get('worker') if existing['status'] == 'thinking' else None
                    existing.update(messages=clean, status='queued', reply=None, worker=None, desk=None, send_phase=None, updated=_iso())
                    self._stop(worker)
                self._persist()
                return {'ok': True, 'job': existing['id'], 'merged': True}
            if not body.get('followup'):
                if conv.get('last_handled_input') == self._input_fingerprint(clean):
                    return {'ok': True, 'ignored': True}
                for previous in self.jobs.values():
                    if (previous['key'] == conv['key'] and previous['status'] in {'sent', 'skipped', 'achieved'} and not previous.get('group_policy_cancelled')
                            and self._input_signature(previous['messages']) == self._input_signature(clean)):
                        return {'ok': True, 'job': previous['id'], 'ignored': True}
            if actor and run.get('kind') == 'scan' and run.get('chat_id') == actor:
                if run.get('dispatches', 0) >= 3:
                    return {'ok': True, 'ignored': True, 'reason': '本轮已处理 3 位联系人，剩余留给下一轮'}
                run['dispatches'] = run.get('dispatches', 0) + 1
            job = {'id': 'job-' + uuid.uuid4().hex[:10], 'key': conv['key'], 'channel': channel, 'recipient': recipient,
                   'scanner': body.get('chat_id'),
                   'url': body.get('url') or conv.get('url'), 'messages': clean, 'followup': bool(body.get('followup')),
                   'status': 'queued', 'attempts': 0, 'created': _iso(), 'updated': _iso()}
            last_them = next((m['text'] for m in reversed(clean) if m['from'] == 'them'), None)
            if last_them:
                conv['last_received'], conv['last_in'] = last_them, _iso()
            self.jobs[job['id']] = job
            self._persist()
        self.log('dispatched', f'派给工位：@{recipient}', recipient=recipient, channel=channel, job=job['id'])
        return {'ok': True, 'job': job['id']}

    def allowed(self, recipient):
        if self.config['audience'] != 'allowlist':
            return True
        norm = lambda v: str(v).strip().lstrip('@').casefold()
        return norm(recipient) in {norm(a) for a in self.config['allowlist']}

    def outreach(self, body):
        """Start a conversation: a desk writes the opener, the sender finds the person and sends it."""
        recipient = str(body.get('recipient') or '').strip().lstrip('@')
        if not recipient:
            raise ValueError('要联系谁？请填写对方账号')
        channels = [c for c in self.config['channels'] if c['enabled']]
        choice = body.get('channel')
        if not choice and len(channels) > 1:
            raise ValueError('请选择要使用的收件箱')
        ch = next((c for c in channels if choice in {c['name'], c['id']}), None) if choice else (channels[0] if channels else None)
        if not ch:
            raise ValueError('所选收件箱不存在或未启用，请重新选择' if choice else '先添加要值班的收件箱')
        if not self.allowed(recipient):
            raise ValueError(f'@{recipient} 不在回复范围内，先在值班设置里加上')
        with self.lock:
            conv = self._reported_dossier(ch['name'], recipient, body)
            token = str(body.get('request_key') or '')[:160]
            if token and token in conv.get('outreach_requests', {}):
                return {'ok':True,'job':conv['outreach_requests'][token],'reused':True}
            if room_type(conv) in BLOCKED_ROOM_TYPES:
                raise ValueError('群聊或疑似群聊仅归档，不自动发起私信')
            if any(self._requires_check(j) for j in self._pending_handoffs(conv['key'])):
                raise ValueError('发送结果仍需核对，请先处理待核对的消息')
            if body.get('goal'):
                conv['goal'] = str(body['goal'])[:500]
            if any(j['key'] == conv['key'] and j['status'] in OPEN for j in self.jobs.values()):
                raise ValueError(f'@{recipient} 已经在处理中')
            job = {'id': 'job-' + uuid.uuid4().hex[:10], 'key': conv['key'], 'channel': ch['name'], 'recipient': recipient,
                   'url': body.get('url') or conv.get('url'), 'inbox': ch['url'], 'messages': [], 'kind': 'opener',
                   'profile_url': body.get('profile_url'), 'creator_id': body.get('creator_id'),
                   'note': str(body.get('note') or '')[:500], 'followup': False, 'status': 'queued', 'attempts': 0,
                   'created': _iso(), 'updated': _iso()}
            self.jobs[job['id']] = job
            if token:
                conv.setdefault('outreach_requests', {})[token] = job['id']
            self._persist()
        self.log('dispatched', f'主动联系 @{recipient}', recipient=recipient, channel=ch['name'], job=job['id'])
        return {'ok': True, 'job': job['id']}

    def reply(self, body):
        """A desk returns its decision for one job."""
        job = self.jobs.get(body.get('job') or '')
        if not job:
            raise ValueError('任务不存在')
        action = body.get('action')
        if action not in {'reply', 'handoff', 'achieved', 'skip'}:
            raise ValueError('action 只能是 reply / handoff / achieved / skip')
        text = reply_text(body.get('text'), empty_error='回复正文为空' if action == 'reply' else None)
        with self.lock:
            if job['status'] != 'thinking' or (body.get('chat_id') and job.get('worker') and body['chat_id'] != job['worker']):
                return {'ok': True, 'ignored': True, 'status': job['status']}
            if not self._eligible(job):
                return {'ok': True, 'ignored': True, 'status': job['status']}
            conv = self.conversations[job['key']]
            for field in ('summary', 'stage'):
                if body.get(field):
                    conv[field] = str(body[field])[:1500]
            if isinstance(body.get('facts'), list):
                conv['facts'] = [str(f)[:300] for f in body['facts']][:30]
            job.update(stage=conv.get('stage'), updated=_iso())
            if action == 'reply':
                pace = self.config['pace']
                job.update(status='ready', reply=text[:4000], achieved=bool(body.get('achieved')),
                           send_after=time.time() + random.uniform(pace['read_min'], pace['read_max']) * 0.5)
            elif action == 'handoff':
                reason = str(body.get('reason') or '需要你处理')[:500]
                job.update(status='handoff', reason=reason)
                conv.update(status='handoff', handoff_reason=reason)
            elif action == 'achieved':
                job.update(status='achieved', reason=str(body.get('reason') or '')[:500])
                conv['status'] = 'achieved'
            else:
                job.update(status='skipped', reason=str(body.get('reason') or '不需要回复')[:500])
            if action in {'skip', 'achieved'}:
                conv['last_handled_input'] = self._input_fingerprint(job['messages'])
            conv['updated'] = _iso()
            self._persist()
        if action == 'handoff':
            self.log('handoff', f'@{job["recipient"]} 需要你处理：{job["reason"]}', recipient=job['recipient'], channel=job['channel'], job=job['id'])
        elif action == 'achieved':
            self.log('achieved', f'@{job["recipient"]} 已达成目标', recipient=job['recipient'], channel=job['channel'], job=job['id'])
        return {'ok': True, 'status': job['status']}

    def browser_actor_allowed(self, actor):
        with self.lock:
            return not actor or actor not in self.retired_scans

    def request_cancel_send(self, job_id):
        """Revoke browser permission immediately, before waiting for an in-flight command."""
        actor = None
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError('待发回复不存在，请刷新')
            pending = job['status'] == 'sending'
            if not pending:
                return {**self.cancel_send(job_id), 'pending':False}
            if pending:
                run = self.run or {}
                actor = run.get('chat_id') if run.get('kind') == 'send' else job.get('sender')
                if actor and actor not in self.retired_scans:
                    self.retired_scans.append(actor)
                if run.get('kind') == 'send':
                    run['cancel_requested'] = True
                job['cancel_requested_at'] = _iso()
                self._persist()
        self._stop(actor)
        return {'ok':True, 'pending':True}

    def cancel_send(self, job_id):
        """Called under the browser command lock: retire a sender before later input."""
        actor = None
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError('待发回复不存在，请刷新')
            if job['status'] == 'cancelled':
                return {'ok':True, 'status':'cancelled', 'requires_check':False}
            if job['status'] == 'handoff' and job.get('cancel_requested_at'):
                return {'ok':True, 'status':'handoff', 'requires_check':True}
            if job['status'] not in {'queued', 'thinking', 'ready', 'sending'}:
                raise ValueError('这条回复已不在待发队列中，请核对当前状态')
            requires_check = False
            if job['status'] == 'thinking':
                actor = job.get('worker')
            run = self.run or {}
            if job['status'] == 'sending' and run.get('kind') == 'send' and job_id in run.get('jobs', []):
                actor = run.get('chat_id')
                if actor:
                    self.retired_scans.append(actor)
                self.run = None
                for jid in run['jobs']:
                    pending = self.jobs.get(jid)
                    if not pending or pending['status'] != 'sending':
                        continue
                    uncertain = jid == run.get('active_job') or pending.get('send_phase') not in {None, 'waiting'}
                    if uncertain:
                        self._unknown_send(pending, '发送任务已停止，消息可能已提交，请核对网页结果')
                        if jid == job_id:
                            requires_check = True
                    elif jid != job_id:
                        pending.update(status='ready', send_phase=None, sender=None, updated=_iso())
            elif job['status'] == 'sending':
                requires_check = True
                self._unknown_send(job, '已停止后续发送，请核对网页结果')
            if not requires_check:
                job.update(status='cancelled', reason='你取消了发送', send_phase=None, updated=_iso())
                conv = self.conversations[job['key']]
                conv['last_handled_input'] = self._input_fingerprint(job['messages'])
                conv['cancelled_input'] = conv['last_handled_input']
            job['cancel_requested_at'] = _iso()
            if actor and actor not in self.retired_scans:
                self.retired_scans.append(actor)
            self._persist()
        self._stop(actor)
        self.log('cancelled', f'已停止 @{job["recipient"]} 的发送任务', job=job_id)
        return {'ok':True, 'status':job['status'], 'requires_check':requires_check}

    def sent(self, body):
        """The sender reports one job: sent, or the conversation moved on (requeue)."""
        job = self.jobs.get(body.get('job') or '')
        if not job:
            raise ValueError('任务不存在')
        with self.lock:
            sender = (self.run or {}).get('chat_id')
            if job.get('cancel_requested_at') or job['status'] != 'sending' or (body.get('chat_id') and sender and body['chat_id'] != sender):
                return {'ok': True, 'ignored': True, 'status': job['status']}
            conv = self.conversations[job['key']]
            if (body.get('ok') is False or body.get('requeue')) and job.get('send_phase') in {'submitting','confirming'}:
                self._unknown_send(job)
                self._persist()
                return {'ok':True, 'status':'handoff', 'requires_check':True}
            if body.get('requeue'):
                if isinstance(body.get('messages'), list) and body['messages']:
                    job['messages'] = bounded_messages(body['messages'])
                job.update(status='queued', reply=None, worker=None, desk=None, updated=_iso())
                self._persist()
                return {'ok': True, 'status': 'queued'}
            if body.get('ok') is False and body.get('blocker') == 'contact_not_found':
                if job.get('send_phase') in {'submitting', 'confirming'}:
                    self._unknown_send(job)
                    self._persist()
                    return {'ok': True, 'status': 'handoff', 'requires_check': True}
                reason = '已有联系人中未找到此账号，尚未发送。请选择继续全局搜索、给助手捎句话调整账号，或暂不处理。'
                job.update(blocker='contact_not_found', send_phase='checking')
                self._unknown_send(job, reason)
                if sender and sender not in self.retired_scans:
                    self.retired_scans.append(sender)
                for jid in (self.run or {}).get('jobs', []):
                    other = self.jobs.get(jid)
                    if other and other['status'] == 'sending':
                        other.update(status='ready', send_phase=None, updated=_iso())
                self.run = None
                self._persist()
                self._stop(sender)
                return {'ok': True, 'status': 'handoff', 'blocker': 'contact_not_found'}
            if body.get('ok') is False:
                job['attempts'] = job.get('attempts', 0) + 1
                job.update(status='ready' if job['attempts'] < 2 else 'failed', reason=str(body.get('reason') or '发送失败')[:300], updated=_iso())
                if job['status'] == 'failed':
                    conv.update(status='handoff', handoff_reason='自动发送失败：' + job['reason'])
                self._persist()
                return {'ok': True, 'status': job['status']}
            job.update(status='sent', updated=_iso(), sent_at=_iso())
            run = self.run or {}
            remaining = [self.jobs[j] for j in run.get('jobs', []) if j in self.jobs and self.jobs[j]['status'] == 'sending']
            if remaining:
                run['active_job'] = remaining[0]['id']
                remaining[0]['send_phase'] = 'checking'
            conv.pop('cancelled_input', None)
            self._record_sent(conv, job['messages'], job['reply'])
            conv['updated'] = _iso()
            conv['followups'] = int(conv.get('followups', 0)) + 1 if job.get('followup') else 0
            if job.get('achieved'):
                conv['status'] = 'achieved'
            self.handled += 1
            self._persist()
        self.log('sent', f'已回复 @{job["recipient"]}', recipient=job['recipient'], channel=job['channel'], body=(job['reply'] or '')[:300], job=job['id'])
        return {'ok': True, 'status': 'sent'}

    def update_conversation(self, body):
        """Direct dossier edits (also used by older prompts as duty-update)."""
        recipient = str(body.get('recipient') or '').strip().lstrip('@')
        if not recipient:
            raise ValueError('缺少对方账号')
        channel = str(body.get('channel') or '').strip() or self._channel_for(body.get('url'))
        with self.lock:
            if not self.browser_actor_allowed(body.get('chat_id')):
                return {'ok': True, 'ignored': True}
            conv = self._reported_dossier(channel, recipient, body)
            for field in ('stage', 'summary', 'goal', 'note'):
                if body.get(field):
                    conv[field] = str(body[field])[:1500]
            if body.get('status') in {'active', 'achieved', 'handoff', 'paused'}:
                conv['status'] = body['status']
            if body.get('handoff_reason'):
                conv.update(status='handoff', handoff_reason=str(body['handoff_reason'])[:500])
            conv['updated'] = _iso()
            self._cancel_restricted()
            self._persist()
        if conv['status'] == 'handoff':
            self.log('handoff', f'@{recipient} 需要你处理：{conv.get("handoff_reason", "")}', recipient=recipient, channel=channel)
        return conv

    def resolve(self, key, status='active', *, note='', decision='resume'):
        if status not in {'active', 'achieved', 'paused'}:
            raise ValueError('无效的会话状态')
        if decision not in {'resume', 'note', 'defer', 'ignore', 'search_global'}:
            raise ValueError('无效的处理操作')
        note = str(note or '').strip()[:2000]
        if decision == 'note' and not note:
            raise ValueError('请填写要捎给助手的话')
        with self.lock:
            conv = self.find_conversation(key)
            if not conv:
                raise ValueError('会话不存在')
            pending = self._pending_handoffs(conv['key'])
            if any(self._requires_check(j) for j in pending):
                conv.update(status='handoff', handoff_reason='发送结果仍需核对；请先打开私信确认，避免重复发送')
                self._persist()
                return copy.deepcopy(conv)
            for job in pending:
                job['handoff_resolved'] = True
            conv['status'] = 'paused' if decision in {'defer', 'ignore'} else status
            conv['resolution'] = decision
            if note:
                conv['note'] = note
            conv.pop('handoff_reason', None)
            conv['updated'] = _iso()
            if conv['status'] == 'paused':
                for pending in list(self.jobs.values()):
                    if pending['key'] == conv['key'] and pending['status'] in OPEN:
                        self.cancel_send(pending['id'])
                conv['status'] = 'paused'
                conv.pop('handoff_reason', None)
            self._cancel_restricted()
            if conv['status'] == 'active':
                # Reopen a blocked decision, never replay a potentially submitted send.
                jobs = sorted((j for j in self.jobs.values() if j['key'] == conv['key']),
                              key=lambda j: j['updated'], reverse=True)
                latest = jobs[0] if jobs else None
                if latest and latest['status'] in {'handoff', 'skipped', 'failed', 'cancelled'}:
                    if latest.get('send_phase') in {'submitting', 'confirming'}:
                        conv.update(status='handoff', handoff_reason='发送结果仍需核对；请先打开私信确认，避免重复发送')
                    else:
                        latest.update(status='queued', worker=None, sender=None, desk=None,
                                      reply=None, attempts=0, updated=_iso())
                        latest.pop('cancel_requested_at', None)
                        latest.pop('handoff_resolved', None)
                        latest.pop('verified_outcome', None)
                        latest.pop('verified_at', None)
                        if decision == 'search_global':
                            latest['search_scope'] = 'global'
                        latest.pop('blocker', None)
                self.wake(reason='用户更新了这段会话的处理要求')
            self._persist()
            return copy.deepcopy(conv)

    @staticmethod
    def _requires_check(job):
        return bool(job.get('requires_check') or job.get('send_phase') in {'submitting', 'confirming'}
                    or any(text in (job.get('reason') or '') for text in ('结果未确认', '可能已提交', '结果需要你核对', '仍需核对')))

    def _pending_handoffs(self, key):
        return sorted((j for j in self.jobs.values() if j['key'] == key
                       and j['status'] in {'handoff', 'failed'} and not j.get('handoff_resolved')),
                      key=lambda j: (not self._requires_check(j), j.get('updated', '')))

    def _public_conversation(self, conversation):
        c = copy.deepcopy(conversation)
        c['conversation_type'] = room_type(c)
        c['same_name'] = sum(other.get('channel') == c.get('channel') and normalized_name(other.get('recipient','')) == normalized_name(c['recipient']) for other in self.conversations.values()) > 1
        pending = self._pending_handoffs(c['key'])
        if pending:
            c.update(status='handoff', handoff_reason=pending[0].get('reason') or c.get('handoff_reason'))
        elif c['conversation_type'] in BLOCKED_ROOM_TYPES:
            c['status'] = 'archived'
        return c

    def handoffs(self):
        with self.lock:
            items = []
            for original in self.conversations.values():
                c = self._public_conversation(original)
                if c.get('status') != 'handoff':
                    continue
                jobs = self._pending_handoffs(c['key'])
                checks = [self._public_job(j) for j in jobs if self._requires_check(j)]
                items.append({'id': c['key'], 'kind': 'autopilot', 'site': c.get('channel'), 'recipient': c['recipient'],
                              'reason': f'@{c["recipient"]}：' + (c.get('handoff_reason') or '需要你处理'),
                              'url': c.get('url'), 'requires_check': bool(checks), 'send_checks': checks,
                              'severity': 'high' if checks else 'normal',
                              'blocker': next((j.get('blocker') for j in jobs if j.get('blocker')), None)})
            return sorted(items, key=lambda item: not item['requires_check'])

    def verify_send(self, job_id, outcome):
        """Record an explicit human observation; never dispatch another send here."""
        if outcome not in {'sent', 'not_sent'}:
            raise ValueError('请核对网页后选择已发送或未发送')
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError('发送任务不存在')
            if job.get('verified_outcome') == outcome and job['status'] in {'sent','cancelled'} and job.get('handoff_resolved'):
                return copy.deepcopy(job)
            if job['status'] not in {'handoff','failed'} or not self._requires_check(job):
                raise ValueError('这项发送核对已变化，请刷新后重试')
            conv = self.conversations[job['key']]
            job.update(status='sent' if outcome == 'sent' else 'cancelled',
                       verified_outcome=outcome, verified_at=_iso(), handoff_resolved=True, requires_check=False,
                       send_phase=None if outcome == 'not_sent' else job.get('send_phase'), updated=_iso())
            if outcome == 'sent':
                job['sent_at'] = _iso()
                self._record_sent(conv, job.get('messages') or [], job.get('reply'))
                self.handled += 1
            conv.update(status='paused', updated=_iso())
            conv.pop('handoff_reason', None)
            self._persist()
        self.log('verified', '已核对网页：' + ('消息已发送' if outcome == 'sent' else '消息未发送') + '；会话保持暂停',
                 job=job_id, recipient=job['recipient'])
        return copy.deepcopy(job)

    def _record_sent(self, conv, messages, text):
        """Bookkeeping only, after the caller has authorized or verified a send."""
        conv['last_handled_input'] = self._input_fingerprint(messages)
        conv.update(last_out=_iso(), last_sent=text)

    def _eligible(self, job):
        conv = self.conversations.get(job['key'], {})
        return (not self._pending_handoffs(job['key']) and room_type(conv) not in BLOCKED_ROOM_TYPES and conv.get('status') not in {'paused', 'handoff'} and any(self.allowed(n) for n in [job['recipient'], conv.get('recipient'), *conv.get('aliases', [])])
                and any(ch['enabled'] and job['channel'] in {ch['id'], ch['name']}
                        for ch in self.config['channels']))

    def _stop(self, chat_id):
        if chat_id and self.stop_chat:
            try:
                self.stop_chat(chat_id)
            except ValueError:
                pass  # The chat may already have disappeared after a restart.

    def _unknown_send(self, job, reason='发送结果未确认，请核对网页后再处理'):
        job.update(status='handoff', reason=reason, requires_check=job.get('blocker') != 'contact_not_found', updated=_iso())
        self.conversations[job['key']].update(status='handoff', handoff_reason=reason)

    def _cancel_active(self):
        # Invalidate callbacks before asking the runtime to stop.
        run, self.run = self.run, None
        if run and run.get('chat_id'):
            self.retired_scans.append(run['chat_id'])
        workers = []
        for job in self.jobs.values():
            if job['status'] == 'thinking':
                workers.append(job.get('worker'))
                if job.get('worker') and job['worker'] not in self.retired_scans:
                    self.retired_scans.append(job['worker'])
                job.update(status='queued', worker=None, desk=None, updated=_iso())
            elif job['status'] == 'sending':
                self._unknown_send(job)
        for worker in workers:
            self._stop(worker)
        if run:
            self._stop(run.get('chat_id'))
            # Ownership is reclaimed by the next browser task after the chat
            # stops. Never take the browser command lock under self.lock.

    def _cancel_restricted(self):
        # A sender already holds the entire batch; cancel it if any remaining
        # item loses permission, since its outcome can no longer be assumed.
        if self.run and self.run['kind'] == 'send' and any(
                self.jobs[j]['status'] == 'sending' and not self._eligible(self.jobs[j])
                for j in self.run.get('jobs', []) if j in self.jobs):
            self._cancel_active()
        for job in self.jobs.values():
            if job['status'] in {'queued', 'ready', 'thinking'} and room_type(self.conversations.get(job['key'], {})) in BLOCKED_ROOM_TYPES:
                worker = job.get('worker')
                job.update(status='skipped', group_policy_cancelled=True, reason='群聊或疑似群聊仅归档', worker=None, desk=None, updated=_iso())
                self._stop(worker)
            elif job['status'] == 'thinking' and not self._eligible(job):
                worker = job.get('worker')
                job.update(status='queued', worker=None, desk=None, updated=_iso())
                self._stop(worker)

    # ---------- scheduling ----------
    def in_hours(self):
        h = self.config['hours']
        if not h.get('enabled'):
            return True
        now = datetime.now().strftime('%H:%M')
        start, end = h.get('start', '00:00'), h.get('end', '23:59')
        return start <= now <= end if start <= end else (now >= start or now <= end)

    def _channel_for(self, url):
        host = url.split('/')[2] if url and '//' in url else ''
        for ch in self.config['channels']:
            if host and ch['url'].split('/')[2] == host:
                return ch['name']
        return host or '网页'

    def _spawn(self):
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _loop(self):
        while self.config['on'] and not self.closed.is_set():
            try:
                self.tick()
            except Exception as error:
                self.status, self.note = 'error', str(error)[:300]
            self.closed.wait(2)

    def close(self):
        """Stop scheduling without changing the saved duty preference."""
        with self.lock:
            self.closed.set()
        if self.thread and self.thread is not threading.current_thread():
            self.thread.join(timeout=5)

    def _status_of(self, chat_id):
        try:
            return self.chat_status(chat_id)
        except ValueError:
            return 'missing'

    def tick(self):
        if self.closed.is_set() or not self.config['on']:
            return
        self._reconcile_dossiers()
        self._tick_desks()
        self._yield_scan_to_ready_reply()
        if self._browser_run_busy():
            return
        with self.lock:
            if self.closed.is_set() or not self.config['on']:
                return
            if not self.in_hours():
                self.status, self.note = 'sleeping', '不在值班时段，到点后自动继续'
                return
        if not self._browser_ready():
            return
        with self.lock:
            if self.closed.is_set() or not self.config['on']:
                return
            now = time.time()
            ready = [j for j in self.jobs.values() if j['status'] == 'ready' and self._eligible(j) and j.get('send_after', 0) <= now]
            if not ready and self._ready_jobs():
                self.status, self.note = 'waiting_to_send', '回复已准备好，等待阅读间隔结束'
                return
            if not ready:
                self.status, self.note = 'watching', '值班中'
        if ready:
            self._start_send(sorted(ready, key=lambda j: j['send_after'])[:SEND_BATCH])
            return
        self._tick_watch(now)

    # desks: parallel thinking, no browser
    def _tick_desks(self):
        with self.lock:
            for job in [j for j in self.jobs.values() if j['status'] == 'thinking']:
                state = self._status_of(job['worker'])
                timed_out = time.time() - _ts(job.get('started_at')) > WORKER_LIMIT
                if state in BUSY and not timed_out:
                    continue
                # Timed-out runtimes must not keep submitting old decisions.
                worker = job.get('worker')
                job['status'] = 'queued'
                self._stop(worker)
                # The desk ended without reporting a decision.
                job['attempts'] = job.get('attempts', 0) + 1
                if job['attempts'] < 2:
                    job.update(status='queued', worker=None, desk=None, updated=_iso())
                else:
                    job.update(status='handoff', reason='工位两次没有得出结论', updated=_iso())
                    self.conversations[job['key']].update(status='handoff', handoff_reason=job['reason'])
            busy_desks = {j.get('desk') for j in self.jobs.values() if j['status'] in {'thinking', 'ready', 'sending'}}
            free = [d for d in range(int(self.config['workers'])) if d not in busy_desks]
            queued = sorted((j for j in self.jobs.values() if j['status'] == 'queued' and self._eligible(j)), key=lambda j: j['created'])
            starts = list(zip(free, fair_jobs(queued, self.last_desk_channel)))
            self._persist()
        for desk, job in starts:
            with self.lock:
                if self.closed.is_set() or not self.config['on'] or job['status'] != 'queued' or not self._eligible(job):
                    continue
                self.last_desk_channel = job['channel']
                job.update(status='thinking', worker=None, desk=desk, started_at=_iso(), updated=_iso())
                try:
                    chat = self.start_chat(self.desk_prompt(job), title=f'{job["channel"]} · @{job["recipient"]}',
                                           session_key=job['key'])
                except Exception:
                    job.update(status='queued', worker=None, desk=None)
                    self._persist()
                    raise
                # A fast worker may already have reported a decision.
                job['worker'] = chat['id']
                self.retired_scans = [a for a in self.retired_scans if a != chat['id']]
                self._persist()

    def _ready_jobs(self):
        return [j for j in self.jobs.values() if j['status'] == 'ready' and self._eligible(j)]

    def _yield_scan_to_ready_reply(self):
        with self.lock:
            run = self.run
            if (not run or run['kind'] != 'scan' or run.get('yielding') or not self.stop_chat
                    or not self._ready_jobs() or not self.in_hours()):
                return
        # Never preempt a user's verification, and never take the browser command
        # lock under the scheduler lock. Reclaim it only after the runtime stops.
        browser = self.browser.status()
        if (browser['state'] == 'waiting_for_user'
                or any(h.get('handoff_chat') == run['chat_id'] for h in browser.get('parked_handoffs', []))
                or (browser.get('owner') and browser['owner'] != run['chat_id'])):
            return
        with self.lock:
            if self.run is not run or not self.config['on']:
                return
            run['yielding'] = True
            self.retired_scans.append(run['chat_id'])
            for ch in self.config['channels']:
                if ch['name'] == run.get('channel'):
                    self.watch.setdefault(ch['id'], {}).update(wake_at=time.time(), reason='继续未完成的收件箱巡视')
            self._persist()
        self._stop(run.get('chat_id'))

    # one browser: the duty lead scans, the sender types
    def _browser_run_busy(self):
        with self.lock:
            run = self.run
        if not run:
            return False
        state = self._status_of(run['chat_id'])
        browser_waiting = self.browser.status().get('state') == 'waiting_for_user'
        with self.lock:
            # A stop or configuration change may have retired this run while
            # chat_status was being read. It must not clear a newer run.
            if self.run is not run:
                return False
            if browser_waiting and state in BUSY:
                run.setdefault('human_wait_started', time.time())
                self.status, self.note = self._browser_wait(self.browser.status())
                return True
            if run.get('human_wait_started'):
                run['human_wait_seconds'] = run.get('human_wait_seconds', 0) + time.time() - run.pop('human_wait_started')
            elapsed = time.time() - run['started'] - run.get('human_wait_seconds', 0)
            if run.get('cancel_requested'):
                self.status, self.note = 'working', '正在停止发送并核对结果'
                return True
            if state in BUSY and elapsed < (SCAN_RUN_LIMIT if run['kind'] == 'scan' else BROWSER_RUN_LIMIT):
                self.status = 'working'
                if run['kind'] == 'scan':
                    self.note = '正在结束巡视，准备发送回复' if run.get('yielding') else '正在扫描收件箱'
                else:
                    phase = self.jobs.get(run.get('active_job'), {}).get('send_phase', 'checking')
                    self.note = self.SEND_PHASES.get(phase, '准备发送回复')
                return True
            finished, self.run = run, None
            if (state in BUSY or run['kind'] == 'send') and run.get('chat_id') and run['chat_id'] not in self.retired_scans:
                self.retired_scans.append(run['chat_id'])
            if run['kind'] == 'scan' and (state in BUSY or run.get('dispatches', 0) >= 3):
                if state in BUSY:
                    self.retired_scans.append(run['chat_id'])
                for ch in self.config['channels']:
                    if ch['name'] == run.get('channel'):
                        self.watch.setdefault(ch['id'], {}).update(wake_at=time.time()+10, reason='继续分批处理收件箱')
            for jid in finished.get('jobs', []):   # unconfirmed sends require human reconciliation
                job = self.jobs.get(jid)
                if job and job['status'] == 'sending':
                    if elapsed >= BROWSER_RUN_LIMIT and job.get('send_phase') == 'checking':
                        job['blocker'] = 'contact_lookup_timeout'
                        self._unknown_send(job, '查找联系人或核对会话超过 3 分钟，已停止，尚未提交消息。请调整联系人、选择全局搜索或暂不处理。')
                    else:
                        self._unknown_send(job)
            self._persist()
        if state in BUSY:
            self._stop(finished['chat_id'])
        try:
            self.browser.release_owner(finished['chat_id'])
        except Exception:
            pass
        return False

    def _browser_ready(self):
        browser = self.browser.status()
        if browser['state'] == 'waiting_for_user':
            self.status, self.note = self._browser_wait(browser)
            return False
        if browser['state'] == 'disconnected':
            if browser.get('mode') != 'existing' and not browser.get('disabled_by_user'):
                first = next((c for c in self.config['channels'] if c['enabled']), None)
                if not first or not first.get('url'):
                    self.status, self.note = 'blocked', '先添加收件箱，再打开工作浏览器'
                    return False
                try:
                    self.browser.connect({'mode': 'managed', 'browser': browser.get('browser') or 'chrome',
                                          'url': first['url'],
                                          'background': True}, wait=True)
                except Exception as error:
                    self.status, self.note = 'blocked', f'无法打开工作浏览器：{error}'
                    return False
                if self.browser.status().get('state') != 'ready':
                    self.status, self.note = 'blocked', self.browser.status().get('message') or '工作浏览器还没有打开收件箱'
                    return False
            else:
                self.status, self.note = 'blocked', '浏览器未连接'
            return False
        owner = browser.get('owner')
        if owner and self._status_of(owner) in BUSY:
            self.status, self.note = 'waiting', '浏览器正在执行你的任务，空闲后继续值班'
            return False
        if owner:  # a finished task still holds the browser; free it
            self.browser.release_owner(owner)
        return True

    def _tick_watch(self, now):
        with self.lock:
            if self._ready_jobs():
                return
        pace = self.config['pace']
        for ch in sorted((c for c in self.config['channels'] if c['enabled']), key=lambda c: self.watch.get(c['id'], {}).get('last_scan', 0)):
            if self.closed.is_set() or not self.config['on']:
                return
            w = self.watch.setdefault(ch['id'], {'next_poll': 0, 'last_sweep': now})
            if w.get('wake_at') and now >= w['wake_at']:
                reason = w.pop('reason', '收件箱有变化')
                w.pop('wake_at', None)
                w['last_sweep'] = now
                self._start_scan(ch, reason)
                return
            if now < w.get('next_poll', 0) or w.get('wake_at'):
                continue
            w['next_poll'] = now + random.uniform(pace['poll_min'], pace['poll_max'])
            digest = self._probe(ch)
            if digest is None:
                continue
            if w.get('candidates') == [] and not self._followups_due(ch):
                w['hash'] = digest
                continue
            if w.get('hash') is None:
                w['hash'] = digest
                w.update(wake_at=now + 3, reason='开始值班，先接手现有未回复的私信')
            elif digest != w['hash']:
                w['hash'] = digest
                w.update(wake_at=now + random.uniform(pace['read_min'], pace['read_max']) * 0.5, reason='收件箱有新消息')
                self.log('detected', f'{ch["name"]} 有新消息', channel=ch['name'])
            elif self.config['followup']['enabled'] and now - w.get('last_sweep', now) > FOLLOWUP_SWEEP and self._followups_due(ch):
                w.update(wake_at=now + random.uniform(10, 60), reason='有私信到了跟进时间')

    def _followups_due(self, ch):
        f = self.config['followup']
        limit = time.time() - float(f['after_hours']) * 3600
        for conv in self.conversations.values():
            if conv.get('channel') != ch['name'] or conv.get('status') != 'active' or room_type(conv) in BLOCKED_ROOM_TYPES or conv.get('cancelled_input'):
                continue
            if int(conv.get('followups', 0)) >= int(f['max']) or not conv.get('last_out'):
                continue
            if _ts(conv['last_out']) > _ts(conv.get('last_in')) and _ts(conv['last_out']) < limit:
                return True
        return False

    def _probe(self, ch):
        actor = 'autopilot-probe'
        try:
            self.browser.command({'action': 'goto', 'args': [ch['url']], 'chat_id': actor})
            # Prefer bounded list metadata. Group churn must not wake the model.
            from onboarding import SCAN_SCRIPT, scan_result
            try:
                page = scan_result(self.browser.command({'action': 'eval', 'args': [SCAN_SCRIPT], 'chat_id': actor}).get('output', ''))
            except (ValueError, TypeError):
                page = {}
            if page.get('kind') in {'inbox', 'empty'}:
                items = []
                inventory_changed = False
                with self.lock:
                    known = {ref: copy.deepcopy(c) for c in self.conversations.values() if c.get('channel') == ch['name'] for ref in references(c)}
                for item in page.get('items', [])[:100]:
                    existing = next((known[ref] for ref in references(item) if ref in known), {})
                    kind = room_type(item)
                    if kind != 'group':
                        if existing.get('type_confirmed_by_user') or room_type(existing) in BLOCKED_ROOM_TYPES:
                            kind = room_type(existing)
                    if kind in BLOCKED_ROOM_TYPES:
                        with self.lock:
                            if existing or references(item):
                                conv = self._dossier(ch['name'], item['recipient'], item.get('url'), conversation_id=item.get('conversation_id'))
                                self.record_room_type(conv, {**item, 'conversation_type':kind})
                                conv['inbox_preview'] = str(item.get('preview') or '')[:300]
                                inventory_changed = True
                        continue
                    items.append({k: item.get(k) for k in ('recipient', 'url', 'conversation_id', 'preview')})
                if inventory_changed:
                    with self.lock:
                        self._cancel_restricted()
                        self._persist()
                # Sort by stable identity; reordered rows and group traffic are noise.
                items.sort(key=lambda c: str(c.get('conversation_id') or c.get('url') or c.get('recipient')))
                self.watch.setdefault(ch['id'], {})['candidates'] = items
                out = json.dumps(items, ensure_ascii=False)
            else:
                # Generic sites keep the existing snapshot adapter when DOM inventory is unavailable.
                self.watch.setdefault(ch['id'], {}).pop('candidates', None)
                out = self.browser.command({'action': 'snapshot', 'chat_id': actor}).get('output', '')
        except Exception as error:
            self.note = f'{ch["name"]}：{error}'
            return None
        finally:
            try:
                self.browser.release_owner(actor)
            except Exception:
                pass
        if self.browser.status()['state'] == 'waiting_for_user':
            return None
        return hashlib.sha256(normalize_snapshot(out).encode()).hexdigest()

    def _start_scan(self, ch, reason):
        with self.lock:
            current = next((c for c in self.config['channels'] if c['id'] == ch['id'] and c['enabled']), None)
            if self.closed.is_set() or not self.config['on'] or not current or self.run or self._ready_jobs():
                return
            self.watch.setdefault(ch['id'], {})['last_scan'] = time.time()
            chat = self.start_chat(self.scan_prompt(current, reason), title=f'值班长 · {current["name"]} · {datetime.now().strftime("%H:%M")}')
            self.run = {'kind': 'scan', 'chat_id': chat['id'], 'channel': current['name'], 'reason': reason, 'jobs': [], 'started': time.time()}
            self._persist()
            self.status, self.note = 'working', reason
            self.log('scan', f'{current["name"]}：{reason}', chat_id=chat['id'])

    def _start_send(self, jobs):
        with self.lock:
            jobs = [j for j in jobs if j['status'] == 'ready' and self._eligible(j)]
            if jobs and jobs[0].get('worker') and self._status_of(jobs[0]['worker']) in BUSY:
                self._stop(jobs[0]['worker'])
                return
            if self.closed.is_set() or not self.config['on'] or not jobs:
                return
            for job in jobs:
                job.update(status='sending', send_phase='waiting', updated=_iso())
            jobs[0]['send_phase'] = 'checking'
            self.run = {'kind': 'send', 'chat_id': None, 'jobs': [j['id'] for j in jobs],
                        'active_job': jobs[0]['id'], 'started': time.time()}
            self._persist()
            try:
                chat = self.start_chat(self.send_prompt(jobs), title=f'{jobs[0]["channel"]} · @{jobs[0]["recipient"]}',
                                       session_key=jobs[0]['key'])
            except Exception:
                for job in jobs:
                    self._unknown_send(job)
                self.run = None
                self._persist()
                raise
            self.run['chat_id'] = chat['id']
            self.retired_scans = [a for a in self.retired_scans if a != chat['id']]
            for job in jobs:
                job['sender'] = chat['id']
            self._persist()
        self.status, self.note = 'working', f'正在发送 {len(jobs)} 条回复'

    def observe_send_result(self, actor, action, result):
        """Turn a visible empty contact search into an immediate user decision."""
        if action not in {'snapshot', 'fill', 'press', 'click', 'eval'}:
            return
        output = str(result.get('output') or '')
        if not re.search(r'未搜索到相关内容|未找到相关联系人|没有找到相关联系人|no results found', output, re.I):
            return
        with self.lock:
            run = self.run or {}
            if run.get('kind') != 'send' or run.get('chat_id') != actor:
                return
            job = self.jobs.get(run.get('active_job'))
            if not job or job['status'] != 'sending' or job.get('send_phase') != 'checking':
                return
        self.sent({'job': job['id'], 'chat_id': actor, 'ok': False, 'blocker': 'contact_not_found'})

    SEND_PHASES = {'waiting': '等待发送', 'checking': '核对会话', 'typing': '正在输入回复',
                   'ready_to_submit': '准备提交回复', 'submitting': '正在提交回复', 'confirming': '确认发送结果'}

    def browser_progress(self, actor, action, args=(), *, completed=False, failed=False):
        with self.lock:
            run = self.run
            if not actor or not run or run['kind'] != 'send' or run['chat_id'] != actor:
                return
            pending = [self.jobs[j] for j in run['jobs'] if j in self.jobs and self.jobs[j]['status'] == 'sending']
            if not pending:
                return
            job = next((j for j in pending if j['id'] == run.get('active_job')), pending[0])
            if action in {'fill', 'type-human'} and len(args) > 1:
                job = next((j for j in pending if j['reply'] == args[1]), job)
            elif action == 'goto' and args:
                job = next((j for j in pending if j.get('url') == args[0]), job)
            run['active_job'] = job['id']
            phase = None
            if failed:
                phase = 'checking'
            elif action in {'fill', 'type-human'} and len(args) > 1 and args[1] == job['reply']:
                phase = 'ready_to_submit' if completed else 'typing'
            elif ((action == 'press' and args == ['Enter']) or action == 'click') and job.get('send_phase') in {'ready_to_submit', 'submitting'}:
                phase = 'confirming' if completed else 'submitting'
            if phase:
                job['send_phase'] = phase
                self.note = self.SEND_PHASES[phase]
                self._persist()

    # ---------- prompts ----------
    def scan_prompt(self, ch, reason):
        f = self.config['followup']
        convs = [{k: c.get(k) for k in ('key', 'recipient', 'aliases', 'url', 'conversation_id', 'account_id', 'status', 'stage', 'summary', 'last_in')}
                 for c in sorted(self.conversations.values(), key=lambda c: c.get('updated', ''), reverse=True) if c.get('channel') == ch['name'] and room_type(c) not in BLOCKED_ROOM_TYPES][:30]
        followup = (f'；以及我们回过、对方超过 {f["after_hours"]} 小时没回、状态 active、跟进少于 {f["max"]} 次的会话（派单时带 "followup": true）'
                    if f['enabled'] else '')
        return (
            f'【自动值班 · 值班长】渠道：{ch["name"]}，收件箱 {ch["url"]}。唤醒原因：{reason}。\n'
            '用户不在电脑前。你是值班长：只负责找出需要处理的私信并派给工位，不要自己回复，不要向用户提问。\n'
            '只读取网页和调用派单工具；不要读取项目源码、调试工作台或研究调度实现。网页读取失败就说明并结束本轮。\n'
            '已在工位处理或排队发送的会话不要重复派单；只有对方确实新增消息时才更新。派完就结束，浏览器需要让给发送任务。\n'
            f'1. 用 browser-workspace 打开收件箱，找出需要处理的会话：最后一条来自对方、我们还没回复的{followup}。\n'
            '本轮最多处理 3 位联系人、最多巡视 3 分钟；优先新增私信，派完立即结束，其他收件箱轮流处理。\n'
            '群聊默认仅归档：先看会话类型、群标记或成员信息，不读取群历史，不派回复或跟进任务；不确定是单聊就先标 suspected_group。\n'
            '发现群聊时调用 duty-update 带 conversation_type=group；疑似群聊用 suspected_group，不要误认成普通联系人。\n'
            '2. 对需要处理的单聊：打开后先读最近 12 条，必要时最多 40 条，总计不超过 12000 字；上下文不足交人工，不无限向上翻。然后派单：\n'
            f'   {HELPER} --action duty-dispatch --data '
            "'{\"channel\":\"" + ch['name'] + "\",\"recipient\":\"<对方账号>\",\"url\":\"<会话网址>\",\"followup\":false,\"conversation_type\":\"<direct|group|suspected_group|unknown>\", "
            "\"messages\":[{\"from\":\"them|me\",\"text\":\"<原文>\",\"at\":\"<可见时间，没有就省略>\"}]}'\n"
            '   messages 按时间顺序，只写网页上真实可见的内容。\n'
            '   同一个联系人始终沿用同一个档案：先对照已知档案的会话网址和 aliases；昵称和账号可能不同，不要因此重复建档。\n'
            '   无法从网址提取会话 ID 的网站，可附 conversation_id（网页真实显示的稳定会话标识，不能填昵称或猜测）；也可附 account_id（真实账号 ID，不是昵称）。\n'
            '   缺少稳定标识时，结合历史摘要、账号资料和对话上下文确认身份，再附 archive_key（已有档案 key）与 identity_reason（具体依据）。\n'
            '   同名或话题相似不足以认定同一人；身份不确定或标识冲突时保留独立档案，通过 duty-update 标记 handoff 并说明身份待核对。\n'
            '3. 遇到登录、验证码或安全验证，用 browser-handoff 交给用户并结束。\n'
            f'本收件箱近期列表候选（只读摘要，仍需核对未回复状态）：{json.dumps(self.watch.get(ch["id"], {}).get("candidates", [])[:30], ensure_ascii=False)}\n'
            f'已知会话状态：{json.dumps([{k: str(v)[:240] if isinstance(v, str) else v for k,v in c.items()} for c in convs], ensure_ascii=False)}\n'
            f'正在处理或待发的会话：{json.dumps([{"recipient": j["recipient"], "status": j["status"], "last_seen": next((m["text"][:240] for m in reversed(j["messages"]) if m["from"] == "them"), "")} for j in self.jobs.values() if j["status"] in OPEN and j["channel"] == ch["name"]][:30], ensure_ascii=False)}\n'
            '派完就结束，用一句话说明派了几单。没有需要处理的，只回答「本轮无新消息」。'
        )

    def desk_prompt(self, job):
        conv = self.conversations.get(job['key'], {})
        dossier = {k: conv.get(k) for k in ('key', 'recipient', 'aliases', 'summary', 'stage', 'facts', 'followups', 'last_sent', 'goal', 'note')}
        dossier['merged_memories'] = [{k:r.get(k) for k in ('summary','stage','goal','note','facts') if r.get(k)} for r in conv.get('merged_records', [])]
        knowledge = str(self.knowledge_for() or '').strip() if self.knowledge_for else ''
        knowledge_block = ('已保存的知识库（回复只能使用这里写明的事实；没写到的价格、规则和承诺要交给用户，不要编造）：\n'
                           + knowledge[:6000] + '\n') if knowledge else '知识库里还没有已保存的资料。缺少事实时交给用户，不要编造。\n'
        return (
            f'【自动值班 · 工位】任务 {job["id"]}：{job["channel"]} 上 @{job["recipient"]} 的私信。\n'
            + knowledge_block
            + (f'本平台身份与回复语言（优先于剧本中的共用默认值，不得混用其他平台身份）：{json.dumps(self.identity_for(job["channel"],job.get("url","")),ensure_ascii=False)}\n' if self.identity_for else '')
            +
            '这是该私信的下一轮任务。只处理本轮任务编号；历史任务的工具参数已过期。以本轮最新消息、档案和剧本为准。\n'
            '用户不在电脑前。你负责想清楚这一条怎么回：不要操作浏览器，不要向用户提问。\n'
            f'{"这段对话的单独目标：" + conv["goal"] + chr(10) if conv.get("goal") else ""}'
            f'{"这是一次跟进：对方一直没回，发一条自然、简短、换个角度的跟进。" if job.get("followup") else ""}'
            f'{"这是主动联系：对方还没和我们聊过。按 playbook（interest.md 和知识库里的邀约模板）写第一条自然的邀约消息，让对方容易回复。" + ("补充要求：" + job["note"] if job.get("note") else "") if job.get("kind") == "opener" else ""}\n'
            '1. 读 $CREATOROPS_CONTENT/playbook/ 下的全部文件：00-autopilot.md（值班手册）、01-goal.md（目标与阶段）、'
            '02-turing.md（说话风格）和其余场景剧本；需要事实时读 $CREATOROPS_CONTENT/knowledge/ 里的相关文档。只用读到的事实。\n'
            f'2. 对话档案（之前的记忆）：{json.dumps(dossier, ensure_ascii=False)}\n'
            f'3. 网页上最新的消息（them=对方，me=我们）：{json.dumps(job["messages"], ensure_ascii=False)}\n'
            '4. 做出决定并提交（只提交一次）：\n'
            f'   {HELPER} --action duty-reply --data '
            "'{\"job\":\"" + job['id'] + "\",\"action\":\"reply|handoff|achieved|skip\",\"text\":\"<要发出的正文>\","
            "\"stage\":\"<对话现在走到哪一步>\",\"summary\":\"<更新后的整段对话概括，3 句以内>\","
            "\"facts\":[\"<对方已确认的关键事实>\"],\"reason\":\"<handoff/skip 的原因>\",\"achieved\":false}'\n"
            '   reply：直接给出要发的正文（按 02-turing.md 写得像人）；回复后目标就达成时带 "achieved": true。\n'
            '   handoff：playbook 要求交人工或缺关键事实时，写清原因，不给正文。\n'
            '   achieved：目标已达成且不需要再回。skip：不需要回复（例如对方只是表情且无需回应）。\n'
            '提交后用一句话说明你的决定，然后结束。'
        )

    def send_prompt(self, jobs):
        items = [{'job': j['id'], 'channel': j['channel'], 'recipient': j['recipient'], 'url': j.get('url'), 'inbox': j.get('inbox'), 'profile_url':j.get('profile_url'), 'search_scope':j.get('search_scope', 'contacts'), 'text': j['reply'],
                  'last_seen': next((m['text'] for m in reversed(j['messages']) if m['from'] == 'them'), '')} for j in jobs]
        return (
            '【自动值班 · 工位发送】你继续负责同一联系人的发送；正文已准备好，不要重新拟写。浏览器仅在当前发送阶段授权使用。\n'
            f'{json.dumps(items, ensure_ascii=False)}\n'
            '逐条处理：\n'
            '发送前先核对会话类型；发现群聊或疑似群聊时，不输入不发送，用 duty-update 标记 conversation_type=group/suspected_group 并结束该条。\n'
            '1. 先打开本条指定渠道的 inbox，只搜索已有联系人和会话，核对 recipient 身份。已有会话 url 可直接打开并核对。不得自行转到主页或全局搜索。出现未搜索到相关内容、联系人不存在或两次查询仍无匹配时，立即用 duty-sent 报告 ok=false, blocker=contact_not_found，说明未发送，结束本轮；由用户选择全局搜索、调整账号或暂不处理。只有 search_scope=global（用户明确选择）时，才可在指定平台搜索主页或使用 profile_url，不得跨平台。\n'
            '2. 如果对方在 last_seen 之后又发了新消息，不要发送，读取最新可见消息后调用 '
            f'{HELPER} --action duty-sent --data \'{{"job":"<job>","requeue":true,"messages":[...最新可见消息...]}}\'，交回工位重写。\n'
            '3. 否则找到消息输入框。若已有不一致的草稿，先交人工核对，不能覆盖用户输入。空输入框用 {"action":"fill","args":["<输入框 ref>","<正文>"]} 整段填入，保留原文和换行。'
            'snapshot 核对输入框内容与正文完全一致后，再 {"action":"press","args":["Enter"]} 发送；snapshot 确认对话里出现了这条消息。'
            '控件不支持 fill 时，先核对内容和是否已发出，再按需要用 type-human 兼容输入，不能重复追加正文或重复发送。\n'
            f'4. 确认发出后调用 {HELPER} --action duty-sent --data \'{{"job":"<job>","ok":true}}\'；'
            '发不出去时带 "ok":false 和 reason；找不到已有联系人时另带 "blocker":"contact_not_found"，立即返回，不要重试或自行全局搜索。\n'
            '5. 遇到登录、验证码或安全验证，用 browser-handoff 交给用户并结束。\n'
            '全部处理完用一句话总结发了几条。'
        )
