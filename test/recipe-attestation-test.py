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
WORKFLOW = '@jeremy/mere-dev/recipe-candidate-validation'
ARCHIVE = f'htop-3.5.3-1-x86_64-{"b" * 64}.pkg.tar.zst'
# A package whose name extends another's, as pcre2-dev extends pcre2.
DEV = f'htop-dev-3.5.3-1-x86_64-{"a" * 64}.pkg.tar.zst'


def fixture():
    return {
        '_type': 'https://in-toto.io/Statement/v1',
        'predicateType': 'https://merelinux.org/attestation/recipe-lifecycle/v1',
        'subject': [
            {'name': ARCHIVE, 'digest': {'sha256': 'c' * 64}},
            {'name': DEV, 'digest': {'sha256': '1' * 64}},
        ],
        'predicate': {
            'repository': REPO, 'tree': TREE, 'recipe': 'extra/htop',
            'arch': 'x86_64', 'mereSha256': 'd' * 64,
            'workflow': {'name': WORKFLOW, 'sha256': 'f' * 64,
                         'runId': '12345678-1234-1234-1234-123456789abc'},
            'validation': 'passed', 'build': 'passed', 'checks': {'recipe-check': 'passed'},
            'smoke': {'status': 'passed', 'runner': 'recipe-smoke',
                      'packages': [
                          {'package': 'htop', 'archive': ARCHIVE, 'archiveSha256': 'c' * 64},
                          {'package': 'htop-dev', 'archive': DEV, 'archiveSha256': '1' * 64},
                      ],
                      'runnerSha256': 'd' * 64, 'dependencyManifestSha256': 'e' * 64},
        },
    }


def smoked(*indices):
    every = fixture()['predicate']['smoke']['packages']
    return [copy.deepcopy(every[index]) for index in indices]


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

    def check(self, tree=TREE, smoke=True, workflow_sha256='f' * 64):
        return subprocess.run([
            sys.executable, VERIFIER, '--cosign', COSIGN, '--statement', self.statement,
            '--bundle', self.bundle, '--public-key', self.path / 'trusted.pub',
            '--repository', REPO, '--tree', tree, '--recipe', 'extra/htop',
            '--arch', 'x86_64', '--workflow', WORKFLOW, '--workflow-sha256', workflow_sha256,
            '--require-check', 'recipe-check',
            '--smoke-required' if smoke else '--no-smoke-required',
        ], text=True, capture_output=True, timeout=35)

    def test_signature_and_tree(self):
        self.signed(fixture())
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['archives'][ARCHIVE], 'c' * 64)
        result = self.check(workflow_sha256='0' * 64)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('approved workflow', result.stderr)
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
            ('validation', 'skipped', 'Required validation'),
            ('build', 'failed', 'Required build'),
            ('checks', {}, 'required checks'),
            ('checks', {'recipe-check': 'skipped'}, 'did not pass'),
            ('smoke', {**fixture()['predicate']['smoke'], 'status': 'skipped'}, 'did not pass'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': smoked(0)}, 'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': smoked(1)}, 'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': smoked(0, 0)}, 'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': [
                {**smoked(0)[0], 'archiveSha256': '0' * 64}, smoked(1)[0]]}, 'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': [
                {**smoked(1)[0], 'package': 'htop'}, smoked(0)[0]]}, 'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': [
                {**smoked(0)[0], 'package': 'htop-dev'}, {**smoked(1)[0], 'package': 'htop'}]},
             'every build output'),
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': [
                {**smoked(0)[0], 'extra': 1}, smoked(1)[0]]}, 'smoked package'),
            # Names moved between siblings, each still a prefix of its archive.
            ('smoke', {**fixture()['predicate']['smoke'], 'packages': [
                {**smoked(1)[0], 'package': 'htop'}, {**smoked(0)[0], 'package': 'htop-3.5.3'}]},
             'every build output'),
            ('smoke', {'status': 'passed', 'runner': 'recipe-smoke', 'archive': ARCHIVE,
                       'archiveSha256': 'c' * 64, 'runnerSha256': 'd' * 64,
                       'dependencyManifestSha256': 'e' * 64}, 'Invalid fields in smoke'),
        ]
        for field, value, error in cases:
            with self.subTest(field=field):
                proof = copy.deepcopy(fixture())
                proof['predicate'][field] = value
                self.signed(proof)
                result = self.check()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)

        self.signed(json.dumps(fixture()).replace('"build": "passed"', '"build": "failed", "build": "passed"'))
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Duplicate JSON field', result.stderr)

    def test_no_smoke_requires_policy_permission(self):
        proof = fixture()
        proof['predicate']['smoke'] = {'status': 'not-required'}
        self.signed(proof)
        permitted = self.check(smoke=False)
        self.assertEqual(permitted.returncode, 0, permitted.stderr)
        self.assertNotEqual(self.check().returncode, 0)


if __name__ == '__main__':
    unittest.main()
