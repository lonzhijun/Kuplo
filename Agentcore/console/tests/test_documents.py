import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from test_overview import server
from content import Content

class DocumentTests(TestCase):
    def test_legacy_document_endpoint_preserves_generated_playbook_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, 'CONTENT', Content(Path(tmp) / 'content')):
            for name in ('00-autopilot.md', '01-goal.md', '02-turing.md'):
                original = (server.CONTENT.playbook / name).read_text()
                for delete in (False, True):
                    with self.subTest(name=name, delete=delete), self.assertRaises(ValueError):
                        server.save_document({'kind': 'playbook', 'name': name, 'content': 'replacement', 'delete': delete})
                    with self.subTest(name=name, preserved=True):
                        self.assertEqual((server.CONTENT.playbook / name).read_text() if (server.CONTENT.playbook / name).exists() else None, original)

    def test_create_update_delete_document(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, 'CONTENT', Content(Path(tmp) / 'content')):
            server.save_document({'name':'品牌资料.md','content':'# 品牌\n我们的目标','kind':'knowledge'})
            self.assertEqual(server.doc('knowledge','品牌资料.md')['content'],'# 品牌\n我们的目标')
            server.save_document({'name':'品牌资料.md','content':'更新资料','kind':'knowledge'})
            self.assertEqual(len(server.library()['items']),1)
            server.save_document({'name':'品牌资料.md','kind':'knowledge','delete':True})
            self.assertEqual(server.library()['items'],[])
    def test_document_cannot_write_outside_library(self):
        with self.assertRaises(ValueError):
            server.save_document({'name':'../../outside.md','content':'x'})

    def test_new_document_enters_agent_context(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server, 'CONTENT', Content(Path(tmp) / 'content')):
            server.save_document({'name':'品牌介绍.md','content':'独立品牌的真实资料','kind':'knowledge'})
            self.assertIn('独立品牌的真实资料', server.knowledge_text())
