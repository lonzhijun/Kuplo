#!/usr/bin/env python3
"""Install the desktop app and import an idle local checkout without deleting data."""
import argparse
import fcntl
import json
import os
import re
from pathlib import Path
import shutil
import shlex
import signal
import subprocess
import sys
import time
import urllib.request
import uuid

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / 'console'))
from app_home import prepare


def legacy_service(core, port, context):
    """Stop only the idle service belonging to this exact source checkout."""
    command = subprocess.run(['lsof', '-t', '-nP', f'-iTCP:{port}', '-sTCP:LISTEN'], capture_output=True, text=True)
    entries = {str(core / 'console' / name) for name in ('server.py', 'launch.py')}
    owned = []
    for value in command.stdout.split():
        process = subprocess.run(['ps', '-p', value, '-o', 'command='], capture_output=True, text=True)
        if entries.intersection(shlex.split(process.stdout)):
            owned.append(int(value))
    if not owned:
        return None
    base = f'http://127.0.0.1:{port}/api/'
    def request(path, body=None):
        payload = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data=payload, headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)
    chats, duty = request('agent/chats'), request('autopilot')
    if any(c['status'] in {'running', 'waiting', 'stopping'} for c in chats['items']) or duty['config']['on']:
        raise RuntimeError('旧版还有任务或仍在值班，请完成任务并关闭值班后再安装。原服务和数据未改动。')
    browser = request('browser')
    context['browser'] = browser
    # Close only our managed browser, so its profile can be migrated consistently.
    if browser.get('mode') == 'managed' and browser.get('state') != 'disconnected':
        request('browser/disconnect', {})
    label = f'gui/{os.getuid()}/com.creatorops.local-web'
    registered = subprocess.run(['launchctl', 'print', label], capture_output=True, text=True)
    match = re.search(r'\bpid = (\d+)', registered.stdout)
    if match and int(match[1]) in owned:
        subprocess.run(['launchctl', 'bootout', label], capture_output=True)
    for pid in owned:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(.1)
        else:
            raise RuntimeError('旧服务尚未退出，已停止安装；请稍后重试。')
    return browser


def restore_legacy(core, home, port, browser):
    """Restore service availability against the untouched legacy stores."""
    env = {k:v for k,v in os.environ.items() if not k.startswith(('KUPLO_', 'CONSOLE_', 'CREATOROPS_', 'DSH_'))}
    recovery = home / 'recovery'
    env.update(KUPLO_HOME=str(recovery), CONSOLE_STATE=str(core / 'console/.state'),
               CREATOROPS_CONTENT=str(core / 'console/.state/content'),
               CREATOROPS_BROWSER_STATE=str(core / 'console/.state/browser'),
               CREATOROPS_HOME=str(core / 'console/creatorops'), DSH_HOME=str(core / 'home'))
    state_file = core / 'console/.state/browser/browser.json'
    if browser.get('mode') == 'managed' and state_file.exists():
        state = json.loads(state_file.read_text())
        state.update(state='disconnected', disabled_by_user=bool(browser.get('disabled_by_user')), owner=None)
        state_file.write_text(json.dumps(state, ensure_ascii=False)); state_file.chmod(0o600)
    logs = home / 'logs'; logs.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (logs / 'recovery.log').open('a') as log:
        process = subprocess.Popen([sys.executable, str(core / 'console/launch.py'), '--port', str(port)],
                                   env=env, stdout=log, stderr=log, start_new_session=True)
    deadline = time.monotonic() + 15
    ready = recovery / 'service.json'
    while time.monotonic() < deadline and process.poll() is None:
        if ready.exists() and json.loads(ready.read_text()).get('pid') == process.pid:
            return process
        time.sleep(.1)
    raise RuntimeError('旧服务未能自动恢复，请查看 .Kuplo/logs/recovery.log')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=CORE / 'dist/Kuplo.app')
    parser.add_argument('--destination', type=Path, default=Path('/Applications/Kuplo.app'))
    parser.add_argument('--home', type=Path, default=Path.home() / '.Kuplo')
    parser.add_argument('--migrate-from', type=Path, help='Explicit legacy Agentcore directory; original files are retained')
    parser.add_argument('--legacy-port', type=int, default=5400)
    args = parser.parse_args()
    app = args.app.resolve()
    if not (app / 'Contents/MacOS/Kuplo').is_file():
        parser.error('请先运行 build-desktop.py 构建 Kuplo.app')
    subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    subprocess.run([sys.executable, str(Path(__file__).with_name('desktop-smoke.py')), str(app)], check=True)
    home = args.home.expanduser().resolve()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    with (home / '.service.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error('请先退出当前 Kuplo 应用，再更新安装。')
        legacy = args.migrate_from.resolve() if args.migrate_from else None
        prior_browser = None
        legacy_context = {}
        destination = args.destination.resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        staging = destination.with_name('.Kuplo-install-' + uuid.uuid4().hex + '.app')
        backup = destination.with_name('.Kuplo-previous-' + str(time.time_ns()) + '.app')
        installed = False
        try:
            shutil.copytree(app, staging, symlinks=True)
            subprocess.run(['codesign', '--verify', '--deep', '--strict', str(staging)], check=True)
            # Prepare the complete replacement before disturbing a running source.
            prior_browser = legacy_service(legacy, args.legacy_port, legacy_context) if legacy else None
            if destination.exists():
                backup.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                destination.rename(backup)
            staging.rename(destination)
            installed = True
            env = {'KUPLO_HOME':str(home)}
            if legacy:
                env['KUPLO_LEGACY_CORE'] = str(legacy)
            paths = prepare(destination / 'Contents/Resources/Agentcore', env)
            if prior_browser is not None and prior_browser.get('mode') == 'managed':
                state_file = paths.browser / 'browser.json'
                if state_file.exists():
                    state = json.loads(state_file.read_text())
                    state.update(state='disconnected', disabled_by_user=bool(prior_browser.get('disabled_by_user')), tabs=[])
                    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2))
                    state_file.chmod(0o600)
            plist = Path.home() / 'Library/LaunchAgents/com.creatorops.local-web.plist'
            if legacy and plist.exists() and str(legacy) in plist.read_text():
                saved = home / 'backups' / plist.name
                saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                shutil.copy2(plist, saved)
                plist.unlink()
        except BaseException:
            if installed and destination.exists():
                shutil.rmtree(destination)
            if backup.exists():
                backup.rename(destination)
            if legacy and legacy_context.get('browser') is not None:
                try:
                    restore_legacy(legacy, home, args.legacy_port, legacy_context['browser'])
                except Exception as recovery_error:
                    print(str(recovery_error), file=sys.stderr)
            raise
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    print(f'已安装：{destination}\n本地数据：{home}\n打开 Kuplo.app 即可使用，关闭窗口后仍可在菜单栏找到。')


if __name__ == '__main__':
    main()
