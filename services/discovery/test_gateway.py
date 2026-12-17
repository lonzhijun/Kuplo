import hashlib
import io
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from services.discovery import gateway
from creatorops import research, engine
from creatorops.providers import kuplo


class GatewayTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.token = "s" * 43
        self.path = root / "discovery-access.json"
        self.path.write_text(
            json.dumps(dict(origin="https://example.invalid", token=self.token))
        )
        self.path.chmod(0o600)
        env = patch.dict(
            os.environ,
            CREATOROPS_HOME=folder.name,
            CREATOROPS_DB=str(root / "local.db"),
            TIKHUB_API_KEY="synthetic",
            DISCOVERY_DB=str(root / "server.db"),
            DISCOVERY_DAILY_TOTAL="10",
            DISCOVERY_MODES="accounts,viral,posts",
            DISCOVERY_DAILY_USER="6",
            DISCOVERY_ACCESS_HASHES=hashlib.sha256(self.token.encode()).hexdigest(),
        )
        env.start()
        self.addCleanup(env.stop)
        self.data = dict(job="a" * 32, mode="accounts", step="search", term="猫")
        self.access = "Bearer " + self.token

    def request(self, data):
        raw = json.dumps(data).encode()
        codes = []
        response = gateway.application(
            dict(
                REQUEST_METHOD="POST",
                PATH_INFO="/v1/discover",
                HTTP_AUTHORIZATION=self.access,
                CONTENT_LENGTH=str(len(raw)),
                CONTENT_TYPE="application/json",
                **{"wsgi.input": io.BytesIO(raw)},
            ),
            lambda status, headers: codes.append(int(status[:3])),
        )
        return codes[0], json.loads(response[0])

    def test_limits(self):
        with patch.object(gateway, "fetch", return_value=[]) as fetch:
            self.access = ""
            self.assertEqual(self.request(self.data)[0], 401)
            self.access = "Bearer " + self.token
            for extra in [
                dict(mode="arbitrary"),
                dict(url="private"),
                dict(term=""),
                dict(step="posts-9"),
            ]:
                self.assertEqual(self.request(dict(self.data, **extra))[0], 400)
            with ThreadPoolExecutor(4) as pool:
                codes = list(pool.map(lambda _: self.request(self.data)[0], range(4)))
            self.assertEqual(sorted(codes), [200, 409, 409, 409])
            os.environ["DISCOVERY_DAILY_USER"] = "1"
            self.assertEqual(self.request(dict(self.data, job="b" * 32))[0], 429)
            self.assertEqual(fetch.call_count, 1)

    def test_paid_route_not_enabled(self):
        with patch.object(gateway, "fetch") as fetch:
            self.assertEqual(self.request(dict(self.data, mode="instagram"))[0], 403)
            fetch.assert_not_called()

    def test_disabled(self):
        self.path.chmod(0o644)
        self.assertIsNone(kuplo.config())
        with self.assertRaises(ValueError):
            research.submit(
                dict(provider="kuplo", mode="accounts", query="tea"), "legacy"
            )

    def test_failure_no_replay(self):
        with patch.object(gateway, "fetch", side_effect=ValueError("private")):
            self.assertEqual(self.request(self.data), (502, {}))
            self.assertEqual(self.request(self.data)[0], 409)

    def test_viral(self):
        def post(i):
            return dict(
                aweme_id=str(i),
                statistics=dict(play_count=100 if i else 900),
                create_time=int(time.time()) - 300000,
                author=dict(unique_id="tea", sec_uid="id"),
            )

        def upstream(req, timeout):
            self.assertTrue(
                req.full_url.startswith("https://api.tikhub.io/api/v1/tiktok/app/v3/")
            )
            self.assertNotIn("private", req.full_url)
            data = (
                dict(aweme_list=[post(i) for i in range(6)])
                if "post_videos" in req.full_url
                else [dict(aweme_info=post(0))]
            )
            return io.BytesIO(json.dumps(dict(code=200, data=data)).encode())

        def dispatch(req, timeout):
            self.assertEqual(req.get_header("Authorization"), self.access)
            self.assertEqual(req.full_url, "https://example.invalid/v1/discover")
            body = json.loads(req.data)
            self.assertNotIn("private", str(body))
            code, result = self.request(body)
            self.assertEqual(code, 200)
            return io.BytesIO(json.dumps(result).encode())

        self.assertTrue(any(p["name"] == "kuplo" for p in engine.provider_status()))
        with (
            patch.object(gateway, "build_opener") as server,
            patch.object(kuplo.urllib.request, "build_opener") as client,
            patch.object(research, "request", side_effect=AssertionError),
        ):
            server.return_value.open.side_effect = upstream
            client.return_value.open.side_effect = dispatch
            args = dict(provider="kuplo", mode="viral", query="tea", brief="private")
            job = research.submit(args, None, sync=True)
            self.assertEqual(job["status"], "completed", job["message"])
            self.assertEqual(job["rows"][0]["multiple"], 9)
            self.assertEqual(job["rows"][0]["source"], "tikhub")
            research.submit(dict(args, id=job["id"]), None, sync=True)
            self.assertEqual(server.return_value.open.call_count, 2)
