"""Outreach drafts for shortlisted creators.

Template-first so the local app works with no API key; an optional DeepSeek pass
can rewrite the same facts in a warmer voice. Never sends anything.
"""
from __future__ import annotations

import json
import os

from creatorops import config as workspace_config
from creatorops.providers.base import fetch


def _first_name(c: dict) -> str:
    name = (c.get("name") or "").strip()
    if name:
        return name.split()[0]
    handle = (c.get("handle") or "").lstrip("@")
    return handle.split(".")[0].split("_")[0].capitalize() or "there"


class MissingBrand(ValueError):
    def __init__(self, fields):
        self.fields = fields
        super().__init__('还需要品牌名称和合作方式，补充后会继续起草。')


def brand_config():
    cfg = workspace_config.load()
    missing = [field for field in ('brand', 'offer') if not cfg.get(field, '').strip()]
    if missing:
        raise MissingBrand(missing)
    return cfg


def public_facts(knowledge: str = '') -> list[str]:
    """Short lines a draft may repeat. Headings and long notes stay out of the message."""
    facts = []
    for line in str(knowledge or '').splitlines():
        text = line.strip().lstrip('-*').strip()
        if not text or text.startswith('#') or text.startswith('>') or text.startswith('http') or len(text) > 40:
            continue
        facts.append(text)
        if len(facts) == 3:
            break
    return facts


def _with_facts(text: str, knowledge: str, *, chinese: bool) -> str:
    facts = public_facts(knowledge)
    if not facts:
        return text
    extra = ('可确认的安排：' if chinese else 'Confirmed details: ') + ('；' if chinese else '; ').join(facts)
    if text.endswith('\n'):
        return text + extra
    return text + ' ' + extra


def template(c: dict, knowledge: str = '') -> str:
    cfg = brand_config()
    if cfg.get('language') == 'zh':
        text = f"{_first_name(c)}，你好！我们是{cfg['brand']}，想邀请你合作：{cfg['offer']}。有兴趣了解具体安排吗？"
        return _with_facts(text, knowledge, chinese=True)
    place = f" in {cfg['city']}" if cfg.get('city') else ''
    text = (f"Hi {_first_name(c)}, I'm reaching out from {cfg['brand']}{place}. "
            f"We'd love to collaborate with you on {cfg['offer']}. "
            "Would you be interested in hearing the details?")
    return _with_facts(text, knowledge, chinese=False)


def _llm(text: str, brief: str) -> str | None:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        return None
    payload = {
        "model": "deepseek-chat",
        "temperature": 0.6,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You rewrite creator-outreach DMs. Keep every fact identical. "
                    "English, 2-4 sentences, one question, no emoji, no markdown, "
                    "no promises about booking or payment."
                ),
            },
            {"role": "user", "content": f"Brief: {brief}\nDraft: {text}"},
        ],
    }
    try:
        data = json.loads(fetch(
            "https://api.deepseek.com/chat/completions", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"}, timeout=25,
        ))
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def compose(creators: list[dict], brief: str = "", use_llm: bool = False, knowledge: str = "") -> list[dict]:
    out = []
    for c in creators:
        text = template(c, knowledge)
        if use_llm:
            text = _llm(text, brief) or text
        out.append(
            {
                "creator_id": c.get("id"),
                "handle": c.get("handle"),
                "platform": c.get("platform"),
                "text": text,
                "chars": len(text),
                "source": c.get("source"),
            }
        )
    return out


def email(c: dict, brief: str = "", knowledge: str = "") -> dict:
    cfg = brand_config()
    brand = cfg['brand']
    sender = cfg.get('sender') or f"the team at {brand}"
    place = f", based in {cfg['city']}" if cfg.get('city') else ''
    offer = cfg['offer']
    first = _first_name(c)
    subject = f"Collab with {brand}?"
    if cfg.get('language') == 'zh':
        subject = f"{brand} 合作邀请"
        text = f"{first}，你好！\n\n我是{sender}，来自{brand}。想邀请你合作：{offer}。\n\n如果有兴趣，我可以分享具体安排。\n\n{sender}"
        text = _with_facts(text, knowledge, chinese=True)
        return {'creator_id':c.get('id'),'handle':c.get('handle'),'to':c.get('email') or '', 'subject':subject,'text':text,'chars':len(text)}
    body = (
        f"Hi {first},\n\n"
        f"I'm {sender}{place}. We'd love to collaborate with you on {offer}. "
        "I can share more about the proposal if you are interested.\n\n"
        f"Would you be open to a quick collab? I can send the full details here.\n\n"
        f"Best,\n{sender}"
    )
    body = _with_facts(body, knowledge, chinese=False)
    return {
        "creator_id": c.get("id"),
        "handle": c.get("handle"),
        "to": c.get("email") or "",
        "subject": subject,
        "text": body,
        "chars": len(body),
    }
