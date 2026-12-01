"""Deterministic send for a conversation whose identity is already known.

The model-driven sender searches contacts and reads snapshots, which is slow
and fails on sites where every conversation shares one URL. When a job has a
stable thread (its own URL, or a Douyin row ID), this module opens it, checks
that the visible transcript is the one the desk replied to, fills the composer,
verifies the page accepted the text, submits, and confirms.

Anything uncertain *before* submit returns ``fallback`` so the model sender
can take over; anything uncertain *after* submit returns ``uncertain`` so a
person checks the page. Nothing here retries a submit.
"""
from __future__ import annotations

import json
import re
import time

from conversation_identity import thread_refs

# Locate the composer and the transcript pane around it. The pane is the
# composer's nearest ancestor that contains the last message we replied to but
# no conversation-list rows (whose previews would also contain that text).
_PANE = r"""
const visible=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
const composer=()=>[...document.querySelectorAll('textarea,[contenteditable="true"],[contenteditable=""],[role="textbox"]')]
  .filter(e=>visible(e)&&e.getBoundingClientRect().width>120&&!e.closest('[data-e2e="conversation-item"]'))
  .sort((a,b)=>b.getBoundingClientRect().bottom-a.getBoundingClientRect().bottom)[0];
const valueOf=e=>e?('value' in e&&e.tagName==='TEXTAREA'?e.value:(e.innerText||'')):'';
const isList=e=>e.querySelector('[data-e2e="conversation-item"],a[href*="/t/"],a[href*="/thread"],a[href*="/conversation"],a[href*="/messages/"]');
const pane=(box,needle)=>{let node=box?.parentElement,best=null;while(node&&node!==document.body){if(isList(node))break;best=node;if(!needle||(node.innerText||'').includes(needle))return node;node=node.parentElement;}return needle?null:best;};
"""

_OPEN_DOUYIN_ROW = r"""() => {
  const wanted=%s;
  for(const row of document.querySelectorAll('[data-e2e="conversation-item"]')){
    let fiber=row[Object.keys(row).find(k=>k.startsWith('__reactFiber'))];
    for(let depth=0;fiber&&depth<8;depth++,fiber=fiber.return){
      const id=fiber.memoizedProps?.virtualItem?.id;
      if(typeof id==='string'&&id){if(id===wanted){row.scrollIntoView({block:'center'});row.click();return {found:true};}break;}
    }
  }
  return {found:false};
}"""

_INSPECT = r"""() => {%s
  const needle=%s, box=composer(), area=pane(box,needle);
  const text=area?(area.innerText||''):'';
  const at=needle?text.lastIndexOf(needle):-1;
  return {composer:!!box, draft:valueOf(box).trim(), found:at>=0,
          tail:at>=0?text.slice(at+needle.length).replace(valueOf(box),''):''};
}"""

_INSERT = r"""() => {%s
  const text=%s, box=composer();
  if(!box)return {ok:false,reason:'no composer'};
  box.focus();
  if(box.tagName==='TEXTAREA'){
    const set=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;
    set.call(box,text);box.dispatchEvent(new Event('input',{bubbles:true}));
  }else{
    document.execCommand('selectAll',false,null);
    document.execCommand('insertText',false,text);
  }
  return {ok:true,value:valueOf(box)};
}"""

_CLEAR = r"""() => {%s
  const box=composer();if(!box)return {ok:true};
  box.focus();
  if(box.tagName==='TEXTAREA'){const set=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;set.call(box,'');box.dispatchEvent(new Event('input',{bubbles:true}));}
  else{document.execCommand('selectAll',false,null);document.execCommand('delete',false,null);}
  return {ok:true,value:valueOf(box)};
}"""

_CONFIRM = r"""() => {%s
  const head=%s, box=composer(), area=pane(box,head);
  return {draft:valueOf(box).trim(), shown:!!area};
}"""

# Timestamps, read receipts and similar chrome that may follow the last message.
_NOISE = re.compile(r'(\d{1,2}:\d{2}|\d+\s*(秒|分钟|小时|天)前|刚刚|昨天|今天|已读|未读|已送达|送达|Seen|Delivered|Sent|Read|\s)+', re.I)


def squash(text):
    return re.sub(r'\s+', '', str(text or ''))


def capable(job, conversation, channel_url):
    """A stable way to open this exact conversation exists."""
    if job.get('kind') == 'opener' or not job.get('messages') or not job.get('reply'):
        return False
    if not any(m.get('from') == 'them' for m in job['messages']):
        return False
    if thread_refs(job.get('url')):
        return True
    host = (channel_url or '').split('/')[2] if '//' in (channel_url or '') else ''
    return host.removeprefix('www.') == 'douyin.com' and bool(conversation.get('conversation_id'))


def _output(result):
    out = result.get('output') if isinstance(result, dict) else result
    if isinstance(out, dict):
        return out
    text = str(out or '').strip()
    if '### Result\n' in text:
        text = text.split('### Result\n', 1)[1].lstrip()
    text = text.split('\n###', 1)[0].strip()
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def run(browser, actor, job, conversation, channel_url, *, phase, may_submit, sleep=time.sleep):
    """Send one prepared reply. Returns {'outcome': sent|fallback|uncertain|cancelled, 'reason'}.

    ``phase(name)`` records progress; ``may_submit()`` atomically re-checks that
    the job is still authorized and marks it submitting."""
    def command(action, *args):
        return browser.command({'action': action, 'args': list(args), 'chat_id': actor})

    def evaluate(script):
        return _output(command('eval', script))

    reply = str(job['reply'])
    last_seen = next((m['text'] for m in reversed(job['messages']) if m.get('from') == 'them'), '')
    needle = last_seen.strip()[-40:]
    phase('checking')
    url_ref = thread_refs(job.get('url'))
    if url_ref:
        command('goto', job['url'])
        sleep(2)
    else:
        command('goto', channel_url)
        sleep(2.5)
        if not evaluate(_OPEN_DOUYIN_ROW % json.dumps(conversation['conversation_id'])).get('found'):
            return {'outcome': 'fallback', 'reason': '收件箱里没有找到这段会话的行'}
        sleep(1.5)
    seen = evaluate(_INSPECT % (_PANE, json.dumps(needle)))
    if not seen.get('composer'):
        return {'outcome': 'fallback', 'reason': '没有找到输入框'}
    if seen.get('draft'):
        return {'outcome': 'fallback', 'reason': '输入框里已有内容，不覆盖'}
    if not seen.get('found'):
        return {'outcome': 'fallback', 'reason': '打开的会话里没有对方的最新消息，身份未核对'}
    tail = _NOISE.sub('', seen.get('tail') or '')
    if tail and squash(tail) not in squash(conversation.get('last_sent') or '') and len(tail) > 6:
        return {'outcome': 'fallback', 'reason': '对方可能又发了新消息'}
    phase('typing')
    sleep(min(len(reply) / 8, 6))
    filled = evaluate(_INSERT % (_PANE, json.dumps(reply)))
    if squash(filled.get('value')) != squash(reply):
        evaluate(_CLEAR % _PANE)
        return {'outcome': 'fallback', 'reason': '输入框没有完整接收正文'}
    phase('ready_to_submit')
    if not may_submit():
        evaluate(_CLEAR % _PANE)
        return {'outcome': 'cancelled', 'reason': '发送已取消'}
    try:
        command('press', 'Enter')
    except Exception as error:  # the key may or may not have reached the page
        return {'outcome': 'uncertain', 'reason': f'提交时出错：{error}'}
    phase('confirming')
    head = reply.strip()[:30]
    for _ in range(3):
        sleep(2)
        try:
            state = evaluate(_CONFIRM % (_PANE, json.dumps(head)))
        except Exception:
            continue
        if not state.get('draft') and state.get('shown'):
            return {'outcome': 'sent', 'reason': ''}
    return {'outcome': 'uncertain', 'reason': '已按下发送，但没能在网页上确认消息出现'}
