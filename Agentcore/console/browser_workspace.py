"""One Playwright session over the user's browser, independent of social platforms."""
from __future__ import annotations

import hashlib
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse
from conversation_state import reply_text, transcript_digest, set_draft

CLI = Path(__file__).resolve().parents[1] / 'browser/node_modules/@playwright/cli/playwright-cli.js'
EXTENSION_URL = 'https://playwright.dev/agent-cli/commands/attach#browser-extension'


class BrowserClosed(ValueError):
    """The driver confirmed that this Playwright session has no open browser."""


BROWSER_PROBES = (
    ('chrome', (Path('/Applications/Google Chrome.app'), 'google-chrome', 'google-chrome-stable')),
    ('msedge', (Path('/Applications/Microsoft Edge.app'), 'microsoft-edge', 'microsoft-edge-stable')),
    ('chromium', (Path('/Applications/Chromium.app'), 'chromium', 'chromium-browser')),
)
BROWSER_LABELS = {'chrome': 'Chrome', 'msedge': 'Edge', 'chromium': 'Chromium', 'chrome-beta': 'Chrome Beta', 'chrome-canary': 'Chrome Canary'}


def detect_system_browsers():
    """Installed system browsers Playwright can drive. Chromium is only a fallback."""
    found = []
    for channel, probes in BROWSER_PROBES:
        for probe in probes:
            if isinstance(probe, Path) and probe.exists():
                found.append(channel)
                break
            if isinstance(probe, str) and shutil.which(probe):
                found.append(channel)
                break
    return found


def driver_command():
    node = os.environ.get('KUPLO_NODE') or shutil.which('node')
    return [str(node), str(CLI)] if node and Path(node).is_file() and CLI.is_file() else []


def public_url(value):
    parsed = urlparse(str(value or ''))
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('请提供普通网页地址（http 或 https）')
    return str(value)


class BrowserWorkspace:
    def __init__(self, root: Path, cli=None, session='creatorops'):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.cli = driver_command() if cli is None else cli
        # Production probes the machine. An injected driver is a test double.
        self._probe_system_browser = cli is None
        self.focus_hook = None
        self.session = session
        self.lock = threading.RLock()
        self.commands = threading.RLock()
        self.window_probe = threading.Lock()
        self._window_state = None
        self._window_state_at = 0.0
        self.state = self.read('browser.json', {'state':'disconnected','tabs':[],'message':'使用浏览器中已登录的网站，无需逐个平台连接账号'})
        # A process restart does not mean an attach attempt is still running.
        if self.state['state'] in {'connecting','working'}:
            self.state['state']='disconnected'

    def read(self, name, default):
        try:return json.loads((self.root/name).read_text())
        except (OSError, ValueError):return default

    def write(self, name, data):
        path=self.root/name;tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));tmp.chmod(0o600);tmp.replace(path)

    def update(self, **values):
        with self.lock:
            self.state.update(values,updated=time.time())
            self.write('browser.json',self.state)
            return self.status()

    def invoke(self, action, args=(), timeout=35):
        if not self.cli:
            raise ValueError('浏览器组件尚未安装，请重新安装应用或完成开发依赖安装')
        result=subprocess.run([*self.cli, '-s='+self.session, action, *map(str,args), '--json'],cwd=self.root,
                              capture_output=True,text=True,timeout=timeout)
        output=(result.stdout or '').strip()
        try:
            parsed=json.loads(output)
        except ValueError:
            parsed=None
        if isinstance(parsed,dict):
            if parsed.get('isError') or parsed.get('error'):
                output = str(parsed.get('error') or '浏览器操作失败')
                if output.startswith(f"Browser '{self.session}' is not open"):
                    raise BrowserClosed(output)
                raise ValueError(output)
            # CLI responses use structured fields when available; older peers return text.
            text=parsed.get('text') or parsed.get('result') or parsed
            if isinstance(text,str):
                try:
                    structured=json.loads(text)
                except ValueError:
                    structured=None
                if isinstance(structured,dict) and isinstance(structured.get('snapshot'),dict):
                    text=structured
            if isinstance(text,dict) and isinstance(text.get('snapshot'),dict) and text['snapshot'].get('file'):
                snapshot=(self.root/text['snapshot']['file']).resolve()
                if snapshot.is_relative_to(self.root.resolve()) and snapshot.is_file():
                    output=json.dumps({k:v for k,v in text.items() if k!='snapshot'},ensure_ascii=False)+'\n### Snapshot\n'+snapshot.read_text()[:100000]
                else:raise ValueError('浏览器快照不可读取')
            else:output=text if isinstance(text,str) else json.dumps(text,ensure_ascii=False)
        if result.returncode:
            if output.startswith(f"Browser '{self.session}' is not open"):
                raise BrowserClosed(output)
            raise ValueError(output or (result.stderr or '')[-500:] or '浏览器暂时不可用')
        return output

    @staticmethod
    def parse_tabs(output):
        tabs=[]
        for line in output.splitlines():
            match=re.match(r'-\s*(\d+):\s*(\(current\))?\s*\[(.*?)\]\((.*?)\)',line)
            if match:
                tabs.append({'index':int(match[1]),'current':bool(match[2]),'title':match[3],'url':match[4]})
        # --json may return tab data under a structured key.
        if not tabs:
            try:
                parsed=json.loads(output)
                rows=parsed.get('tabs',[]) if isinstance(parsed,dict) else []
                for index,t in enumerate(rows):
                    tabs.append({'index':t.get('index',index),'current':bool(t.get('current')),'title':t.get('title',''),'url':t.get('url','')})
            except ValueError:pass
        return tabs

    def status(self, refresh=False):
        if refresh and self.cli and self.state['state'] not in {'connecting','working','waiting_for_user'}:
            try:
                with self.commands:output=self.invoke('tab-list',timeout=8)
                with self.lock:self.state.update(state='ready',tabs=self.parse_tabs(output),message='浏览器已就绪，助手可以使用当前网页')
            except (ValueError,subprocess.TimeoutExpired):
                with self.lock:
                    message = '网页任务会自动打开工作浏览器；也可以使用已登录的浏览器'
                    if self.state.get('mode') == 'existing' or self.state.get('disabled_by_user'):
                        message = '请先允许助手使用浏览器；网站登录仍在原网页完成'
                    self.state.update(state='disconnected',tabs=[],message=message)
        with self.lock:
            return {**self.state,'tabs':[dict(t) for t in self.state.get('tabs',[])],
                    'installed':bool(self.cli),'extension_help':EXTENSION_URL,'engine':'playwright'}

    def system_browsers(self):
        if not self._probe_system_browser:
            return ['chrome', 'msedge', 'chromium']
        return detect_system_browsers()

    def resolve_browser(self, requested):
        available = self.system_browsers()
        if requested in available or (requested in {'chrome-beta', 'chrome-canary'} and 'chrome' in available):
            return requested
        for name in ('chrome', 'msedge', 'chromium'):
            if name in available:
                return name
        return None

    def _reclaim_host(self):
        """Return the foreground to Kuplo. Quiet work must not leave Chrome key."""
        if self.focus_hook:
            self.focus_hook('quiet')
            return
        if os.environ.get('KUPLO_DESKTOP') != '1' or sys.platform != 'darwin':
            return
        subprocess.run(
            ['osascript', '-e', 'tell application id "com.kuplo.desktop" to activate'],
            timeout=3, capture_output=True, check=False,
        )

    def _place_beside_host(self):
        """Show the headed window beside Kuplo, then give the foreground back."""
        code = (
            'async (page) => { const session = await page.context().newCDPSession(page);'
            ' const {windowId} = await session.send("Browser.getWindowForTarget");'
            ' await session.send("Browser.setWindowBounds", {windowId, bounds:'
            ' {left:1100, top:48, width:980, height:760, windowState:"normal"}}); }'
        )
        try:
            self.invoke('run-code', [code], timeout=8)
        except (ValueError, subprocess.TimeoutExpired, BrowserClosed):
            pass
        if self.focus_hook:
            self.focus_hook('present')

    def _settle_focus(self, *, quiet):
        if quiet:
            self._reclaim_host()
        else:
            self._place_beside_host()
            self._reclaim_host()

    def _real_tabs(self, tabs=None):
        tabs = self.parse_tabs(self.invoke('tab-list', timeout=8)) if tabs is None else tabs
        return [tab for tab in tabs if str(tab.get('url') or '').startswith(('http://', 'https://'))]

    def _open_managed(self, channel, url, *, background=False):
        url = public_url(url)
        resolved = self.resolve_browser(channel)
        if self._probe_system_browser and not resolved:
            raise ValueError('没有找到 Chrome、Edge 或 Chromium。请先安装其中之一，再连接工作浏览器。')
        channel = resolved or channel
        profile = self.root / ('profile-' + channel)
        profile.mkdir(mode=0o700, exist_ok=True)
        # A brand-new profile must not restore a blank session. An existing
        # profile may restore its own login windows.
        # Playwright adds --disable-blink-features=AutomationControlled when it
        # launches Chrome. Google Chrome treats that switch as unsupported and
        # puts a warning bar on every page; --test-type keeps the bar (and the
        # separate "controlled by automated software" bar) out of the work
        # browser while leaving the automation flag in place.
        launch_args = ['--no-first-run', '--no-default-browser-check', '--test-type', '--window-size=980,760', '--window-position=1100,80']
        if (profile / 'Default' / 'Preferences').is_file():
            launch_args.append('--restore-last-session')
        self.write('browser-launch.config.json', {'browser': {'launchOptions': {
            'headless': False, 'args': launch_args}}})
        args = [url, '--browser=' + channel, '--headed', '--profile=' + str(profile),
                '--config=' + str(self.root / 'browser-launch.config.json')]
        self.invoke('open', args, timeout=90)
        if not self._real_tabs():
            try:
                self.invoke('close')
            except (ValueError, subprocess.TimeoutExpired):
                pass
            raise ValueError('工作浏览器没有打开收件箱页面，空白窗口已关闭。请填写收件箱网址后再连接。')
        self._settle_focus(quiet=background)
        return channel

    def connect(self, body, *, wait=False):
        requested=body.get('browser') or 'chrome'
        if requested not in {'chrome','msedge','chrome-beta','chrome-canary','chromium'}:
            raise ValueError('请选择 Chrome、Edge 或 Chromium')
        mode = body.get('mode', 'existing')
        if mode not in {'existing', 'managed'}:
            raise ValueError('请选择可用的浏览器接入方式')
        channel = self.resolve_browser(requested) if mode == 'managed' else requested
        if mode == 'managed' and not channel:
            raise ValueError('没有找到 Chrome、Edge 或 Chromium。请先安装其中之一，再连接工作浏览器。')
        background = mode == 'managed' and bool(body.get('background', self.state.get('background_preference', True)))
        raw_url = str(body.get('url') or '').strip()
        endpoint=body.get('endpoint') if mode == 'existing' else None
        if endpoint:
            parsed=urlparse(endpoint)
            if parsed.hostname not in {'127.0.0.1','localhost','::1'} or parsed.scheme not in {'http','https','ws','wss'}:
                raise ValueError('仅支持本机浏览器调试地址')
        with self.lock:
            if self.state['state'] in {'connecting','working'}:return self.status()
            if self.state['state'] in {'ready', 'waiting_for_user'}:
                raise ValueError('当前浏览器会话仍在使用中')
            if mode == 'managed' and raw_url in {'', 'about:blank'}:
                return self.update(state='disconnected', browser=channel, mode='managed', tabs=[],
                                   disabled_by_user=False, background=background, background_preference=background,
                                   message=f'已找到 {BROWSER_LABELS.get(channel, channel)}。填写收件箱网址后才会打开工作浏览器。')
            message = '正在打开工作浏览器' if mode == 'managed' else '请在浏览器里选择允许助手使用的页面'
            self.update(state='connecting', message=message, browser=channel, mode=mode, detail=None,
                        disabled_by_user=False, background=background, background_preference=background)
        start_url = public_url(raw_url) if mode == 'managed' else None
        def attach():
            try:
                with self.commands:
                    used = channel
                    if mode == 'managed':
                        try:
                            opened = self._open_managed(channel, start_url, background=background)
                        except (OSError, ValueError, subprocess.TimeoutExpired) as first:
                            fallback = next((name for name in ('chrome', 'msedge', 'chromium')
                                             if name != channel and name in self.system_browsers()), None)
                            if '空白' in str(first) or not fallback or not self._probe_system_browser:
                                raise
                            opened = self._open_managed(fallback, start_url, background=background)
                        used = opened if isinstance(opened, str) and opened else channel
                    else:
                        target = '--cdp='+endpoint if endpoint else '--extension='+requested
                        self.invoke('attach', [target], timeout=90)
                    tabs=self.parse_tabs(self.invoke('tab-list'))
                note = '已接入你选择的浏览器。登录状态仍在原网页。'
                if mode == 'managed':
                    note = '工作浏览器已打开收件箱页面，窗口留在旁边，不会盖住 Kuplo。需要登录时会把页面放到主窗口旁。'
                    if used != requested:
                        note = f'这台电脑没有 {BROWSER_LABELS.get(requested, requested)}，已改用 {BROWSER_LABELS.get(used, used)}。' + note
                self.update(state='ready',tabs=tabs,browser=used,message=note,detail=None)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                message = ('工作浏览器打开失败。请确认 Chrome、Edge 或 Chromium 已安装，然后用收件箱网址重试。'
                           if mode == 'managed' else
                           '无法接入现有浏览器。可以打开工作浏览器，或安装 Playwright 扩展后重试。')
                if '空白' in str(error):
                    message = str(error)
                self.update(state='disconnected', tabs=[], message=message, detail=str(error)[:500])
        if wait:
            attach()
        else:
            threading.Thread(target=attach,daemon=True).start()
        return self.status()

    def _relaunch_managed(self, background, *, url=None):
        status = self.status()
        closed = False
        try:
            tabs = self.parse_tabs(self.invoke('tab-list', timeout=8))
        except ValueError as error:
            if not re.search(r'\bis not open\b', str(error), re.IGNORECASE):
                raise
            tabs, closed = status.get('tabs', []), True
        urls = [t['url'] for t in tabs if str(t.get('url') or '').startswith(('https://', 'http://'))]
        selected = next((t['url'] for t in tabs if t['current']), None)
        if url:
            url = public_url(url)
            if url not in urls:
                urls.append(url)
            selected = url
        if not urls:
            raise ValueError('没有可恢复的收件箱页面，不会打开空白窗口。')
        if not closed:
            self.invoke('close')
        try:
            self._open_managed(status['browser'], urls[0], background=background)
            opened = self.parse_tabs(self.invoke('tab-list', timeout=8))
            # Chrome may already have restored tabs. Add only missing instances.
            needed = {}
            for value in urls:
                needed[value] = needed.get(value, 0) + 1
                if sum(t['url'] == value for t in opened) < needed[value]:
                    self.invoke('tab-new', [value])
                    opened = self.parse_tabs(self.invoke('tab-list', timeout=8))
            counts = {}
            for tab in opened:
                counts[tab['url']] = counts.get(tab['url'], 0) + 1
            for tab in reversed(opened):
                value = tab['url']
                if (value in needed or value == 'about:blank') and counts[value] > needed.get(value, 0):
                    self.invoke('tab-close', [str(tab['index'])])
                    counts[value] -= 1
            opened = self.parse_tabs(self.invoke('tab-list', timeout=8))
            active = next((t for t in opened if t['url'] == selected), None)
            if active:
                self.invoke('tab-select', [str(active['index'])])
            tabs = self.parse_tabs(self.invoke('tab-list', timeout=8))
        except Exception:
            if status['state'] != 'waiting_for_user':
                self.update(state='disconnected', tabs=[])
            raise
        return self.update(background=bool(background), tabs=tabs)

    def set_background(self, background):
        if not isinstance(background, bool):
            raise ValueError('请选择是否后台运行')
        with self.commands:
            status = self.status()
            if status.get('mode') != 'managed' or status['state'] != 'ready' or status.get('owner'):
                raise ValueError('请在工作浏览器空闲后切换后台模式，正在进行的任务会继续保留')
            if bool(status.get('background')) != bool(background):
                if background:
                    self._reclaim_host()
                else:
                    self._place_beside_host()
            return self.update(background=bool(background), background_preference=bool(background),
                               message='工作浏览器留在旁边，Kuplo 保持在前面' if background else '登录或查看网页的窗口已放到 Kuplo 旁边')

    def command(self, body):
        action=body.get('action');args=body.get('args') or []
        counts={'snapshot':(0,1),'tab-list':(0,0),'tab-select':(1,1),'goto':(1,1),'tab-new':(0,1),
                'click':(1,2),'fill':(2,2),'press':(1,1),'hover':(1,1),'select':(2,2),
                'go-back':(0,0),'go-forward':(0,0),'reload':(0,0),'find':(1,1),'eval':(1,2),
                'type':(1,1),'type-human':(2,2)}
        if action not in counts or not isinstance(args,list) or not counts[action][0]<=len(args)<=counts[action][1]:
            raise ValueError('不支持的浏览器操作或参数')
        if not all(isinstance(a,str) and not a.startswith('--') for a in args):
            raise ValueError('浏览器参数格式不正确')
        if action in {'goto','tab-new'} and args:public_url(args[0])
        with self.commands:
            actor=body.get('chat_id')
            if self.state['state']=='waiting_for_user':raise ValueError('正在等待用户完成网页操作，请先交还控制')
            if self.state['state']!='ready':raise ValueError('浏览器尚未就绪，请先允许使用浏览器')
            if self.state.get('owner') and self.state['owner']!=actor:raise ValueError('浏览器正在由另一个任务使用，请先完成或停止该任务')
            if actor:self.update(owner=actor)
            if self.state['state']=='waiting_for_user':raise ValueError('正在等待用户完成网页操作，请先交还控制')
            if self.state['state']!='ready':raise ValueError('浏览器尚未就绪，请先允许使用浏览器')
            if actor and self.state.get('mode') == 'managed' and not self.state.get('background'):
                self._reclaim_host()
                self.update(background=True, background_preference=True)
            self.update(state='working',message='助手正在操作网页')
            try:
                output=self.type_human(*args) if action=='type-human' else self.invoke(action,args)
                tabs=self.parse_tabs(output)
                if not tabs:
                    tabs=self.parse_tabs(self.invoke('tab-list',timeout=8))
                with self.lock:
                    if self.state['state']!='waiting_for_user':self.update(state='ready',tabs=tabs,message='网页操作完成')
                return {'ok':True,'output':output,'browser':self.status()}
            except BrowserClosed as error:
                message = '浏览器窗口已关闭，请重新接入后查看网页再继续'
                if self.state.get('mode') == 'managed':
                    message = '工作浏览器已关闭，助手可以用原登录环境重新打开'
                self.update(state='disconnected', tabs=[], message=message)
                raise ValueError(message) from error
            except Exception:
                with self.lock:
                    if self.state['state']!='waiting_for_user':self.update(state='ready',message='网页操作未完成，可以查看当前页面后继续')
                raise

    def type_human(self, ref, text):
        """Type like a person: focus, pause, then short bursts at a natural pace.
        Newlines become Shift+Enter so multi-line messages stay one message."""
        text=str(text).replace('\r\n','\n').replace('\r','\n')
        self.invoke('click',[ref])
        time.sleep(random.uniform(0.6,1.6))
        for i,line in enumerate(text.split('\n')):
            if i:
                self.invoke('press',['Shift+Enter'])
                time.sleep(random.uniform(0.3,0.9))
            for chunk in re.findall(r'\S+\s*|\s+',line):
                self.invoke('type',[chunk])
                # ~6–10 characters a second, longer pauses after punctuation.
                pause=len(chunk)/random.uniform(6,10)
                if re.search(r'[.,!?;:，。！？；：]\s*$',chunk):pause+=random.uniform(0.25,0.8)
                time.sleep(min(pause,2.5))
        time.sleep(random.uniform(0.4,1.2))
        return f'已输入 {len(text)} 个字符'

    def release_owner(self, actor):
        with self.commands:
            if self.state['state']!='waiting_for_user' and self.state.get('owner')==actor:self.update(owner=None)

    def handoff(self, body):
        url=body.get('url')
        if url:public_url(url)
        with self.commands:
            if self.state.get('owner') and self.state['owner']!=body.get('chat_id'):raise ValueError('请从正在使用浏览器的任务发起交接')
            if not url:
                try:
                    tabs=self.parse_tabs(self.invoke('tab-list',timeout=8))
                    current=next((tab.get('url') for tab in tabs if tab.get('current')),None)
                    url=public_url(current) if current else None
                except (ValueError,subprocess.TimeoutExpired):
                    url=None
            return self.update(state='waiting_for_user',message=str(body.get('reason') or '请在网页完成登录或验证，完成后交还助手'),handoff_url=url,handoff_chat=body.get('chat_id'),handoff_task=body.get('task_id'),owner=body.get('chat_id') or self.state.get('owner'))

    def observe_setup_page(self, expected, script, *, url=None):
        """Read a setup login page without switching tabs or taking user control."""
        if not self.commands.acquire(blocking=False):return None
        try:
            if expected is None:
                status=self.status()
                if status['state']!='ready' or status.get('owner'):return None
                target=public_url(url)
            else:
                status=self._current_handoff(expected)
                if status.get('handoff_chat') or not str(status.get('handoff_task','')).startswith('inbox-setup:'):return None
                target=status.get('handoff_url')
            tabs=self.parse_tabs(self.invoke('tab-list',timeout=4))
            if not tabs or not target:return None
            matches=[tab for tab in tabs if tab.get('url')==target]
            if not matches:return {'closed':True}
            if any(tab.get('current') for tab in matches):
                return {'output':self.invoke('eval',[script],timeout=4)}
            # Read the background tab through its page object, without focus,
            # navigation, clicks or switching the user's current tab.
            code=('async (page) => { const target=page.context().pages().find(p=>p.url()==='+json.dumps(target)+'); '
                  'if(!target)return {kind:"closed"}; return await target.evaluate('+script+'); }')
            return {'output':self.invoke('run-code',[code],timeout=4)}
        except BrowserClosed:return {'closed':True}
        except (ValueError,subprocess.TimeoutExpired):return None
        finally:self.commands.release()

    def clear_setup_handoff(self, expected):
        with self.commands:
            try:status=self._current_handoff(expected)
            except ValueError:return False
            if status.get('handoff_chat') or not str(status.get('handoff_task','')).startswith('inbox-setup:'):return False
            self.update(state='ready',owner=None,handoff_url=None,handoff_task=None,handoff_chat=None,message='可以继续搭建收件箱')
            return True

    def _current_handoff(self, expected):
        handoff = self.status()
        if handoff['state'] != 'waiting_for_user':
            raise ValueError('当前没有需要交还的浏览器任务')
        if expected is not None and (
            expected.get('chat_id') != handoff.get('handoff_chat')
            or expected.get('task_id') != handoff.get('handoff_task')
        ):
            raise ValueError('交接任务已变化，请刷新后确认')
        return handoff

    def reopen_handoff(self, expected):
        with self.commands:
            status = self.status()
            parked = status.get('parked_handoffs', [])
            restoring = status['state'] != 'waiting_for_user'
            if restoring:
                handoff = next((item for item in parked if self._matches_handoff(item, expected)), None)
                if handoff is None or status['state'] not in {'ready', 'disconnected'} or status.get('owner'):
                    raise ValueError('暂时无法打开这个验证任务，请在当前任务结束后重试。')
            else:
                handoff = self._current_handoff(expected)
            mode = handoff.get('mode', status.get('mode'))
            browser = handoff.get('browser', status.get('browser'))
            if mode not in {'managed','existing'} or status.get('mode') != mode or status.get('browser') != browser:
                raise ValueError('请在原浏览器窗口继续处理交接')
            url = handoff.get('handoff_url')
            if not url:
                raise ValueError('这项交接没有验证网址，请回到原任务重新打开需要处理的网页')
            url = public_url(url)
            if mode=='managed' and status.get('background'):
                try:
                    self.invoke('tab-list', timeout=8)
                except (ValueError, subprocess.TimeoutExpired) as error:
                    if not re.search(r'\bis not open\b', str(error), re.IGNORECASE) and not isinstance(error, subprocess.TimeoutExpired):
                        raise
                    self._relaunch_managed(False, url=url)
                self.update(background=False)
            try:
                output = self.invoke('tab-list', timeout=8)
            except ValueError as error:
                if not re.search(r"\bis not open\b", str(error), re.IGNORECASE):
                    raise
                if mode!='managed':raise ValueError('原浏览器未连接，请先重新接入后打开验证页')
                self._open_managed(browser, url)
                output = self.invoke('tab-list', timeout=8)
            else:
                if url:
                    tabs = self.parse_tabs(output)
                    tab = next((tab for tab in tabs if tab['url'] == url), None)
                    if tab:
                        self.invoke('tab-select', [str(tab['index'])])
                    else:
                        self.invoke('tab-new', [public_url(url)])
                    output = self.invoke('tab-list', timeout=8)
            self._place_beside_host()
            self._reclaim_host()
            if restoring:
                return self.update(
                    state='waiting_for_user', tabs=self.parse_tabs(output), owner=handoff['handoff_chat'],
                    parked_handoffs=[item for item in parked if item is not handoff],
                    **{key: handoff[key] for key in ('handoff_chat', 'handoff_task', 'handoff_url', 'message')},
                )
            return self.update(tabs=self.parse_tabs(output))

    @staticmethod
    def _matches_handoff(handoff, expected):
        return (
            expected.get('chat_id') == handoff.get('handoff_chat')
            and expected.get('task_id') == handoff.get('handoff_task')
        )

    def park_handoff(self, expected):
        with self.commands:
            handoff = self._current_handoff(expected)
            if not handoff.get('handoff_chat') or not handoff.get('handoff_task'):
                raise ValueError('此交接没有可恢复的会话')
            parked = [
                {key: handoff[key] for key in ('handoff_chat', 'handoff_task', 'handoff_url', 'message', 'mode', 'browser') if key in handoff},
                *handoff.get('parked_handoffs', []),
            ]
            return self.update(
                state='ready', owner=None, parked_handoffs=parked,
                message='已保存待处理的交接，可以继续其他任务。',
                handoff_url=None, handoff_chat=None, handoff_task=None,
            )

    def resume(self, expected=None, dispatch=None):
        with self.commands:
            status = self.status()
            parked = status.get('parked_handoffs', [])
            if status['state'] == 'waiting_for_user' or expected is None:
                handoff = self._current_handoff(expected)
            else:
                handoff = next((item for item in parked if self._matches_handoff(item, expected)), None)
                if handoff is None or status['state'] != 'ready' or status.get('owner'):
                    raise ValueError('浏览器暂时无法恢复该交接，请在当前任务结束后重试。')
                parked = [item for item in parked if item is not handoff]
            mode = handoff.get('mode', status.get('mode'))
            browser = handoff.get('browser', status.get('browser'))
            if mode != status.get('mode') or browser != status.get('browser'):
                raise ValueError('请在原浏览器窗口继续处理交接')
            if status.get('mode') == 'managed' and not status.get('background'):
                self._reclaim_host()
                self.update(background=True, background_preference=status.get('background_preference', True))
            try:
                tabs = self.parse_tabs(self.invoke('tab-list', timeout=8))
            except ValueError as error:
                if status.get('mode') != 'managed' or not re.search(r'\bis not open\b', str(error), re.IGNORECASE):
                    raise
                # Restarts can retain a valid human handoff after the driver exited.
                # Reopen the same managed profile before returning control.
                self._relaunch_managed(True, url=handoff.get('handoff_url'))
                tabs = self.parse_tabs(self.invoke('tab-list', timeout=8))
            original = handoff.get('handoff_chat')
            chat = dispatch(original, handoff.get('handoff_task'), handoff.get('handoff_url')) if dispatch and original else None
            result = self.update(
                state='ready', tabs=tabs, owner=original or status.get('owner'),
                parked_handoffs=parked, message='控制已交还',
                handoff_url=None, handoff_chat=None, handoff_task=None,
            )
            if chat:
                result['agent_chat'] = chat['id']
            return result

    def open_page_for_user(self, url, *, task_id, reason):
        """Explicit human action: expose the saved page, never type or send."""
        url=public_url(url)
        with self.commands:
            status=self.status()
            if status['state'] not in {'ready','disconnected'} or status.get('owner'):
                raise ValueError('浏览器还有正在处理的任务，请先完成或交还当前网页')
            if status['state']=='disconnected':
                if status.get('mode')=='existing':raise ValueError('请先重新连接原浏览器，再打开这条私信')
                self.connect({'mode':'managed','browser':status.get('browser') or 'chrome','url':url,'background':False},wait=True)
            elif status.get('mode')=='managed' and status.get('background'):
                self.update(background=False)
            tabs=self.parse_tabs(self.invoke('tab-list',timeout=8))
            target=next((tab for tab in tabs if tab['url']==url),None)
            self.invoke('tab-select',[str(target['index'])]) if target else self.invoke('tab-new',[url])
            self._place_beside_host()
            self._reclaim_host()
            self.update(tabs=self.parse_tabs(self.invoke('tab-list',timeout=8)))
            return self.handoff({'chat_id':None,'task_id':task_id,'url':url,'reason':reason})

    def _http_tabs(self, status=None):
        status = self.status() if status is None else status
        return [tab for tab in status.get('tabs') or [] if str(tab.get('url') or '').startswith(('http://', 'https://'))]

    @staticmethod
    def _window_bounds(bounds):
        limits = {'left': (-100000, 100000), 'top': (-100000, 100000),
                  'width': (1, 20000), 'height': (1, 20000)}
        if not isinstance(bounds, dict) or any(
                type(bounds.get(key)) not in (int, float) or not low <= bounds[key] <= high
                for key, (low, high) in limits.items()):
            raise ValueError('浏览器窗口位置无效')
        return {key: int(bounds[key]) for key in limits}

    def open_or_present(self, bounds):
        """Open the last work browser again when the toolbar asks for it."""
        bounds = self._window_bounds(bounds)
        state = self.status()
        if state['state'] in {'connecting', 'working'}:
            return {'ok': False, 'message': '工作浏览器正在打开，请稍后再点一次。'}
        alive = False
        if state['state'] in {'ready', 'waiting_for_user'}:
            if not self.commands.acquire(blocking=False):
                return {'ok': False, 'message': '助手正在操作网页，请稍后再打开浏览器。'}
            try:
                alive = bool(self._real_tabs())
            except (ValueError, subprocess.TimeoutExpired):
                alive = False
            finally:
                self.commands.release()
        if alive:
            return self.present_beside(bounds)
        saved = self._http_tabs(state)
        if not saved:
            # The status poll clears the live tab list as soon as the browser quits,
            # so fall back to the pages saved while the window was still open.
            record = self.read('browser.json', {})
            if record.get('mode') == 'managed' and not record.get('disabled_by_user'):
                saved = self._http_tabs(record)
        if state.get('mode') != 'managed' or not saved:
            return {'ok': False, 'message': '还没有连接工作浏览器，请先在设置中连接。'}
        if not self.commands.acquire(blocking=False):
            return {'ok': False, 'message': '助手正在操作网页，请稍后再打开浏览器。'}
        try:
            selected = next((tab['url'] for tab in saved if tab.get('current')), saved[0]['url'])
            self._relaunch_managed(False, url=selected)
            # The relaunch keeps the previous state (often disconnected); presenting
            # requires a connected state, so mark the reopened window ready.
            self.update(state='ready', message='浏览器已就绪，助手可以使用当前网页')
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            return {'ok': False, 'message': str(error)[:200] or '工作浏览器重新打开失败，请稍后重试。'}
        finally:
            self.commands.release()
        first = self.present_beside(bounds)
        if not first.get('ok'):
            return first
        # A freshly launched window can settle back into a minimized state right
        # after its first reveal, so present once more once the window has shown.
        time.sleep(1.0)
        return self.present_beside(bounds)

    def present_beside(self, bounds):
        """Reveal only the connected browser window; keep task ownership intact."""
        bounds = self._window_bounds(bounds)
        state = self.status()
        if state['state'] not in {'ready', 'working', 'waiting_for_user'} or not self._http_tabs(state):
            return {'ok': False, 'message': '还没有连接工作浏览器，请先在设置中连接。'}
        if not self.commands.acquire(blocking=False):
            return {'ok': False, 'message': '助手正在操作网页，请稍后再打开浏览器。'}
        try:
            target = json.dumps(bounds)
            script = (
                'async (page) => { const session = await page.context().newCDPSession(page);'
                ' try { const info = await session.send("Browser.getWindowForTarget");'
                ' const {windowId} = info; const target = ' + target + ';'
                ' if ((info.bounds || {}).windowState !== "normal") {'
                '  await session.send("Browser.setWindowBounds", {windowId, bounds:{windowState:"normal"}});'
                '  await new Promise(resolve => setTimeout(resolve, 300));'
                ' }'
                ' for (let attempt = 0; attempt < 3; attempt++) {'
                '  await session.send("Browser.setWindowBounds", {windowId, bounds:target});'
                '  const check = (await session.send("Browser.getWindowForTarget")).bounds || {};'
                '  if (check.windowState === "normal" && Math.abs(check.left - target.left) <= 2'
                '   && Math.abs(check.top - target.top) <= 2 && Math.abs(check.width - target.width) <= 2'
                '   && Math.abs(check.height - target.height) <= 2) break;'
                '  await new Promise(resolve => setTimeout(resolve, 150));'
                ' }'
                ' await session.send("Page.bringToFront"); } finally { await session.detach(); } }'
            )
            self.invoke('run-code', [script], timeout=10)
            self._remember_window(exists=True, minimized=False)
            self._reclaim_host()
            self.update(background=False)
            return {'ok': True}
        except (ValueError, subprocess.TimeoutExpired):
            return {'ok': False, 'message': '当前工作浏览器已关闭或暂时无法显示，请重新连接。'}
        finally:
            self.commands.release()

    def _remember_window(self, *, exists, minimized):
        with self.lock:
            self._window_state = {'ok': True, 'exists': exists, 'minimized': minimized}
            self._window_state_at = time.monotonic()

    def window_state(self):
        """Report the connected browser window so the toolbar can toggle it."""
        state = self.status()
        if state['state'] not in {'ready', 'working', 'waiting_for_user'} or not self._http_tabs(state):
            return {'ok': True, 'exists': False, 'minimized': False}
        with self.lock:
            cached = dict(self._window_state) if self._window_state else None
            fresh = time.monotonic() - self._window_state_at < 2
        if cached and fresh:
            return cached
        if not self.window_probe.acquire(blocking=False):
            # A probe already in flight; never block a click behind it.
            return cached or {'ok': True, 'exists': True, 'minimized': False}
        try:
            script = (
                'async (page) => { const session = await page.context().newCDPSession(page);'
                ' try { const info = await session.send("Browser.getWindowForTarget");'
                ' return {windowId: info.windowId, windowState: (info.bounds || {}).windowState || "normal"}; }'
                ' finally { await session.detach(); } }'
            )
            output = self.invoke('run-code', [script], timeout=8).strip()
            start, end = output.find('{'), output.rfind('}')
            try:
                payload = json.loads(output[start:end + 1]) if 0 <= start < end else {}
            except ValueError:
                payload = {}
            minimized = payload.get('windowState') == 'minimized'
            self._remember_window(exists=True, minimized=minimized)
            return {'ok': True, 'exists': True, 'minimized': minimized}
        except BrowserClosed:
            self._remember_window(exists=False, minimized=False)
            return {'ok': True, 'exists': False, 'minimized': False}
        except (ValueError, subprocess.TimeoutExpired):
            return {'ok': False}
        finally:
            self.window_probe.release()

    def minimize_window(self):
        """Minimize only the connected browser window; keep task state untouched."""
        state = self.status()
        if state['state'] not in {'ready', 'working', 'waiting_for_user'} or not self._http_tabs(state):
            return {'ok': False, 'message': '还没有连接工作浏览器，请先在设置中连接。'}
        if not self.commands.acquire(blocking=False):
            return {'ok': False, 'message': '助手正在操作网页，请稍后再试。'}
        try:
            script = (
                'async (page) => { const session = await page.context().newCDPSession(page);'
                ' try { const {windowId} = await session.send("Browser.getWindowForTarget");'
                ' await session.send("Browser.setWindowBounds", {windowId, bounds:{windowState:"minimized"}});'
                ' return {windowId, windowState: "minimized"}; } finally { await session.detach(); } }'
            )
            self.invoke('run-code', [script], timeout=8)
            self._remember_window(exists=True, minimized=True)
            return {'ok': True, 'exists': True, 'minimized': True}
        except (ValueError, subprocess.TimeoutExpired):
            return {'ok': False, 'message': '当前工作浏览器已关闭或暂时无法最小化，请重新连接。'}
        finally:
            self.commands.release()

    def disconnect(self):
        with self.commands:
            if self.cli and self.state['state'] != 'disconnected':
                self.invoke('close' if self.state.get('mode') == 'managed' else 'detach')
        return self.update(state='disconnected',tabs=[],disabled_by_user=True,
                           message='已停止使用浏览器，原网页和登录状态保留')

    def record_thread(self, body):
        url=public_url(body.get('url'));host=urlparse(url).hostname.removeprefix('www.')
        platform={'twitter.com':'x','x.com':'x','instagram.com':'instagram','youtube.com':'youtube','tiktok.com':'tiktok','xiaohongshu.com':'xiaohongshu'}.get(host,host)
        recipient=str(body.get('recipient') or '').strip()
        if not recipient:raise ValueError('请先从网页核实会话对象')
        messages=body.get('messages')
        if not isinstance(messages,list):raise ValueError('需要网页实际读到的消息列表')
        for message in messages:
            if not isinstance(message,dict) or message.get('from') not in {'creator','studio'} or not isinstance(message.get('text'),str):
                raise ValueError('消息需要明确的发件方向和正文')
        cid='web-'+hashlib.sha256((url+'\n'+recipient).encode()).hexdigest()[:20]
        revision=transcript_digest(messages, sort_keys=True, length=24)
        with self.lock:
            saved=self.read('threads.json',{});previous=saved.get(cid,{})
            same=previous.get('revision')==revision
            prior_messages = previous.get('messages', [])
            added_messages = messages[len(prior_messages):] if messages[:len(prior_messages)] == prior_messages else []
            sent_texts = {message['text'] for message in added_messages if message['from'] == 'studio'}
            draft = previous.get('draft')
            if draft and draft['text'] in sent_texts:
                draft = None
            status = previous.get('status', 'new')
            if not same:
                status = 'new'
                if draft:
                    status = 'draft_ready'
                elif messages and messages[-1]['from'] == 'studio':
                    status = 'waiting'
            thread={**previous,'id':cid,'url':url,'platform':platform,'handle':recipient,'name':recipient,'source':'browser',
                    'messages':messages,'revision':revision,'updatedAt':revision,'observedAt':time.time(),
                    'last':messages[-1]['text'] if messages else '',
                    'status':status, 'draft':draft}
            pending = previous.get('sendTask')
            if (pending and pending['state'] != 'confirmed'
                    and pending['revision'] == previous['revision'] and pending['text'] in sent_texts):
                thread['sendTask'] = {**pending, 'state': 'confirmed'}
                confirmed_at = datetime.now(timezone.utc).isoformat(timespec='milliseconds')
                thread['confirmedSends'] = [*previous.get('confirmedSends', [])[-199:], confirmed_at]
                review_id = pending.get('outreach_review_id')
                if review_id:
                    thread['confirmedOutreach'] = {
                        **previous.get('confirmedOutreach', {}),
                        review_id: {'at': confirmed_at, 'text': pending['text']},
                    }
            saved[cid]=thread;self.write('threads.json',saved)
        return thread

    def threads(self):
        with self.lock:return list(self.read('threads.json',{}).values())

    def send_events(self):
        return [
            {'event': 'message_sent', 'at': at, 'conversation_id': thread['id'],
             'recipient': thread['handle'], 'platform': thread['platform']}
            for thread in self.threads() for at in thread.get('confirmedSends', [])
        ]

    def thread(self, cid):
        with self.lock:thread=self.read('threads.json',{}).get(cid)
        if not thread:raise ValueError('网页会话不存在，请先让助手读取当前网页')
        return thread

    def save_reply(self, body):
        with self.lock:
            saved=self.read('threads.json',{});thread=saved.get(body.get('id'))
            if not thread:raise ValueError('网页会话不存在')
            text=reply_text(body.get('text'), empty_error='回复不能为空')
            if body.get('revision') and body['revision']!=thread['revision']:raise ValueError('网页会话已更新，请重新审核')
            set_draft(thread, text, chat_id=body.get('chat_id'))
            self.write('threads.json',saved);return thread

    def queue_send(self, body, dispatch, *, preflight, outreach_review=None, can_retry=None):
        with self.lock:
            saved=self.read('threads.json',{});thread=saved.get(body.get('id'))
            if not thread or body.get('revision')!=thread['revision']:raise ValueError('会话已更新，请查看最新网页后重新审核')
            text=reply_text(body.get('text'), empty_error='回复不能为空')
            pending=thread.get('sendTask') or {}
            same_revision = pending.get('revision') == thread['revision']
            retry = same_revision and can_retry and can_retry(pending)
            if same_revision and not retry:
                if pending.get('text')!=text:raise ValueError('该会话已有发送任务，请先查看原任务再修改回复')
                if pending.get('id'):return {'ok':True,'status':'working','agent_chat':pending['id']}
                raise ValueError('上一项发送状态尚未确认，请先查看网页，不要重复发送')
            preflight()
            previous_draft = thread.get('draft') or {}
            set_draft(thread, text)
            thread['sendTask']={'id':None,'text':text,'revision':thread['revision'],'state':'preparing'}
            if outreach_review and previous_draft == outreach_review['draft']:
                thread['sendTask']['outreach_review_id'] = outreach_review['id']
            elif retry and pending.get('outreach_review_id'):
                thread['sendTask']['outreach_review_id'] = pending['outreach_review_id']
            self.write('threads.json',saved)
            try:chat=dispatch(thread,text)
            except Exception:
                thread['sendTask']['state']='unknown';self.write('threads.json',saved);raise
            thread['sendTask'].update(id=chat['id'],state='working')
            if chat.get('turn_id'):
                thread['sendTask']['turn_id'] = chat['turn_id']
            self.write('threads.json',saved)
            return {'ok':True,'status':'working','agent_chat':chat['id']}

    def resolve(self, cid):
        with self.lock:
            saved=self.read('threads.json',{});thread=saved.get(cid)
            if not thread:raise ValueError('网页会话不存在')
            thread.update(status='done',draft=None);self.write('threads.json',saved)
            return {'ok':True,'status':'done'}
