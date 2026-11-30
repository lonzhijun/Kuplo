"""Shared conversation data rules; callers retain all send authorization."""
import hashlib
import json

BUSY = frozenset({'running', 'waiting', 'stopping'})


def reply_text(value, *, empty_error=None):
    text = str(value or '').strip()
    if not text and empty_error:
        raise ValueError(empty_error)
    return text


def transcript_digest(messages, *, sort_keys=False, length=None):
    # Preserve each caller's existing persisted fingerprint format.
    return hashlib.sha256(json.dumps(messages, sort_keys=sort_keys, ensure_ascii=False).encode()).hexdigest()[:length]


def set_draft(thread, text, *, chat_id=None):
    draft = {'text': text, 'revision': thread['revision']}
    if chat_id:
        draft['chat_id'] = chat_id
    thread.update(draft=draft, status='draft_ready')
