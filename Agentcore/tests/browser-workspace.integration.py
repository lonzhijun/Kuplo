"""Verify real Playwright CDP reuse on a disposable local browser; no social account."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
from unittest.mock import patch

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--core', type=Path, default=Path(__file__).resolve().parents[1])
CORE = parser.parse_args().core.resolve()
sys.path.insert(0,str(CORE/'console'))
from browser_workspace import BrowserWorkspace

HTML=b'''<!doctype html><title>Local website inbox</title><h1>Website inbox</h1><label>Reply <input aria-label="Reply"></label><button onclick="document.querySelector('output').textContent=document.querySelector('input').value">Save draft</button><output></output>'''
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(HTML)

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    site=f'http://127.0.0.1:{server.server_port}'
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    script=root/'browser.mjs'
    script.write_text('import {chromium} from '+json.dumps(str(CORE/'browser/node_modules/playwright/index.mjs'))+';\n'+
        'const context=await chromium.launchPersistentContext('+json.dumps(str(root/'profile'))+',{channel:"chrome",headless:true,args:["--remote-debugging-port='+str(port)+'"]});\n'+
        'const page=context.pages()[0];await page.goto('+json.dumps(site+'/inbox')+');await page.evaluate(()=>localStorage.setItem("fixture-session","existing-login-marker"));\n'+
        'await new Promise(resolve=>process.on("SIGTERM",resolve));await context.close();\n')
    process=subprocess.Popen(['node',str(script)],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    endpoint=f'http://127.0.0.1:{port}'
    browser=BrowserWorkspace(root/'workflow',session='creatorops-proof-'+str(process.pid))
    try:
        deadline=time.time()+20
        while time.time()<deadline:
            if process.poll() is not None:raise RuntimeError(process.stderr.read().decode()[-1000:])
            try:
                with urlopen(endpoint+'/json/version',timeout=1):break
            except Exception:time.sleep(.1)
        else:raise RuntimeError('Disposable browser did not start')
        browser.connect({'endpoint':endpoint})
        deadline=time.time()+30
        while time.time()<deadline and browser.status()['state']=='connecting':time.sleep(.1)
        assert browser.status()['state']=='ready',browser.status()
        assert any(t['url']==site+'/inbox' for t in browser.status()['tabs']),browser.status()
        session=browser.command({'action':'eval','args':['() => localStorage.getItem("fixture-session")']})
        assert 'existing-login-marker' in session['output'],session
        snapshot=browser.command({'action':'snapshot'})['output']
        def ref(text,role,name):
            def walk(node):
                if isinstance(node,dict):
                    if node.get('role')==role and node.get('name')==name:return node.get('ref')
                    for child in node.values():
                        found=walk(child)
                        if found:return found
                if isinstance(node,list):
                    for child in node:
                        found=walk(child)
                        if found:return found
            return walk(json.loads(text))
        reply=ref(snapshot,'textbox','Reply')
        assert reply,snapshot
        browser.command({'action':'fill','args':[reply,'Saved through the existing browser']})
        snapshot=browser.command({'action':'snapshot'})['output']
        button=ref(snapshot,'button','Save draft')
        assert button,snapshot
        browser.command({'action':'click','args':[button]})
        changed=browser.command({'action':'eval','args':['() => document.querySelector("output").textContent']})
        assert 'Saved through the existing browser' in changed['output'],changed
        snapshot=browser.command({'action':'snapshot'})['output']
        assert 'Saved through the existing browser' in snapshot,snapshot
        browser.handoff({'reason':'Local manual takeover fixture'})
        try:browser.command({'action':'snapshot'});raise AssertionError('Commands continued during takeover')
        except ValueError:pass
        browser.resume();browser.disconnect()
        with urlopen(endpoint+'/json/version',timeout=2) as response:assert response.status==200
        print('PASS real Playwright CDP: reused tab and login marker, read snapshot, filled and clicked local page, paused for user, resumed, detached without closing browser')

        managed = BrowserWorkspace(root / 'managed', session=f'creatorops-managed-proof-{process.pid}')
        invoke = managed.invoke
        handoff_url = site + '/verify'
        ids = {'chat_id': 'fixture-chat', 'task_id': 'fixture-operation'}
        # Use the real driver and persistent profile without interrupting the live Chrome window.
        def headless(action, args=(), timeout=35):
            return invoke(action, [arg for arg in args if arg != '--headed'], timeout=timeout)

        with patch.object(managed, 'invoke', side_effect=headless):
            try:
                managed.connect({'mode': 'managed', 'url': site + '/inbox'})
                deadline = time.time() + 30
                while time.time() < deadline and managed.status()['state'] == 'connecting':
                    time.sleep(.1)
                assert managed.status()['state'] == 'ready', managed.status()
                managed.command({'action': 'eval', 'args': [
                    '() => localStorage.setItem("fixture-session", "managed-profile-marker")',
                ], 'chat_id': ids['chat_id']})
                managed.invoke('close')
                try:
                    managed.command({'action': 'snapshot', 'chat_id': ids['chat_id']})
                except ValueError as error:
                    assert managed.status()['state'] == 'disconnected', (str(error), managed.status())
                else:
                    raise AssertionError('A closed window remained available for browser commands')
                managed.connect({'mode': 'managed', 'url': site + '/inbox'}, wait=True)
                marker = managed.command({'action': 'eval', 'args': [
                    '() => localStorage.getItem("fixture-session")',
                ], 'chat_id': ids['chat_id']})['output']
                assert 'managed-profile-marker' in marker, marker
                print('PASS interrupted managed browser detected closure and reopened the original profile')

                managed.handoff({**ids, 'url': handoff_url})
                managed.park_handoff(ids)
                managed.invoke('close')
                reopened = managed.reopen_handoff(ids)
                assert reopened['state'] == 'waiting_for_user', reopened
                assert reopened['handoff_task'] == ids['task_id']
                assert reopened['owner'] == ids['chat_id']
                assert reopened['parked_handoffs'] == []
                assert any(tab['url'] == handoff_url for tab in reopened['tabs']), reopened
                managed.resume(expected=ids)
                marker = managed.command({'action': 'eval', 'args': [
                    '() => localStorage.getItem("fixture-session")',
                ], 'chat_id': ids['chat_id']})['output']
                assert 'managed-profile-marker' in marker, marker
                print('PASS real Playwright managed recovery: reopened the same profile and verification page, retained handoff and local session')
            finally:
                if managed.status()['state'] != 'disconnected':
                    managed.disconnect()

    finally:
        process.terminate()
        try:process.wait(timeout=10)
        except subprocess.TimeoutExpired:process.kill();process.wait()
        server.shutdown();server.server_close()
