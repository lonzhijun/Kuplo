"""Cheap inbox routing rules. No model, transcript fetch, or cross-room memory."""
import re

BLOCKED_ROOM_TYPES = {'group', 'suspected_group'}

# Sites whose stable conversation IDs encode the room type. Douyin direct
# messages use "0:1:<uid>:<uid>"; group rooms use a bare numeric ID.
ID_ROOM_RULES = {
    'douyin.com': ((re.compile(r'^0:1:\d+:\d+$'), 'direct'), (re.compile(r'^\d{12,}$'), 'group')),
}


def _ref_room_type(ref):
    host, kind, token = (str(ref).split('|', 2) + ['', ''])[:3]
    if kind != 'thread':
        return None
    for pattern, room in ID_ROOM_RULES.get(host, ()):
        if pattern.match(token):
            return room
    return None


def id_room_types(record):
    from conversation_identity import references
    return {_ref_room_type(ref) for ref in references(record)} - {None}


def id_room_type(record):
    """Room type proven by the record's own stable conversation IDs, if any.

    Conflicting IDs (a direct and a group ID on one record) prove nothing."""
    kinds = id_room_types(record)
    return kinds.pop() if len(kinds) == 1 else None


def room_type(record):
    kind=record.get('conversation_type')
    if record.get('type_confirmed_by_user') and kind in {'direct','group'}:
        return kind
    derived=id_room_type(record)
    if derived:
        return derived
    if kind in {'direct','group','suspected_group'}:
        return kind
    # A label is only a suspicion, never proof of membership or identity.
    label=str(record.get('recipient') or '').strip()
    return 'suspected_group' if re.search(r'(?:群(?:聊)?\s*\d*|group\s+chat)\s*$',label,re.I) else 'unknown'

def fair_jobs(jobs, last_channel=None):
    """Round robin over inboxes, FIFO inside each inbox."""
    buckets={}
    for job in jobs:buckets.setdefault(job['channel'],[]).append(job)
    channels=list(buckets)
    if last_channel in channels:
        i=channels.index(last_channel)+1;channels=channels[i:]+channels[:i]
    result=[]
    while any(buckets.values()):
        for channel in channels:
            if buckets[channel]:result.append(buckets[channel].pop(0))
    return result

DIRECTIONS = {'incoming', 'outgoing', 'unknown'}
INCOMING_SENDERS = {'incoming', 'them', 'creator', 'peer', 'inbound'}
OUTGOING_SENDERS = {'outgoing', 'me', 'studio', 'us', 'self', 'outbound'}
MEDIA_KINDS = {'image': '图片', 'video': '视频', 'file': '文件', 'sticker': '贴纸', 'media': '附件', 'attachment': '附件'}


def message_direction(message):
    """Who sent one visible message. Anything unclear stays unknown.

    A missing or unfamiliar marker is never treated as the other side: the
    caller must pass dir/from, or the message is not eligible for a reply."""
    if not isinstance(message, dict):
        return 'unknown'
    explicit = str(message.get('dir') or message.get('direction') or '').strip().lower()
    if explicit in DIRECTIONS:
        return explicit
    sender = str(message.get('from') or '').strip().lower()
    if sender in OUTGOING_SENDERS:
        return 'outgoing'
    if sender in INCOMING_SENDERS:
        return 'incoming'
    return 'unknown'


def tail_message(messages):
    """Last message a person can answer; system notices never own the tail."""
    for message in reversed(messages or []):
        if isinstance(message, dict) and str(message.get('kind') or '') not in {'system', 'deleted'}:
            return message
    return None


def bounded_messages(messages, budget=12000):
    result = []
    for message in reversed(messages[-40:]):
        if not isinstance(message, dict):
            continue
        kind = str(message.get('kind') or 'text').strip().lower()
        if kind in {'system', 'deleted'}:
            continue
        text = str(message.get('text') or '')[:min(2000, budget)]
        if not text and kind in MEDIA_KINDS:
            text = f'[{MEDIA_KINDS[kind]}]'
        if not text:
            continue
        direction = message_direction(message)
        name = str(message.get('name') or message.get('sender') or '').strip()[:80]
        item = {'from': {'incoming': 'them', 'outgoing': 'me'}.get(direction, 'unknown'), 'dir': direction, 'text': text}
        if kind != 'text':
            item['kind'] = kind
        if name and direction != 'outgoing':
            item['name'] = name
        if message.get('at'):
            item['at'] = str(message['at'])[:80]
        result.append(item)
        budget -= len(text)
        if budget <= 0:
            break
    return list(reversed(result))
