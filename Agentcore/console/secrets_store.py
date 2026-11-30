"""API keys the user hands to the agent, for any official API it should use.

The user says "connect X's API, here is the key" in chat; the agent saves it
with `workflow.py --action secret-set` and writes itself a small tool in
$CREATOROPS_CONTENT/tools/<name>/ that reads the key from its environment.
Values live in one 0600 file and are only ever passed to agent runs as
environment variables; listings show names and notes, never values.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

NAME = re.compile(r'^[A-Z][A-Z0-9_]{1,63}$')
RESERVED = {'PATH', 'HOME', 'DSH_HOME', 'PYTHONPATH', 'PYTHONHOME', 'DEEPSEEK_API_KEY'}


class Secrets:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.Lock()

    def _load(self):
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def set(self, body):
        name = str(body.get('name') or '').strip().upper()
        value = str(body.get('value') or '')
        if not NAME.match(name) or name in RESERVED:
            raise ValueError('名称用大写字母、数字和下划线，例如 X_API_KEY')
        if not value.strip() or len(value) > 8192:
            raise ValueError('请提供密钥内容')
        with self.lock:
            data = self._load()
            data[name] = {'value': value.strip(), 'note': str(body.get('note') or '')[:200], 'updated': time.time()}
            self._save(data)
        return {'ok': True, 'name': name}

    def delete(self, name):
        with self.lock:
            data = self._load()
            data.pop(str(name or '').upper(), None)
            self._save(data)
        return {'ok': True}

    def list(self):
        data = self._load()
        return {'items': [{'name': k, 'note': v.get('note', ''), 'updated': v.get('updated'),
                           'preview': (v['value'][:3] + '…' + v['value'][-2:]) if len(v.get('value', '')) > 8 else '已保存'}
                          for k, v in sorted(data.items())]}

    def env(self):
        return {k: v['value'] for k, v in self._load().items() if NAME.match(k)}
