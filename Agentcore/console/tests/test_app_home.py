"""Installed apps own their data independently of source and app versions."""
from contextlib import closing
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest


class AppHomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.core = self.base / 'source' / 'Agentcore'
        for name in ('console', 'product', 'skills/browser-workspace', 'profiles/sdk'):
            (self.core / name).mkdir(parents=True)
        (self.core / 'product/AGENTS.md').write_text('Kuplo rules')
        (self.core / 'skills/browser-workspace/SKILL.md').write_text('browser tools')
        (self.core / 'profiles/sdk/package.json').write_text('{"name":"sdk"}')
        self.home = self.base / '.Kuplo'
        self.env = {'KUPLO_HOME': str(self.home)}
        path = Path(__file__).parents[1] / 'app_home.py'
        self.assertTrue(path.exists(), 'Kuplo needs a single application-home bootstrap')
        spec = importlib.util.spec_from_file_location('app_home_under_test', path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def test_migrates_data_without_mutating_source_or_overwriting_user_edits(self):
        old = self.core / 'console/.state'
        (old / 'content/knowledge').mkdir(parents=True)
        (old / 'content/knowledge/facts.md').write_text('confirmed facts')
        (old / 'agent-chats').mkdir()
        (old / 'agent-chats/chat-one.json').write_text('{"id":"one"}')
        (old / 'browser/profile-chrome').mkdir(parents=True)
        (old / 'browser/profile-chrome/Cookies').write_bytes(b'local login')
        (self.core / 'home/sessions/project').mkdir(parents=True)
        (self.core / 'home/sessions/project/turn.jsonl').write_text('session history')
        paths = self.module.prepare(self.core, self.env)
        self.assertEqual((paths.content / 'knowledge/facts.md').read_text(), 'confirmed facts')
        self.assertEqual((paths.state / 'agent-chats/chat-one.json').read_text(), '{"id":"one"}')
        self.assertEqual((paths.browser / 'profile-chrome/Cookies').read_bytes(), b'local login')
        self.assertTrue((paths.harness / 'sessions/project/turn.jsonl').is_file())
        self.assertTrue((old / 'content/knowledge/facts.md').is_file())
        (paths.content / 'knowledge/facts.md').write_text('user edited')
        self.module.prepare(self.core, self.env)
        self.assertEqual((paths.content / 'knowledge/facts.md').read_text(), 'user edited')
        self.assertEqual(paths.home.stat().st_mode & 0o777, 0o700)

    def test_copies_committed_sqlite_state_including_live_wal(self):
        old = self.core / 'console/creatorops'
        old.mkdir(parents=True)
        conn = sqlite3.connect(old / 'index.db')
        self.addCleanup(conn.close)
        conn.execute('pragma journal_mode=wal')
        conn.execute('create table creators (name text)')
        conn.execute("insert into creators values ('Alice')")
        conn.commit()
        paths = self.module.prepare(self.core, self.env)
        with closing(sqlite3.connect(paths.creators / 'index.db')) as copied:
            self.assertEqual(copied.execute('select name from creators').fetchall(), [('Alice',)])

    def test_upgrade_refreshes_product_rules_but_preserves_business_content(self):
        paths = self.module.prepare(self.core, self.env)
        (paths.content / 'knowledge').mkdir(parents=True, exist_ok=True)
        (paths.content / 'knowledge/facts.md').write_text('user facts')
        (self.core / 'product/AGENTS.md').write_text('updated rules')
        self.module.prepare(self.core, self.env)
        self.assertEqual((paths.product / 'AGENTS.md').read_text(), 'updated rules')
        self.assertTrue((paths.product / '.dsh/skills/browser-workspace/SKILL.md').is_file())
        self.assertEqual((paths.content / 'knowledge/facts.md').read_text(), 'user facts')
        self.assertEqual(self.env['DSH_HOME'], str(paths.harness))
        self.assertEqual(self.env['CREATOROPS_PRODUCT'], str(paths.product))

    def test_explicit_state_remains_isolated_for_tests_and_existing_integrations(self):
        env = {'CONSOLE_STATE': str(self.base / 'custom/state'), 'CREATOROPS_HOME': str(self.base / 'custom/index')}
        paths = self.module.prepare(self.core, env)
        self.assertEqual(paths.state, self.base / 'custom/state')
        self.assertEqual(paths.creators, self.base / 'custom/index')
        self.assertFalse(self.home.exists())
        self.assertEqual(paths.content, paths.state / 'content')

    def test_failed_migration_is_resumable_and_does_not_claim_success(self):
        from unittest.mock import patch
        old = self.core / 'console/.state'
        old.mkdir(parents=True)
        (old / 'workspace.json').write_text('{"input":"draft"}')
        with patch.object(self.module.shutil, 'copy2', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.module.prepare(self.core, self.env)
        self.assertFalse((self.home / 'migration.json').exists())
        paths = self.module.prepare(self.core, self.env)
        self.assertEqual(json.loads((paths.state / 'workspace.json').read_text()), {'input': 'draft'})

    def test_relocated_agent_tools_can_import_product_services(self):
        import os
        import subprocess
        import sys
        core = Path(__file__).parents[2]
        env = {**os.environ, 'KUPLO_HOME': str(self.home), 'KUPLO_LEGACY_CORE': str(self.base / 'empty')}
        for key in ('CONSOLE_STATE', 'CREATOROPS_HOME', 'CREATOROPS_CONTENT', 'CREATOROPS_PRODUCT', 'CREATOROPS_BROWSER_STATE', 'DSH_HOME'):
            env.pop(key, None)
        paths = self.module.prepare(core, env)
        result = subprocess.run([sys.executable, str(paths.product / '.dsh/skills/creator-search/search.py'), '--list', '--json'], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['creators'], [])

    def test_browser_cookie_database_keeps_committed_wal_records(self):
        old = self.core / 'console/.state/browser/profile-chrome/Default/Network'
        old.mkdir(parents=True)
        conn = sqlite3.connect(old / 'Cookies')
        self.addCleanup(conn.close)
        conn.execute('pragma journal_mode=wal')
        conn.execute('create table cookies (name text)')
        conn.execute("insert into cookies values ('login')")
        conn.commit()
        paths = self.module.prepare(self.core, self.env)
        with closing(sqlite3.connect(paths.browser / 'profile-chrome/Default/Network/Cookies')) as copied:
            self.assertEqual(copied.execute('select name from cookies').fetchall(), [('login',)])
