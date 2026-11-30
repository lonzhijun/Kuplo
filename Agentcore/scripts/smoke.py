#!/usr/bin/env python3
"""End-to-end smoke test for the local console (no network, no browser, no model)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # Agentcore/
PORT = int(os.environ.get("SMOKE_PORT", "5499"))
BASE = f"http://127.0.0.1:{PORT}"


def get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return json.loads(r.read())


def post(path: str, payload: dict):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def wait_ready(proc: subprocess.Popen, seconds: int = 15) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit("console exited early:\n" + (proc.stdout.read() or ""))
        try:
            if get("/api/health").get("ok"):
                return
        except Exception:
            time.sleep(0.25)
    raise SystemExit("console did not become ready")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = {
            **os.environ,
            "CREATOROPS_TEST_CREATORS": str(Path(__file__).resolve().parents[1] / "console/tests/fixtures/creators.json"),
            "CREATOROPS_HOME": os.path.join(tmp, "index"),
            "CONSOLE_STATE": os.path.join(tmp, "state"),
        }
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "console" / "server.py"), "--live", "--port", str(PORT)],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            wait_ready(proc)

            for route, marker in [("/", 'data-view="home"'), ("/overview", 'id="dashboard"'), ("/?embed=1", 'id="dashboard"')]:
                with urllib.request.urlopen(BASE + route, timeout=10) as response:
                    assert marker in response.read().decode(), route

            # Browser-origin mutations must never start an agent from another site.
            for ctype, origin, expected in [('text/plain', None, 415), ('application/json', 'https://unrelated.example', 403)]:
                headers = {'Content-Type': ctype}
                if origin:
                    headers['Origin'] = origin
                request = urllib.request.Request(BASE + '/api/agent/chat', data=b'{"text":"must not execute"}', headers=headers)
                try:
                    urllib.request.urlopen(request)
                    raise AssertionError('cross-origin agent request accepted')
                except urllib.error.HTTPError as error:
                    assert error.code == expected, error.code

            boot = get("/api/bootstrap")
            assert boot["transport"] == "browser", boot
            assert get("/api/health")["transport"] == "browser"

            overview = get("/api/overview")
            assert overview["automation"] == "browser_agent", overview
            assert overview["metrics"]["needsHuman"] == len(overview["handoffs"])
            assert get("/api/duty")["mode"] == "browser"

            found = post("/api/discovery", {"brief": "墨尔本护肤博主 1-10万粉", "providers": ["seed"], "limit": 5})
            results = found["results"]
            assert results, found
            assert results[0]["score"] > 0

            creators = get("/api/creators?limit=2")["creators"]
            assert len(creators) == 2
            ids = [c["id"] for c in creators]

            # Empty installs must ask for missing facts, never invent a brand.
            try:
                post('/api/outreach', {'ids': ids})
                raise AssertionError('Blank brand produced an outreach draft')
            except urllib.error.HTTPError as error:
                assert error.code == 422
                assert json.loads(error.read())['fields'] == ['brand', 'offer']
            post('/api/config', {'brand':'Smoke Studio','offer':'a paid creative collaboration','city':'Melbourne'})
            drafts = post("/api/outreach", {"ids": ids})["drafts"]
            assert len(drafts) == 2, drafts
            assert all(len(d["text"]) > 40 for d in drafts)

            reviews = post('/api/outreach/inbox', {'drafts': drafts})
            assert reviews['count'] == 2, reviews
            assert all(c['stage'] == 'new' for c in get('/api/creators')['creators'])
            assert len(get('/api/outreach/reviews')['items']) == 2

            print("smoke ok: creators %d · drafts %d" % (len(results), len(drafts)))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()
