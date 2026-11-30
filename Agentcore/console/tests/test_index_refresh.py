"""Refreshing observed profiles must keep their identity and reviewed data."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_overview import server  # Loads the local creatorops package.
from creatorops import index


class IndexRefreshTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        env = patch.dict(os.environ, {'CREATOROPS_DB': str(Path(temporary.name) / 'index.db')})
        env.start()
        self.addCleanup(env.stop)
        self.conn = index.connect()
        self.addCleanup(self.conn.close)

    def test_instagram_handle_case_refreshes_same_contact_and_shortlist(self):
        cid = index.upsert_creator(self.conn, {'platform': 'instagram', 'handle': 'Alice', 'followers': 100})
        index.set_stage(self.conn, cid, 'contacted')
        index.toggle_shortlist(self.conn, cid, True)
        refreshed = index.upsert_creator(self.conn, {'platform': 'instagram', 'handle': '@alice', 'followers': 200})
        self.assertEqual(refreshed, cid)
        rows = index.query_creators(self.conn)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['stage'], rows[0]['shortlisted'], rows[0]['followers']), ('contacted', 1, 200))

    def test_partial_observation_preserves_email_verification_and_scores(self):
        cid = index.upsert_creator(self.conn, {'handle': 'alice', 'email': 'alice@example.test',
            'email_status': 'verified', 'score': 80, 'confidence': 0.9})
        for observation in ({'handle': 'alice', 'followers': 200},
                            {'handle': 'alice', 'email': 'alice@example.test'}):
            index.upsert_creator(self.conn, observation)
            row = index.get_creators(self.conn, [cid])[0]
            self.assertEqual((row['email_status'], row['score'], row['confidence']), ('verified', 80, 0.9))

    def test_changed_email_requires_verification_and_explicit_zero_score_is_saved(self):
        cid = index.upsert_creator(self.conn, {'handle': 'alice', 'email': 'old@example.test',
            'email_status': 'verified', 'score': 80, 'confidence': 0.9})
        index.upsert_creator(self.conn, {'handle': 'alice', 'email': 'new@example.test', 'score': 0, 'confidence': 0})
        row = index.get_creators(self.conn, [cid])[0]
        self.assertEqual((row['email'], row['email_status'], row['score'], row['confidence']),
                         ('new@example.test', 'unverified', 0, 0))

    def test_unknown_website_handles_keep_case_sensitive_identity(self):
        first = index.upsert_creator(self.conn, {'platform': 'web', 'handle': 'Alice'})
        second = index.upsert_creator(self.conn, {'platform': 'web', 'handle': 'alice'})
        self.assertNotEqual(first, second)
