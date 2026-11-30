"""One Kuplo home for both the desktop app and the development server.

Application resources are replaceable; user data lives outside the installation.
Legacy imports are copy-only, restartable, and never overwrite newer user files.
"""
from __future__ import annotations

import fcntl
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
from types import SimpleNamespace


def _copy(source: Path, target: Path, *, replace=False, exclude=()):
    if source.is_symlink() or source.name in exclude or source.name.endswith(('-wal', '-shm')) or not source.exists():
        return
    if source.is_dir():
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        for child in source.iterdir():
            _copy(child, target / child.name, replace=replace, exclude=exclude)
    elif replace or not target.exists():
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = target.with_name(target.name + '.kuplo-import')
        try:
            with source.open('rb') as handle:
                database = handle.read(16) == b'SQLite format 3\x00'
            if database:
                deadline = time.monotonic() + 20
                def progress(status, remaining, total):
                    if time.monotonic() > deadline:
                        raise TimeoutError(f'数据库仍在忙，请退出旧版后重试迁移：{source.name}')
                with closing(sqlite3.connect(f'file:{source}?mode=ro', uri=True)) as old, closing(sqlite3.connect(temporary)) as new:
                    old.backup(new, pages=256, progress=progress)
            else:
                shutil.copy2(source, temporary)
            temporary.chmod(0o600 | (source.stat().st_mode & 0o111))
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def _link(target: Path, source: Path):
    if target.is_symlink() and target.resolve() == source.resolve():
        return
    if target.exists() and not target.is_symlink():
        raise ValueError(f'无法更新 Kuplo 系统链接，请检查：{target}')
    target.unlink(missing_ok=True)
    target.symlink_to(source, target_is_directory=source.is_dir())


def home_path(env=None):
    env = os.environ if env is None else env
    isolated = 'CONSOLE_STATE' in env and 'KUPLO_HOME' not in env
    return Path(env.get('KUPLO_HOME') or (Path(env['CONSOLE_STATE']).parent if isolated else Path.home() / '.Kuplo')).expanduser().resolve()


def prepare(core: Path, env=None):
    env = os.environ if env is None else env
    core = Path(core).resolve()
    isolated = 'CONSOLE_STATE' in env and 'KUPLO_HOME' not in env
    home = home_path(env)
    state = Path(env.get('CONSOLE_STATE') or home / 'state')
    paths = SimpleNamespace(home=home, state=state,
        content=Path(env.get('CREATOROPS_CONTENT') or (state / 'content' if isolated else home / 'content')),
        browser=Path(env.get('CREATOROPS_BROWSER_STATE') or (state / 'browser' if isolated else home / 'browser')),
        creators=Path(env.get('CREATOROPS_HOME') or home / 'creators'),
        harness=Path(env.get('DSH_HOME') or home / 'harness'),
        product=Path(env.get('CREATOROPS_PRODUCT') or home / 'product'), logs=home / 'logs')
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not isolated:
        env['KUPLO_HOME'] = str(home)
    home.chmod(0o700)
    with (home / '.bootstrap.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = home / 'migration.json'
        if not isolated and (not marker.exists() or env.get('KUPLO_LEGACY_CORE')):
            legacy = Path(env.get('KUPLO_LEGACY_CORE') or core)
            old_state = legacy / 'console/.state'
            _copy(old_state, state, exclude=('content', 'browser', '__pycache__'))
            _copy(old_state / 'content', paths.content)
            _copy(old_state / 'browser', paths.browser)
            _copy(legacy / 'console/creatorops', paths.creators, exclude=('-wal', '-shm'))
            _copy(legacy / 'home', paths.harness, exclude=('AGENTS.md', 'skills', 'cache', 'profiles'))
            _copy(legacy / '.env', home / '.env')
            temporary = marker.with_suffix('.tmp')
            temporary.write_text(json.dumps({'version': 1, 'source': str(legacy), 'copy_only': True}))
            temporary.chmod(0o600)
            temporary.replace(marker)
        for folder in (paths.state, paths.content, paths.browser, paths.creators, paths.harness, paths.logs, home / 'cache'):
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Stable agent cwd and skills survive moving or upgrading Kuplo.app.
        _copy(core / 'product', paths.product, replace=True, exclude=('.dsh', 'state'))
        _copy(core / 'skills', home / 'skills', replace=True, exclude=('__pycache__',))
        skills = paths.product / '.dsh/skills'
        skills.mkdir(parents=True, exist_ok=True)
        for skill in (home / 'skills').iterdir():
            if skill.is_dir():
                _link(skills / skill.name, skill)
        _copy(core / 'profiles/sdk', paths.harness / 'profiles/sdk', replace=True)
        _link(paths.harness / 'AGENTS.md', paths.product / 'AGENTS.md')
        _link(paths.harness / 'skills', skills)
        for folder in ('lib', 'runtime'):
            if (core / folder).exists():
                _link(home / folder, core / folder)
    for key, value in {'CONSOLE_STATE': paths.state, 'CREATOROPS_CONTENT': paths.content,
                       'CREATOROPS_BROWSER_STATE': paths.browser, 'CREATOROPS_HOME': paths.creators,
                       'DSH_HOME': paths.harness, 'DSH_AGENTS_HOME': paths.harness / 'agents',
                       'CREATOROPS_PRODUCT': paths.product}.items():
        env[key] = str(value)
    return paths
