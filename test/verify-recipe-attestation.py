#!/usr/bin/env python3
"""Verify a detached Mere recipe smoke attestation; never build or run a package."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

STATEMENT = 'https://in-toto.io/Statement/v1'
PREDICATE = 'https://merelinux.org/attestation/recipe-smoke/v1'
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
    require_digest(args.package, PACKAGE, 'expected package')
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
    exact_fields(pred, 'repository tree recipe package arch smoke materials', 'predicate')
    for field in ('repository', 'tree', 'recipe', 'package', 'arch'):
        if pred[field] != getattr(args, field):
            raise ValueError(f'Attestation does not match expected {field}')
    exact_fields(pred['smoke'], 'runner exitCode', 'smoke')
    if (pred['smoke']['runner'] != 'recipe-smoke' or
            type(pred['smoke']['exitCode']) is not int or pred['smoke']['exitCode'] != 0):
        raise ValueError('Required installed-package smoke test did not pass')
    materials = pred['materials']
    exact_fields(materials, 'mereSha256 runnerSha256 dependencyManifestSha256', 'materials')
    for key, value in materials.items():
        require_digest(value, SHA256, key)

    subjects = proof['subject']
    if not isinstance(subjects, list) or len(subjects) != 1:
        raise ValueError('Expected exactly one tested package archive')
    subject = subjects[0]
    exact_fields(subject, 'name digest', 'archive subject')
    archive = subject['name']
    pattern = (re.escape(args.package) + r'-[A-Za-z0-9._+~:-]+-[0-9]+-' +
               re.escape(args.arch) + r'-[0-9a-f]{64}\.pkg\.tar\.zst')
    if not isinstance(archive, str) or not re.fullmatch(pattern, archive):
        raise ValueError('Archive name does not match expected package and architecture')
    exact_fields(subject['digest'], 'sha256', 'archive digest')
    archive_sha256 = subject['digest']['sha256']
    require_digest(archive_sha256, SHA256, 'archive SHA-256')
    return {'tree': args.tree, 'recipe': args.recipe, 'arch': args.arch,
            'archive': archive, 'archiveSha256': archive_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cosign', default='cosign')
    parser.add_argument('--public-key', type=Path, required=True,
                        help='trusted verifier key, not supplied by the attestation')
    parser.add_argument('--statement', type=Path, required=True)
    parser.add_argument('--bundle', type=Path, required=True)
    for item in ('repository', 'tree', 'recipe', 'package'):
        parser.add_argument(f'--{item}', required=True)
    parser.add_argument('--arch', choices=['x86_64'], required=True)
    try:
        result = verify(parser.parse_args())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'Recipe attestation rejected: {error}\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
