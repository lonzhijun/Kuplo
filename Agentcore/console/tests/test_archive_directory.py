from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).parents[1]))
from autopilot import Autopilot

class ArchiveDirectoryTests(unittest.TestCase):
    def test_directory_includes_old_contacts_beyond_duty_snapshot_limit(self):
        with tempfile.TemporaryDirectory() as root:
            ap=Autopilot(Path(root),start_chat=lambda *a,**k:{},chat_status=lambda _:'done',browser=object())
            ap.conversations={str(i):{'key':str(i),'recipient':f'contact{i}','channel':'Custom','updated':f'{i:04}', 'aliases':['alias'], 'messages':['private full transcript']} for i in range(325)}
            rows=ap.directory()['conversations']
            self.assertEqual(len(rows),325)
            self.assertEqual(rows[-1]['key'],'0')
            self.assertNotIn('messages',rows[0])
            rows[0]['aliases'].append('mutated')
            self.assertEqual(ap.conversations['324']['aliases'],['alias'])
