"""Test real CLI and local console routing with synthetic platform replies."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import test_workflow_http as workflow


class MultiSearch(unittest.TestCase):
    def test_cli_task(self):
        case = workflow.WorkflowHTTPTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        service = workflow.server.research.kuplo
        cli = Path(__file__).parents[2] / "skills/creator-search/search.py"
        env = dict(
            os.environ,
            CREATOROPS_CONSOLE_URL=case.base,
            CREATOROPS_AGENT_TASK_ID="fixture",
        )
        env.pop("CREATOROPS_CONSOLE_AUTH_FILE", None)
        credential = case.root / "index/discovery-access.json"
        credential.parent.mkdir(exist_ok=True)
        credential.write_text(
            json.dumps(dict(origin="https://example.invalid", token="x" * 43))
        )
        credential.chmod(0o600)

        def run():
            return json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        str(cli),
                        "--discover",
                        "--brief",
                        "全平台",
                        "--query",
                        "pottery",
                    ],
                    env=env,
                )
            )

        with patch.object(service, "lookup", return_value=[]) as lookup:
            plan = run()
            self.assertEqual(len(plan), 18)
            self.assertEqual(sum(r["next"] == "browser" for r in plan), 13)
            jobs = [r["job"] for r in plan if r.get("job")]
            self.assertEqual(len(jobs), 4)
            for job in jobs:
                for _ in range(60):
                    status = case.request("/api/research/status", dict(id=job))[
                        "status"
                    ]
                    if status not in ("running", "pending"):
                        break
                    time.sleep(0.05)
                self.assertEqual(status, "completed")
            self.assertEqual([r["job"] for r in run() if r.get("job")], jobs)
            self.assertEqual(lookup.call_count, 4)
