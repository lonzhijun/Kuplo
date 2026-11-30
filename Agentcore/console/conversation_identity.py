"""Conservative identity matching. Names are aliases, never proof of a thread."""
import copy
import re
from urllib.parse import urlsplit, unquote


def normalized_name(value):
    return str(value or '').strip().lstrip('@').casefold()


def thread_refs(url=None, conversation_id=None):
    try:
        parsed = urlsplit(str(url or ''))
        host = (parsed.hostname or '').lower().removeprefix('www.')
        path = unquote(parsed.path).rstrip('/')
    except ValueError:
        return set()
    if not host or parsed.scheme not in {'http', 'https'}:
        return set()
    found = re.search(r'/(?:t|threads?|conversations?|chats?|messages|dm)/([^/]+)$', path, re.I)
    token = str(conversation_id or (found.group(1) if found else '')).strip()
    if not token or token.casefold() in {'inbox', 'all', 'new', 'requests', 'archived', 'search', 'unread'}:
        return set()
    return {f'{host}|thread|{token}'}


def account_refs(url, account_id):
    if not account_id:
        return set()
    try:
        parsed = urlsplit(str(url or ''))
        host = (parsed.hostname or '').lower().removeprefix('www.')
        return {f'{host}|account|{str(account_id).strip()}'} if host and parsed.scheme in {'http', 'https'} else set()
    except ValueError:
        return set()


def references(record):
    return (set(record.get('thread_refs') or []) | thread_refs(record.get('url'), record.get('conversation_id'))
            | account_refs(record.get('url'), record.get('account_id')))


def conflicting_accounts(left, right):
    a = {r for r in left if '|account|' in r}
    b = {r for r in right if '|account|' in r}
    return bool(a and b and not a & b)


def names(record):
    return {normalized_name(v) for v in [record.get('recipient'), *record.get('aliases', [])] if normalized_name(v)}


def merge_records(target, source):
    """Keep the canonical key and an intact copy of each merged memory."""
    original = copy.deepcopy(target)
    # A canonical alias merge must never reopen a previously identified group.
    from inbox_routing import room_type
    def type_priority(record):
        kind = room_type(record)
        return 4 if kind == 'group' else 3 if kind == 'direct' and record.get('type_confirmed_by_user') else 2 if kind == 'suspected_group' else 1 if kind == 'direct' else 0
    selected = max((target, source), key=type_priority)
    selected_type, confirmed = room_type(selected), selected.get('type_confirmed_by_user', False)
    target['conversation_type'] = selected_type
    if confirmed:
        target['type_confirmed_by_user'] = True
    else:
        target.pop('type_confirmed_by_user', None)
    history = target.setdefault('merged_records', [])
    history.append(copy.deepcopy(source))
    for field in ('summary', 'stage', 'goal', 'note', 'last_received', 'last_sent', 'last_in', 'last_out', 'last_handled_input', 'handoff_reason'):
        if source.get(field) and (not target.get(field) or (source.get('updated') or source.get('created', '')) > (original.get('updated') or original.get('created', ''))):
            target[field] = copy.deepcopy(source[field])
    # Preserve a replaced canonical memory as well as the source memory.
    if any(original.get(k) and original.get(k) != target.get(k) for k in ('summary', 'stage', 'goal', 'note')):
        history.append(original)
    target['facts'] = list(dict.fromkeys([*target.get('facts', []), *source.get('facts', [])]))
    target['aliases'] = list(dict.fromkeys(v for v in [*target.get('aliases', []), source['recipient'], *source.get('aliases', [])]
                                            if normalized_name(v) != normalized_name(target['recipient'])))
    target['merged_keys'] = list(dict.fromkeys([*target.get('merged_keys', []), source['key'], *source.get('merged_keys', [])]))
    target['thread_refs'] = sorted(references(target) | references(source))
    if not target.get('url') and source.get('url'):
        target['url'] = source['url']
    target['followups'] = max(target.get('followups', 0), source.get('followups', 0))
    priority = {'active':0, 'achieved':1, 'handoff':2, 'paused':3}
    target['status'] = max([target.get('status', 'active'), source.get('status', 'active')], key=lambda s: priority.get(s, 0))
    for field, choose in [('created', min), ('updated', max), ('last_in', max), ('last_out', max)]:
        values = [r[field] for r in (original, source) if r.get(field)]
        if values:
            target[field] = choose(values)
    return target
