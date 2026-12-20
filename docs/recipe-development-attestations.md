# Recipe development attestations

A recipe development attestation records that an authorized maintainer ran the
approved pre-delivery validation lifecycle against a committed Mere Linux tree.
It covers recipe validation, a package build for the declared architecture,
any recipe checks the policy requires, and installed-package smoke when required.
It does not cover publication, a subsequent rebuild, or a different merge tree.

## Producer contract

The signed payload is an in-toto Statement v1 with predicate type
`https://merelinux.org/attestation/recipe-lifecycle/v1`. Its subjects are the
recorded build output archive names and SHA-256 digests. The predicate contains:

| Field | Meaning |
| --- | --- |
| `repository`, `tree`, `recipe`, `arch` | `owner/name`, tested Git tree object ID, `category/name`, and build architecture |
| `workflow` | Approved workflow `name`, `sha256`, and the Swamp `runId` |
| `validation`, `build` | `passed` for each recorded required stage |
| `checks` | Map of policy-required check names to `passed`; empty when no extra checks are required |
| `smoke` | `status: not-required` if permitted by policy; otherwise `status: passed`, `runner: recipe-smoke`, `packages` with one `{package, archive, archiveSha256}` entry for every build subject, and `runnerSha256` and `dependencyManifestSha256` |
| `mereSha256` | SHA-256 of the Mere binary used for validation |

A smoke test covers every package the recipe builds. The guest installs all of
them in one profile, each pinned by the SHA-256 of its build subject, runs one
check for each, and requires that every package of the build in the resolution
is the candidate's. Repository priority only breaks ties between repositories,
so this check, not priority, is what keeps a published package from standing in
for one of the build's packages. The smoke record lists each package with the
archive it tested, and the verifier requires that list to match the subjects
exactly.

The workflow digest identifies the approved pre-delivery execution definition,
including nested workflow definitions and pinned extension versions. Define the
exact fingerprint inputs in the protected policy alongside the digest, so a
workflow or extension upgrade requires a reviewed policy update. The run ID
provides traceability; the verifier does not query Swamp for the run or treat a
run ID alone as proof. It relies on the trusted signer to vouch for the recorded
outcomes. Material hashes are recorded for provenance, not independently approved
by this verifier.

The producer must derive the statement from the actual workflow records and its
pinned source checkout, never from a caller-supplied list of passes. It may sign
only once required steps have succeeded. There must be no dependency on PR
creation or publishing for this part of the lifecycle. Keep the attestation key
separate from Mere's disposable package key and unavailable to untrusted recipe
code.

## Verification

The expected scope and public key must come from trusted policy, not from the
PR or the statement. A CI consumer should load the verifier and policy from the
protected base branch and derive the expected tree from the current PR head
without executing code from that head.

```sh
python3 test/verify-recipe-attestation.py \
    --public-key /trusted-policy/maintainer.pub \
    --statement /path/to/statement.json --bundle /path/to/bundle.json \
    --repository jhuntwork/merelinux --tree "$pr_head_tree" \
    --recipe extra/htop --arch x86_64 \
    --workflow "$approved_workflow" --workflow-sha256 "$approved_workflow_sha256" \
    --smoke-required
```

Use `--require-check NAME` once per required extra check. Specify
`--no-smoke-required` only if the trusted policy permits it; a PR cannot opt
out by deleting `smoke.json`. A failed, missing, or skipped required test is
not a pass. Each recipe and architecture required by policy must be covered.

The command uses a trusted Cosign 3 executable and a detached Sigstore bundle.
It verifies with the pinned key without relying on transparency-log evidence.
No Swamp installation, build, or QEMU guest is needed to verify the proof.

Keep the evidence outside the tested source tree. A tree-keyed Git ref can
carry it without changing the PR tree; the signature, not the ref, establishes
trust. A check that verifies the PR head must not claim the merge result was
tested unless its tree is identical.

## CI adoption

**Verify recipe lifecycle evidence** checks open PRs targeting `main` after
**Validate recipes** finishes on a PR head. It uses the completed run only as
an event, not as evidence: it matches the recorded commit to a current open PR
and never downloads artifacts from that run. You can also dispatch it manually
with the PR number. It uses `test/recipe-attestation-policy/` from the protected checkout, fetches
the PR head without executing its code, and checks its affected recipes.
The `recipe/lifecycle-evidence` commit status is scoped to the exact PR head;
a missing evidence ref leaves it pending, never successful. A new declaration requires smoke; a declaration
on the base branch cannot be removed through this check. A recipe
removal is reported separately because it has no candidate archive. The pilot
requires x86_64 and no extra named recipe checks.

After a successful Swamp signing run, publish a detached Git commit containing
only `statement.json` and `bundle.json` at its root. Push it to the canonical
ref on the target repository without force:

```text
refs/attestations/<tested-tree>/<category>/<recipe>/x86_64
```

For example, from a separate evidence checkout, push with
`git push origin "HEAD:refs/attestations/$tested_tree/extra/htop/x86_64"`.
Do not commit these files to the tested source branch or include private keys,
archives, or logs in the evidence ref. When publishing for an already-open PR,
notify GitHub **after** the push succeeds; publishing the ref alone does not
change the PR head:

```sh
gh api --method POST repos/jhuntwork/merelinux/dispatches \
    -f event_type=recipe-evidence-published \
    -f "client_payload[pull_request]=$pr_number" \
    -f "client_payload[head]=$tested_commit"
```

A stale notification cannot clear a newer PR head. If more than one recipe
needs evidence, notify after publishing the last ref. The existing recipe
syntax check remains active during the pilot; the evidence status is not a
required branch protection check yet. Keep the separate CI image smoke check for workflow/image changes:
it tests the CI environment, not a candidate recipe.

Run the verifier's local tests with disposable keys:

```sh
COSIGN=/absolute/path/to/cosign python3 test/recipe-attestation-test.py -v
```
