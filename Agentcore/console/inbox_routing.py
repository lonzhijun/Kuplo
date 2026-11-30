"""Cheap inbox routing rules. No model, transcript fetch, or cross-room memory."""
import re

BLOCKED_ROOM_TYPES = {'group', 'suspected_group'}

def room_type(record):
    kind=record.get('conversation_type')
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

def bounded_messages(messages, budget=12000):
    result=[]
    for m in reversed(messages[-40:]):
        if not isinstance(m,dict) or not m.get('text'):continue
        text=str(m['text'])[:min(2000,budget)]
        if not text:break
        result.append({'from':'me' if m.get('from') in {'me','studio','us','self'} else 'them','text':text,**({'at':str(m['at'])[:80]} if m.get('at') else {})})
        budget-=len(text)
        if budget<=0:break
    return list(reversed(result))
