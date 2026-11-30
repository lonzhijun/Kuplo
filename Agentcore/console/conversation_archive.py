"""Project stored duty runs onto one correspondent's shared archive view."""
import copy
import json
import re


def build_archive(conversation, jobs, chats):
    keys = {conversation['key'], *conversation.get('merged_keys', [])}
    handles = {str(n).casefold() for n in [conversation['recipient'], *conversation.get('aliases', [])]}
    related = [j for j in jobs if j.get('key') in keys]
    related_ids = {j['id'] for j in related}
    other_ids = {j['id'] for j in jobs if j.get('key') not in keys}
    linked = {}
    for job in related:
        for field, role in [('worker', '拟稿'), ('sender', '发送'), ('scanner', '扫描')]:
            if job.get(field):
                linked.setdefault(job[field], set()).add(role)
    sessions = []
    for chat in chats:
        if not chat.get('unattended'):
            continue
        roles = set(linked.get(chat['id'], set()))
        if chat.get('session_key') in keys:
            roles.add('拟稿')
        first = next((m.get('text', '') for m in chat.get('messages', []) if m.get('role') == 'user'), '')
        # Old versions stored no correlation key. Recover only exact job/recipient
        # matches from their structured prompts, never substring-match a handle.
        header = first.split('\n', 1)[0]
        worker_job = re.search(r'任务 ([^：]+)：', header)
        if header.startswith('【自动值班 · 工位】'):
            if worker_job and worker_job.group(1) in related_ids:
                roles.add('拟稿')
            elif (not chat.get('session_key') and not conversation.get('ambiguous_name')
                  and not (worker_job and worker_job.group(1) in other_ids)
                  and any(header.casefold().endswith(f'：{conversation["channel"]} 上 @{handle} 的私信。'.casefold()) for handle in handles)):
                roles.add('拟稿')
        if header.startswith('【自动值班 · 发送】'):
            try:
                items = json.loads(first.split('\n')[1])
                if isinstance(items, list) and any(isinstance(i, dict) and (i.get('job') in related_ids
                        or (i.get('channel') == conversation['channel'] and i.get('recipient', '').casefold() in handles and not conversation.get('ambiguous_name') and i.get('job') not in other_ids)) for i in items):
                    roles.add('发送')
            except (ValueError, IndexError):
                pass
        if roles:
            sessions.append({k: chat.get(k) for k in ('id', 'title', 'status', 'updated', 'session', 'context_generation')} | {
                'roles': sorted(roles), 'turns': len(chat.get('runs', [])) or sum(m.get('role') == 'user' for m in chat.get('messages', []))})
    sessions.sort(key=lambda s: s.get('updated') or 0, reverse=True)
    return {'conversation': copy.deepcopy(conversation), 'sessions': sessions,
            'jobs': sorted(copy.deepcopy(related), key=lambda j: j.get('created', ''), reverse=True)}
