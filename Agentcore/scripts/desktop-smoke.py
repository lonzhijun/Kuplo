#!/usr/bin/env python3
"""Verify a packaged app with an empty home and no developer executables.

Runs no model requests, browser actions, or user-data migrations.
"""
import argparse
import base64
import re
import json
from pathlib import Path
import subprocess
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    args = parser.parse_args()
    resources = args.app.resolve() / 'Contents/Resources'
    core = resources / 'Agentcore'
    python = resources / 'python/bin/python3'
    with tempfile.TemporaryDirectory(prefix='kuplo-package-check-') as temporary:
        env = {'HOME':temporary, 'KUPLO_HOME':str(Path(temporary) / '.Kuplo'),
               'PATH':str(resources / 'bin') + ':' + str(resources / 'python/bin') + ':/usr/bin:/bin',
               'PYTHONNOUSERSITE':'1', 'PYTHONDONTWRITEBYTECODE':'1', 'DEEPSEEK_API_KEY':'offline-test-not-a-real-key', 'CONSOLE_PASSWORD':'offline-local-capability'}
        code = r'''
import json, os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + '/console')
from app_home import prepare
from agent_chat import Runtime
paths = prepare(Path(sys.argv[1]))
runtime = Runtime([str(Path(sys.argv[1]) / 'runtime/node_modules/.bin/dsh'), '--profile', 'sdk'],
    paths.product, {}, lambda item:None, lambda item:None)
try:
    result = runtime.call('initialize', {'cwd':str(paths.product), 'provider':'deepseek-official', 'model':'deepseek-flash', 'reasoningEffort':'low', 'approvalRequests':True, 'capabilities':{'userQuestions':True}}, timeout=45)
    runtime.call('shutdown', timeout=15)
    print('bundled Harness initialize/shutdown ok')
finally:
    runtime.terminate()
'''
        subprocess.run([str(python), '-c', code, str(core)], env=env, check=True, timeout=75)
        tools = Path(env['KUPLO_HOME']) / 'product/.dsh/skills'
        for script in ('creator-search/search.py', 'creator-outreach/outreach.py'):
            subprocess.run([str(python), str(tools / script), '--help'], env=env, check=True, stdout=subprocess.DEVNULL)
        ready = Path(env['KUPLO_HOME']) / 'service.json'
        with tempfile.TemporaryFile(mode='w+') as log:
            process = subprocess.Popen([str(python), str(core / 'console/launch.py'), '--port', '0'], env=env, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 20
                while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(.1)
                if not ready.exists():
                    log.seek(0)
                    raise RuntimeError(log.read()[-2000:])
                import urllib.request
                url = json.loads(ready.read_text())['url']
                headers={'Authorization':'Basic '+base64.b64encode(b':offline-local-capability').decode()}
                for path in ('api/overview', 'api/content', 'api/setup'):
                    with urllib.request.urlopen(urllib.request.Request(url+path,headers=headers), timeout=10) as response:
                        assert response.status == 200
                request = urllib.request.Request(url + 'autopilot', headers={**headers,'Sec-Fetch-Dest':'document'})
                with urllib.request.urlopen(request, timeout=10) as response:
                    assert 'id="app-content"' in response.read().decode()
                workflow_auth=Path(env['KUPLO_HOME']) / 'state/.workflow-auth.json'
                tool_env={k:v for k,v in env.items() if not re.search('KEY|PASSWORD|SECRET|TOKEN',k,re.I)}
                tool_env.update(CREATOROPS_CONSOLE_URL=url.rstrip('/'),CREATOROPS_CONSOLE_AUTH_FILE=str(workflow_auth))
                result=subprocess.run([str(python),str(tools/'creator-outreach/workflow.py'),'--action','browser-status'],env=tool_env,check=True,capture_output=True,text=True,timeout=15)
                assert 'state' in json.loads(result.stdout), 'Packaged workflow authentication failed'
                assert 'offline-local-capability' not in result.stdout
                process.terminate()
                assert process.wait(timeout=15) == 0
                assert not ready.exists()
                assert not workflow_auth.exists()
                print('bundled service, UI resources and relocated tools ok')
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()
    # No application data is permitted in the distributable.
    assert {p.name for p in (core / 'console').iterdir() if p.is_dir()} == {'static'}, 'Unexpected directory in bundled console'
    print('desktop package smoke ok')


if __name__ == '__main__':
    main()
