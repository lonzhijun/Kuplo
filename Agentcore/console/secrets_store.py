"""API keys the user hands to the agent, for any official API it should use.

The user says "connect X's API, here is the key" in chat; the agent saves it
with `workflow.py --action secret-set` and writes itself a small tool in
$CREATOROPS_CONTENT/tools/<name>/ that reads the key from its environment.
Values live in the key vault (the macOS Keychain inside the app) and are only
ever passed to agent runs as environment variables. The 0600 index file keeps
names, notes and a masked preview; listings never show values.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from vault import FileVault, mask

NAME = re.compile(r'^[A-Z][A-Z0-9_]{1,63}$')
RESERVED = {'PATH', 'HOME', 'DSH_HOME', 'PYTHONPATH', 'PYTHONHOME', 'DEEPSEEK_API_KEY'}


class Secrets:
    def __init__(self, path: Path, vault=None):
        self.path = Path(path)
        self.vault = vault or FileVault(self.path.with_name(self.path.stem + '.values.json'))
        self.lock = threading.Lock()

    def _load(self):
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        legacy = {k: v for k, v in data.items() if isinstance(v, dict) and v.get('value')}
        if legacy:
            # Earlier versions kept values in this file; move them into the vault.
            for name, item in legacy.items():
                self.vault.set(name, item['value'])
                item['preview'] = mask(item.pop('value'))
            self._save(data)
        return data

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
            self.vault.set(name, value.strip())
            data[name] = {'note': str(body.get('note') or '')[:200], 'updated': time.time(), 'preview': mask(value)}
            self._save(data)
        return {'ok': True, 'name': name}

    def delete(self, name):
        with self.lock:
            data = self._load()
            name = str(name or '').upper()
            data.pop(name, None)
            self.vault.delete(name)
            self._save(data)
        return {'ok': True}

    def list(self):
        data = self._load()
        return {'storage': self.vault.kind,
                'items': [{'name': k, 'note': v.get('note', ''), 'updated': v.get('updated'), 'preview': v.get('preview') or '••••'}
                          for k, v in sorted(data.items())]}

    def env(self):
        out = {}
        for name in self._load():
            if NAME.match(name):
                value = self.vault.get(name)
                if value:
                    out[name] = value
        return out
