"""Keys: values in the vault, only masked previews in Kuplo's files; old plaintext migrates."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).parents[1]))
from secrets_store import Secrets
from vault import FileVault, KeychainVault, default_vault, mask


class KeyVaultTests(unittest.TestCase):
    def test_mask_shows_only_the_ends(self):
        self.assertEqual(mask('sk-abcdefghijklmnop1234'), 'sk-••••1234')
        self.assertEqual(mask('short'), '••••')
        self.assertNotIn('abcdefgh', mask('sk-abcdefghijklmnop1234'))

    def test_plaintext_secrets_from_older_versions_move_into_the_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / 'secrets.json'
            index.write_text(json.dumps({'X_API_KEY': {'value': 'xk-legacy-000011112222', 'note': 'X', 'updated': 1}}))
            vault = FileVault(Path(tmp) / 'vault.json')
            s = Secrets(index, vault=vault)
            self.assertEqual(s.env(), {'X_API_KEY': 'xk-legacy-000011112222'})
            self.assertNotIn('xk-legacy', index.read_text())
            self.assertEqual(s.list()['items'][0]['preview'], 'xk-••••2222')
            self.assertEqual(vault.get('X_API_KEY'), 'xk-legacy-000011112222')

    def test_tests_and_dev_runs_never_use_the_keychain(self):
        with patch.dict(os.environ, {'KUPLO_DESKTOP': ''}):
            self.assertIsInstance(default_vault(Path('/tmp/x'), Path('/tmp/x/keys.json')), FileVault)

    def test_keychain_writes_never_put_the_value_on_the_command_line(self):
        calls = []
        def run(args, **kwargs):
            calls.append((args, kwargs.get('input')))
            class Done: returncode, stdout, stderr = 0, '', ''
            return Done()
        with patch('vault.subprocess.run', run):
            KeychainVault('app.kuplo.test').set('X_API_KEY', 'xk-secret-value')
        args, stdin = calls[0]
        self.assertNotIn('xk-secret-value', ' '.join(args))
        self.assertIn('xk-secret-value', stdin)
        with self.assertRaises(ValueError):
            KeychainVault('app.kuplo.test').set('X_API_KEY', 'bad"value')


if __name__ == '__main__':
    unittest.main()
