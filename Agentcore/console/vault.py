"""Where key values live.

Inside the installed app (KUPLO_DESKTOP=1 on macOS) values go to the login
Keychain, which stores them encrypted; Kuplo's own files keep only names, notes
and a masked preview. Development runs and tests use a 0600 file instead, so
they can never read or overwrite the real keys.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path


def mask(value: str) -> str:
    """sk-••••a1b2 — enough to recognise a key, never enough to use it."""
    value = str(value or '').strip()
    if len(value) <= 8:
        return '••••'
    head = value[:3] if value[2:3] in '-_' else value[:2]
    return f'{head}••••{value[-4:]}'


class FileVault:
    kind = 'file'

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
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as stream:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2))
        tmp.replace(self.path)

    def get(self, name):
        return self._load().get(name) or ''

    def set(self, name, value):
        with self.lock:
            data = self._load()
            data[name] = value
            self._save(data)

    def delete(self, name):
        with self.lock:
            data = self._load()
            if data.pop(name, None) is not None:
                self._save(data)


class KeychainVault:
    """macOS login Keychain through /usr/bin/security (no extra dependency)."""
    kind = 'keychain'

    def __init__(self, service: str):
        self.service = service
        self.cache = {}
        self.lock = threading.Lock()

    def _run(self, *args, check=True):
        return subprocess.run(['/usr/bin/security', *args], capture_output=True, text=True, timeout=15, check=check)

    def get(self, name):
        with self.lock:
            if name in self.cache:
                return self.cache[name]
            found = self._run('find-generic-password', '-s', self.service, '-a', name, '-w', check=False)
            value = found.stdout.rstrip('\n') if found.returncode == 0 else ''
            self.cache[name] = value
            return value

    def set(self, name, value):
        if any(c in value for c in '"\\\n\r') or any(c in name for c in '" \\'):
            raise ValueError('密钥里有引号、反斜杠或换行，无法保存，请检查是否复制完整')
        with self.lock:
            # The command goes through stdin (`security -i`), so the value never
            # appears in the process list; -U updates an existing item.
            command = f'add-generic-password -U -s "{self.service}" -a "{name}" -l "Kuplo {name}" -w "{value}"\n'
            done = subprocess.run(['/usr/bin/security', '-i'], input=command, capture_output=True, text=True, timeout=15)
            if done.returncode != 0 or 'error' in (done.stderr or '').lower():
                raise ValueError('无法写入系统钥匙串，请确认钥匙串已解锁后重试')
            self.cache[name] = value

    def delete(self, name):
        with self.lock:
            self._run('delete-generic-password', '-s', self.service, '-a', name, check=False)
            self.cache.pop(name, None)


def default_vault(home: Path, fallback: Path):
    if sys.platform == 'darwin' and os.environ.get('KUPLO_DESKTOP') == '1' and shutil.which('security'):
        # One service per Kuplo home, so a second home never sees these keys.
        digest = hashlib.sha256(str(Path(home).resolve()).encode()).hexdigest()[:10]
        return KeychainVault(f'app.kuplo.keys.{digest}')
    return FileVault(fallback)
