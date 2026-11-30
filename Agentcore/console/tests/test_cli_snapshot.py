"""Playwright JSON snapshot references must return observed text and usable refs."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).parents[1]))
from unittest.mock import patch
from browser_workspace import BrowserWorkspace

class CLISnapshotTests(unittest.TestCase):
    def test_json_snapshot_files_are_expanded_for_all_supported_envelopes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'.playwright-cli').mkdir()
            (root/'.playwright-cli/page.yml').write_text('- button "Search" [ref=e12]')
            snapshot={'snapshot':{'file':'.playwright-cli/page.yml'}}
            browser=BrowserWorkspace(root,cli=['driver'])
            for envelope in (snapshot,{'result':snapshot},{'text':json.dumps(snapshot)}):
                with self.subTest(envelope=envelope),patch('browser_workspace.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout=json.dumps(envelope),stderr='')):
                    result=browser.invoke('snapshot')
                    self.assertIn('[ref=e12]',result)
                    self.assertIn('Search',result)

    def test_snapshot_file_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'browser';root.mkdir();(Path(tmp)/'private').write_text('private text')
            browser=BrowserWorkspace(root,cli=['driver'])
            with patch('browser_workspace.subprocess.run',return_value=subprocess.CompletedProcess([],0,stdout=json.dumps({'snapshot':{'file':'../private'}}),stderr='')):
                with self.assertRaises(ValueError):browser.invoke('snapshot')
