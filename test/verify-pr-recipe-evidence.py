#!/usr/bin/env python3
"""Find signed evidence for each changed recipe at an exact PR head tree."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

RECIPE = re.compile(r'recipes/([a-z0-9][a-z0-9._+-]*/[a-z0-9][a-z0-9._+-]*)/')
OID = re.compile(r'[0-9a-f]{40}')
MAX_BLOB = 64 * 1024


class MissingEvidence(ValueError):
    pass


def git(*args, allow_failure=False):
    result = subprocess.run(['git', *args], capture_output=True, timeout=90)
    if not allow_failure and result.returncode:
        raise ValueError(f'git {args[0]} failed: {result.stderr.decode(errors="replace").strip()}')
    return result


def blob(revision, path, optional=False):
    listing = git('ls-tree', '-z', revision, '--', path).stdout
    if not listing and optional:
        return None
    match = re.fullmatch(rb'100(?:644|755) blob ([0-9a-f]{40})\t[^\x00]+\x00', listing)
    if not match:
        raise ValueError(f'Expected one regular file: {path}')
    oid = match[1].decode('ascii')
    if not 0 < int(git('cat-file', '-s', oid).stdout) <= MAX_BLOB:
        raise ValueError(f'Invalid evidence or declaration size: {path}')
    return git('cat-file', 'blob', oid).stdout


def smoke_packages(revision, recipe):
    """The packages a recipe's smoke test checks, or None without a declaration.

    A declaration checks every package the recipe builds, either as a list of
    checks or, for one package, as a single top-level check.
    """
    data = blob(revision, f'recipes/{recipe}/smoke.json', optional=True)
    if data is None:
        return None
    spec = json.loads(data)
    checks = spec.get('checks', [spec]) if isinstance(spec, dict) else None
    packages = [check.get('package') if isinstance(check, dict) else None for check in checks or []]
    if not packages or any(not isinstance(package, str) or not re.fullmatch(r'[a-z0-9][a-z0-9._+-]*', package)
                           for package in packages):
        raise ValueError(f'Invalid package in recipes/{recipe}/smoke.json')
    return set(packages)


def candidate_recipes(base, head):
    paths = git('diff', '--name-only', '--no-renames', '-z', f'{base}...{head}', '--', 'recipes/').stdout
    result = set()
    for path in paths.decode('utf-8').split('\0'):
        if not path:
            continue
        match = RECIPE.match(path)
        if not match:
            raise ValueError(f'Unrecognized recipe path: {path!r}')
        result.add(match[1])
    return sorted(result)


def verify(args):
    if any(not OID.fullmatch(value) for value in (args.head, args.base)):
        raise ValueError('Expected full Git object IDs for head and base')
    head_tree = git('rev-parse', args.head + '^{tree}').stdout.decode().strip()
    if not OID.fullmatch(head_tree):
        raise ValueError('Invalid head tree')
    policy_dir = Path(__file__).resolve().parent / 'recipe-attestation-policy'
    policy = json.loads((policy_dir / 'policy.json').read_text())
    # The caller runs this file from the protected branch, without checking out
    # the PR head or evidence branch. Only those objects are read as data.
    missing = []
    for recipe in candidate_recipes(args.base, args.head):
        path = f'recipes/{recipe}/recipe.kdl'
        recipe_entry = git('ls-tree', '-z', args.head, '--', path).stdout
        if not recipe_entry:
            directory = git('ls-tree', '-z', args.head, '--', f'recipes/{recipe}').stdout
            if directory:
                raise ValueError(f'{recipe}: directory remains without recipe.kdl')
            print(f'{recipe}: recipe removed; no candidate archive to verify', flush=True)
            continue
        if not re.fullmatch(rb'100(?:644|755) blob [0-9a-f]{40}\t[^\x00]+\x00', recipe_entry):
            raise ValueError(f'{recipe}: recipe.kdl is not a regular file')
        base_packages = smoke_packages(args.base, recipe)
        head_packages = smoke_packages(args.head, recipe)
        if base_packages is not None and head_packages is None:
            raise ValueError(f'{recipe}: protected base requires a smoke test; cannot remove it in this check')
        # The signed evidence shows that every package the head builds was
        # checked. A package the base checks cannot lose its check here, even
        # by removing the package from the recipe.
        if base_packages is not None:
            dropped = sorted(base_packages - head_packages)
            if dropped:
                raise ValueError(f'{recipe}: protected base checks {", ".join(dropped)}; '
                                 'cannot drop that coverage in this check')
        smoke = base_packages is not None or head_packages is not None
        arch = policy['architecture']
        if arch != 'x86_64':
            raise ValueError('Pilot policy supports only x86_64')
        ref = f'refs/attestations/{head_tree}/{recipe}/{arch}'
        # ls-remote distinguishes a missing ref (exit 2) from transport or
        # permission errors. Never accept a previously cached local ref.
        listed = git('ls-remote', '--exit-code', args.remote, ref, allow_failure=True)
        if listed.returncode == 2:
            missing.append(recipe)
            continue
        if listed.returncode:
            raise ValueError(f'{recipe}: could not check remote evidence at {ref}')
        fetched = git('fetch', '--no-tags', '--no-recurse-submodules', args.remote, ref, allow_failure=True)
        if fetched.returncode:
            raise ValueError(f'{recipe}: could not fetch evidence at {ref}')
        commit = git('rev-parse', 'FETCH_HEAD^{commit}').stdout.decode().strip()
        with tempfile.TemporaryDirectory(prefix='mere-pr-evidence-') as scratch:
            statement = Path(scratch) / 'statement.json'
            bundle = Path(scratch) / 'bundle.json'
            statement.write_bytes(blob(commit, statement.name))
            bundle.write_bytes(blob(commit, bundle.name))
            command = [sys.executable, str(policy_dir.parent / 'verify-recipe-attestation.py'),
                       '--cosign', args.cosign, '--public-key', str(policy_dir / 'maintainer.pub'),
                       '--statement', str(statement), '--bundle', str(bundle),
                       '--repository', policy['repository'], '--tree', head_tree,
                       '--recipe', recipe, '--arch', arch,
                       '--workflow', policy['workflow'], '--workflow-sha256', policy['workflowSha256']]
            command += ['--smoke-required'] if smoke else ['--no-smoke-required']
            subprocess.run(command, check=True, timeout=45)
    if missing:
        raise MissingEvidence(f'Awaiting trusted evidence for {", ".join(missing)} at tree {head_tree}')
    print(f'Checked recipe lifecycle evidence for PR head tree {head_tree}; merge result not tested.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--head', required=True)
    parser.add_argument('--cosign', default='cosign')
    args = parser.parse_args()
    args.remote = os.environ.get('MERE_ATTESTATION_REMOTE', 'origin')
    try:
        verify(args)
    except MissingEvidence as error:
        parser.exit(3, f'{error}\n')
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f'PR recipe evidence rejected: {error}\n')


if __name__ == '__main__':
    main()
