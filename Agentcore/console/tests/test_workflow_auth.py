"""Installed app tools authenticate after Harness scrubs credential environment names."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from test_overview import server

HELPER=Path(__file__).parents[2]/'skills/creator-outreach/workflow.py'

class WorkflowAuthenticationTests(unittest.TestCase):
    def test_helper_uses_private_capability_after_secret_environment_is_scrubbed(self):
        with tempfile.TemporaryDirectory() as tmp:
            http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
            thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{http.server_port}'
            try:
                with patch.object(server,'STATE',Path(tmp)),patch.dict(os.environ,{'CONSOLE_PASSWORD':'test-private-capability','CREATOROPS_CONSOLE_URL':base}):
                    path=server.write_workflow_auth()
                    self.assertEqual(path.stat().st_mode & 0o777,0o600)
                    # Same credential-name policy as dsh-subprocess.scrubbedParentEnv.
                    child={k:v for k,v in os.environ.items() if not re.search('KEY|PASSWORD|SECRET|TOKEN',k,re.I) and not k.upper().startswith('DSH_')}
                    child['CREATOROPS_CONSOLE_AUTH_FILE']=str(path)
                    result=subprocess.run([sys.executable,str(HELPER),'--action','browser-status'],env=child,capture_output=True,text=True,timeout=10)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                    self.assertIn('state',json.loads(result.stdout))
                    self.assertNotIn('test-private-capability',result.stdout+result.stderr)
                    server.clear_workflow_auth()
                    self.assertFalse(path.exists())
            finally:http.shutdown();http.server_close();thread.join()

    def test_missing_auth_file_gives_actionable_error_without_reading_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            env={k:v for k,v in os.environ.items() if k!='CONSOLE_PASSWORD'}
            env['CREATOROPS_CONSOLE_AUTH_FILE']=str(Path(tmp)/'missing')
            result=subprocess.run([sys.executable,str(HELPER),'--action','browser-status'],env=env,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('重启',result.stdout+result.stderr)
