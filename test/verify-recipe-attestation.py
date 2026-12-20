#!/usr/bin/env python3
"""Verify a signed pre-delivery Mere recipe lifecycle attestation."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

STATEMENT = 'https://in-toto.io/Statement/v1'
PREDICATE = 'https://merelinux.org/attestation/recipe-lifecycle/v1'
SHA256 = re.compile(r'[0-9a-f]{64}')
GIT_OID = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})')
PACKAGE = re.compile(r'[a-z0-9][a-z0-9._+-]*')
MAX_BYTES = 64 * 1024


def read_bounded(path):
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError(f'Invalid evidence size: {path.name}')
    return data


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON field: {key}')
        result[key] = value
    return result


def exact_fields(value, fields, label):
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise ValueError(f'Invalid fields in {label}')


def require_digest(value, pattern, label):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f'Invalid {label}')


def verify(args):
    require_digest(args.tree, GIT_OID, 'expected Git tree')
    require_digest(args.workflow_sha256, SHA256, 'expected workflow digest')
    # Parse the same bytes Cosign verified, not a second read of a mutable file.
    statement_bytes = read_bounded(args.statement)
    bundle_bytes = read_bounded(args.bundle)
    with tempfile.TemporaryDirectory(prefix='mere-attestation-') as directory:
        statement = Path(directory) / 'statement.json'
        bundle = Path(directory) / 'bundle.json'
        statement.write_bytes(statement_bytes)
        bundle.write_bytes(bundle_bytes)
        # This pilot uses a key pinned by the caller's protected-base policy,
        # not keyless verification or a transparency log.
        subprocess.run([
            args.cosign, 'verify-blob', '--key', str(args.public_key.resolve()),
            '--bundle', str(bundle), '--insecure-ignore-tlog=true', str(statement),
        ], check=True, timeout=30)

    proof = json.loads(statement_bytes, object_pairs_hook=strict_object)
    exact_fields(proof, '_type predicateType subject predicate', 'statement')
    if proof['_type'] != STATEMENT or proof['predicateType'] != PREDICATE:
        raise ValueError('Unsupported attestation type')
    pred = proof['predicate']
    exact_fields(pred, 'repository tree recipe arch workflow validation build checks smoke mereSha256', 'predicate')
    for field in ('repository', 'tree', 'recipe', 'arch'):
        if pred[field] != getattr(args, field):
            raise ValueError(f'Attestation does not match expected {field}')
    exact_fields(pred['workflow'], 'name sha256 runId', 'workflow identity')
    workflow = pred['workflow']
    if workflow['name'] != args.workflow or workflow['sha256'] != args.workflow_sha256:
        raise ValueError('Attestation does not identify the approved workflow')
    require_digest(workflow['runId'], re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'), 'Swamp run ID')
    require_digest(pred['mereSha256'], SHA256, 'Mere executable SHA-256')
    for stage in ('validation', 'build'):
        if pred[stage] != 'passed':
            raise ValueError(f'Required {stage} did not pass')
    checks = pred['checks']
    if not isinstance(checks, dict) or set(checks) != set(args.require_check):
        raise ValueError('Recipe-check evidence does not match required checks')
    if any(status != 'passed' for status in checks.values()):
        raise ValueError('A required recipe check did not pass')

    subjects = proof['subject']
    if not isinstance(subjects, list) or not subjects:
        raise ValueError('Expected at least one build output')
    archives = {}
    suffix = (r'-[A-Za-z0-9._+~:-]+-[0-9]+-(?:' + re.escape(args.arch) +
              r'|any)-[0-9a-f]{64}\.pkg\.tar\.zst')
    for subject in subjects:
        exact_fields(subject, 'name digest', 'archive subject')
        archive = subject['name']
        if (not isinstance(archive, str) or archive in archives or
                not re.fullmatch(PACKAGE.pattern + suffix, archive)):
            raise ValueError('Invalid or duplicate build output archive')
        exact_fields(subject['digest'], 'sha256', 'archive digest')
        digest = subject['digest']['sha256']
        require_digest(digest, SHA256, 'archive SHA-256')
        archives[archive] = digest

    smoke = pred['smoke']
    if not args.smoke_required:
        if smoke != {'status': 'not-required'}:
            raise ValueError('Expected explicit not-required smoke evidence')
    else:
        exact_fields(smoke, 'status runner packages runnerSha256 dependencyManifestSha256', 'smoke')
        if smoke['status'] != 'passed' or smoke['runner'] != 'recipe-smoke':
            raise ValueError('Required installed-package smoke test did not pass')
        # The smoke test must have installed and checked every build output:
        # each subject once, under the package name the archive is built from.
        # One build gives every archive the same version, release and arch,
        # so stripping each package name must leave the same remainder. A
        # name cannot be moved to a sibling whose name extends it.
        tested = smoke['packages']
        if not isinstance(tested, list):
            raise ValueError('Smoke did not test every build output')
        names, smoked, builds = set(), set(), set()
        for item in tested:
            exact_fields(item, 'package archive archiveSha256', 'smoked package')
            package, archive = item['package'], item['archive']
            if (not isinstance(package, str) or not PACKAGE.fullmatch(package) or package in names
                    or not isinstance(archive, str) or not re.fullmatch(re.escape(package) + suffix, archive)
                    or archive not in archives or archive in smoked or archives[archive] != item['archiveSha256']):
                raise ValueError('Smoke did not test every build output')
            names.add(package)
            smoked.add(archive)
            builds.add(archive[len(package):-len('-' + '0' * 64 + '.pkg.tar.zst')])
        if smoked != set(archives) or len(builds) != 1:
            raise ValueError('Smoke did not test every build output')
        for key in ('runnerSha256', 'dependencyManifestSha256'):
            require_digest(smoke[key], SHA256, key)
    return {'tree': args.tree, 'recipe': args.recipe, 'arch': args.arch,
            'workflow': workflow, 'archives': archives, 'smoke': smoke['status']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cosign', default='cosign')
    parser.add_argument('--public-key', type=Path, required=True,
                        help='trusted verifier key, not supplied by the attestation')
    parser.add_argument('--statement', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    for item in ('repository', 'tree', 'recipe', 'workflow', 'workflow-sha256'):
        parser.add_argument(f'--{item}', required=True)
    parser.add_argument('--arch', choices=['x86_64', 'aarch64'], required=True)
    parser.add_argument('--require-check', action='append', default=[])
    smoke = parser.add_mutually_exclusive_group(required=True)
    smoke.add_argument('--smoke-required', action='store_true',
                       help='require a passing smoke test of every build output')
    smoke.add_argument('--no-smoke-required', action='store_true', help='policy permits no smoke test')
    try:
        result = verify(parser.parse_args())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Recipe attestation rejected: {error}\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
