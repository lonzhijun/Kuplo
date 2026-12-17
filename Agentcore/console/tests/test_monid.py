import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2] / "lib"))
import tempfile
import time
import unittest
from unittest.mock import patch

from creatorops import research as r
from creatorops import index


class Discovery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, CREATOROPS_DB=folder.name + "/index.db")
        env.start()
        self.addCleanup(env.stop)
        self.calls = []
        self.now = int(time.time())

    def fake(self, key, path, body=None, token=None):
        if path == "/inspect":
            return {
                "price": {
                    "type": "PER_CALL",
                    "amount": {"currency": "USD", "value": 0.001},
                }
            }
        self.calls.append(token)
        author = dict(unique_id="test", sec_uid="xyz", follower_count=230)

        def post(i, views, age):
            return dict(
                aweme_id=str(i),
                author=author,
                create_time=self.now - age * 86400,
                statistics={"play_count": views},
            )

        data = {
            "data": [
                {"aweme_info": post(1, 1000, 4)},
                {"aweme_info": post(2, 5000, 40)},
            ]
        }
        if "post_videos" in body["endpoint"]:
            data = {
                "aweme_list": [post(1, 1000, 4), post(9, 9999, 1)]
                + [post(i, i * 10, i + 5) for i in range(3, 8)]
            }
        return dict(
            status="COMPLETED",
            runId=token,
            output={"code": 200, "data": data},
            providerResponse={"httpStatus": 200},
            billing={
                "reportedCost": {
                    "unit": "MICRO_DOLLAR",
                    "value": 1000,
                    "currency": "USD",
                }
            },
        )

    def job(self, **kwargs):
        with patch.object(r, "request", self.fake):
            return r.submit(
                dict(mode="viral", query="pottery", **kwargs), "dummy", sync=True
            )

    def test_small_creator_and_median(self):
        job = self.job()
        self.assertEqual(job["status"], "completed", job)
        (row,) = job["rows"]
        self.assertEqual((row["multiple"], row["samples"]), (20, 5))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(job["spent"], 0.002)
        with index.connect() as db:
            self.assertEqual(index.get_creators(db, [row["id"]])[0]["handle"], "test")

    def test_budget_and_threshold(self):
        self.assertEqual(self.job(budget="0.001")["status"], "partial")
        self.assertEqual(self.job(min_followers=500)["rows"], [])
        self.assertEqual(len(self.calls), 2)

    def test_bad_input(self):
        for b in ("nan", "-1", "0", "inf"):
            with self.assertRaises(ValueError):
                self.job(budget=b)

    def test_repeat_and_restart(self):
        job = self.job()
        self.job(id=job["id"])
        with index.connect() as db:
            db.execute("UPDATE discovery_jobs SET status='running'")
        self.job(id=job["id"])
        self.assertEqual(len(self.calls), 2)

    def test_instagram_and_async(self):
        reply = {
            "status": "COMPLETED",
            "output": {"data": {"user": {"username": "studio", "follower_count": 123}}},
            "billing": {"reportedCost": dict(unit="CENT", value=1, currency="USD")},
        }
        responses = [
            {"price": {"type": "PER_CALL", "amount": dict(currency="USD", value=0.01)}},
            {"status": "RUNNING", "runId": "example"},
            reply,
        ]
        with (
            patch.object(r, "request", side_effect=responses),
            patch.object(r.time, "sleep"),
        ):
            result = r.submit(
                dict(mode="instagram", query="@studio"), "dummy", sync=True
            )
        self.assertEqual(result["rows"][0]["followers"], 123)
        self.assertEqual(result["spent"], 0.01)

    def test_blocked_and_variable_price(self):
        for kind, count in [("PER_RESULT", 1), ("PER_CALL", 2)]:
            responses = [
                {"price": {"type": kind, "amount": dict(currency="USD", value=0.001)}},
                {"status": "BLOCKED"},
            ]
            with patch.object(r, "request", side_effect=responses) as mock:
                result = r.submit(
                    dict(mode="accounts", query="ceramics"), "dummy", sync=True
                )
            self.assertEqual(mock.call_count, count)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["spent"], 0)

    def test_cancel_before_next_call(self):
        def cancel(*args):
            reply = self.fake(*args)
            if args[1] == "/run":
                r.status(args[-1].split(":")[0], cancel=True)
            return reply

        with patch.object(r, "request", cancel):
            result = r.submit(dict(mode="viral", query="ceramics"), "dummy", sync=True)
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["rows"], [])

    def test_zero_baseline(self):
        row = dict(pid="0")
        r.analyze(
            row,
            [dict(pid=str(i), views=0, date=self.now - 3 * 86400) for i in range(1, 7)],
            self.now,
        )
        self.assertNotIn("multiple", row)

    def test_location_is_not_inferred(self):
        result = self.job(location="Melbourne")
        self.assertFalse(result["rows"][0]["verified"])
        self.assertEqual(len(self.calls), 1)
        with index.connect() as db:
            self.assertFalse(db.execute("SELECT 1 FROM creators").fetchone())

    def test_retention_keeps_shortlist_and_receipts(self):
        job = self.job()
        with index.connect() as db:
            index.toggle_shortlist(db, job["rows"][0]["id"], True)
            db.execute("UPDATE discovery_jobs SET created=0")
        expired = r.status(job["id"])
        self.assertEqual(expired["rows"], [])
        self.assertEqual(expired["spent"], 0.002)
        with index.connect() as db:
            self.assertEqual(len(index.shortlist_rows(db)), 1)
            self.assertFalse(
                db.execute(
                    "SELECT 1 FROM discovery_calls WHERE payload IS NOT NULL"
                ).fetchone()
            )
