#!/usr/bin/env python3
"""Exercise the recipe smoke declaration rules without booting QEMU."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RUNNER = Path(__file__).parent / 'qemu' / 'recipe-smoke'
RECIPE = '''recipe {
    name "pcre2"
    version "10.50"
    release 1
}

package "pcre2" {
    files "usr/bin/"
}

package "pcre2-dev" {
    files "usr/include/"
}
'''


def check(package, **extra):
    return {'package': package, 'argv': ['/usr/bin/true'], 'timeoutSeconds': 10, **extra}


class DeclarationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='mere-smoke-test-')
        self.addCleanup(directory.cleanup)
        self.recipe = Path(directory.name) / 'pcre2'
        self.recipe.mkdir()
        (self.recipe / 'recipe.kdl').write_text(RECIPE)

    def validate(self, spec, recipe=RECIPE):
        (self.recipe / 'recipe.kdl').write_text(recipe)
        (self.recipe / 'smoke.json').write_text(json.dumps(spec))
        return subprocess.run([sys.executable, RUNNER, 'validate', self.recipe],
                              text=True, capture_output=True, timeout=30)

    def assertRejected(self, spec, message, recipe=RECIPE):
        result = self.validate(spec, recipe)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)

    def test_checks_cover_every_package(self):
        result = self.validate({'checks': [check('pcre2'), check('pcre2-dev')]})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRejected({'checks': [check('pcre2')]}, 'missing: pcre2-dev')
        self.assertRejected({'checks': [check('pcre2'), check('pcre2-dev'), check('other')]},
                            'not built by this recipe: other')
        self.assertRejected({'checks': [check('pcre2'), check('pcre2'), check('pcre2-dev')]},
                            'exactly one check')

    def test_single_package_form(self):
        single = RECIPE[:RECIPE.index('package "pcre2-dev"')]
        result = self.validate(check('pcre2'), single)
        self.assertEqual(result.returncode, 0, result.stderr)
        # The single-check form cannot leave a second package untested.
        self.assertRejected(check('pcre2'), 'missing: pcre2-dev')

    def test_tools(self):
        checks = [check('pcre2'), check('pcre2-dev')]
        result = self.validate({'tools': ['busybox', 'pkgconf'], 'checks': checks})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRejected({'tools': ['pcre2-dev'], 'checks': checks}, 'tool cannot be a package')
        self.assertRejected({'tools': ['busybox', 'busybox'], 'checks': checks}, 'distinct')

    def test_check_fields(self):
        cases = [
            (check('pcre2', argv=['true']), 'absolute executable'),
            (check('pcre2', timeoutSeconds=0), 'timeoutSeconds'),
            (check('pcre2', stdin=1), 'stdin'),
            ({**check('pcre2'), 'extra': 1}, 'needs package, argv'),
        ]
        for bad, message in cases:
            with self.subTest(message=message):
                self.assertRejected({'checks': [bad, check('pcre2-dev')]}, message)
        self.assertRejected({'checks': [check('pcre2', timeoutSeconds=600), check('pcre2-dev')]},
                            'at most 600 seconds')
        self.assertRejected({'checks': [], 'tools': ['busybox']}, 'non-empty')
        self.assertRejected({'checks': [check('pcre2'), check('pcre2-dev')], 'package': 'pcre2'},
                            'only checks and tools')

    def test_unexpected_package_declaration(self):
        self.assertRejected({'checks': [check('pcre2')]},
                            'Unexpected package declaration',
                            RECIPE.replace('package "pcre2-dev" {', 'package "pcre2-dev" name="x" {'))
        # A package written anywhere but the start of a line cannot hide from the checks.
        for hidden in ['  package "pcre2-dev" {', '\tpackage "pcre2-dev" {',
                       '}; package "pcre2-dev" {', '/-package "pcre2-dev" {']:
            with self.subTest(hidden=hidden):
                self.assertRejected({'checks': [check('pcre2')]}, 'start of a line',
                                    RECIPE.replace('package "pcre2-dev" {', hidden))

    def test_run_requires_every_package(self):
        (self.recipe / 'smoke.json').write_text(json.dumps({'checks': [check('pcre2'), check('pcre2-dev')]}))
        result = subprocess.run([
            sys.executable, RUNNER, 'run', '/m', '/r', '/repo', '/key', self.recipe, '10.50-1',
            '--package', 'pcre2:' + 'a' * 64,
        ], text=True, capture_output=True, timeout=30, env={**os.environ, 'PATH': '/usr/bin:/bin'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('exactly the packages', result.stderr)
        # A caller that names one package positionally, as before, is refused.
        result = subprocess.run([
            sys.executable, RUNNER, 'run', '/m', '/r', '/repo', '/key', self.recipe, '10.50-1', 'a' * 64,
        ], text=True, capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
