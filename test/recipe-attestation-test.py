#!/usr/bin/env python3
"""Exercise verifier policy with real Cosign signatures and disposable keys."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

COSIGN = os.environ.get('COSIGN', 'cosign')
VERIFIER = Path(__file__).with_name('verify-recipe-attestation.py')
TREE = 'a' * 40
REPO = 'jhuntwork/merelinux'


def fixture():
    return {
        '_type': 'https://in-toto.io/Statement/v1',
        'predicateType': 'https://merelinux.org/attestation/recipe-smoke/v1',
        'subject': [{
            'name': f'htop-3.5.3-1-x86_64-{"b" * 64}.pkg.tar.zst',
            'digest': {'sha256': 'c' * 64},
        }],
        'predicate': {
            'repository': REPO, 'tree': TREE, 'recipe': 'extra/htop',
            'package': 'htop', 'arch': 'x86_64',
            'smoke': {'runner': 'recipe-smoke', 'exitCode': 0},
            'materials': {key: 'd' * 64 for key in (
                'mereSha256', 'runnerSha256', 'dependencyManifestSha256',
            )},
        },
    }


class AttestationTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='mere-attestation-test-')
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.statement = self.path / 'statement.json'
        self.bundle = self.path / 'bundle.json'
        self.config = self.path / 'signing.json'
        self.cosign('signing-config', 'create', '--out', self.config)
        self.cosign('generate-key-pair', '--output-key-prefix', self.path / 'trusted')

    def cosign(self, *args):
        return subprocess.run([COSIGN, *args], cwd=self.path,
                              env={**os.environ, 'COSIGN_PASSWORD': ''},
                              check=True, capture_output=True, timeout=30)

    def signed(self, payload, key='trusted'):
        self.statement.write_text(payload if isinstance(payload, str) else json.dumps(payload))
        self.cosign('sign-blob', '--yes', '--key', self.path / f'{key}.key',
                    '--signing-config', self.config, '--bundle', self.bundle, self.statement)

    def check(self, tree=TREE):
        return subprocess.run([
            sys.executable, VERIFIER, '--cosign', COSIGN, '--statement', self.statement,
            '--bundle', self.bundle, '--public-key', self.path / 'trusted.pub',
            '--repository', REPO, '--tree', tree, '--recipe', 'extra/htop',
            '--package', 'htop', '--arch', 'x86_64',
        ], text=True, capture_output=True, timeout=35)

    def test_signature_and_tree(self):
        self.signed(fixture())
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['archiveSha256'], 'c' * 64)
        result = self.check('e' * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('expected tree', result.stderr)
        self.statement.write_bytes(self.statement.read_bytes() + b'\n')
        self.assertNotEqual(self.check().returncode, 0)

    def test_unknown_signer(self):
        self.cosign('generate-key-pair', '--output-key-prefix', self.path / 'unknown')
        self.signed(fixture(), 'unknown')
        self.assertNotEqual(self.check().returncode, 0)

    def test_signed_but_invalid_statement(self):
        cases = [
            ('repository', 'another/repo', 'expected repository'),
            ('arch', 'aarch64', 'expected arch'),
            ('recipe', 'core/python', 'expected recipe'),
            ('smoke', {'runner': 'recipe-smoke', 'exitCode': False}, 'did not pass'),
            ('materials', {}, 'Invalid fields in materials'),
        ]
        for field, value, error in cases:
            with self.subTest(field=field):
                proof = copy.deepcopy(fixture())
                proof['predicate'][field] = value
                self.signed(proof)
                result = self.check()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)

        self.signed(json.dumps(fixture()).replace('"exitCode": 0', '"exitCode": 1, "exitCode": 0'))
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Duplicate JSON field', result.stderr)


if __name__ == '__main__':
    unittest.main()
