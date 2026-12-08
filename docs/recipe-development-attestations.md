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
| `smoke` | `status: not-required` if permitted by policy; otherwise `status: passed`, `runner: recipe-smoke`, `archive` and `archiveSha256` matching a build subject, and `runnerSha256` and `dependencyManifestSha256` |
| `mereSha256` | SHA-256 of the Mere binary used for validation |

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
    --smoke-package htop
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

This verifier does not enroll a key, attach evidence to Git refs, or change
GitHub Actions. Once the Swamp producer and evidence lookup are in place, the
recipe syntax-only check can be replaced by lifecycle evidence verification.
Keep the separate CI image smoke check for workflow/image changes: it tests the
CI environment, not a candidate recipe.

Run the verifier's local tests with disposable keys:

```sh
COSIGN=/absolute/path/to/cosign python3 test/recipe-attestation-test.py -v
```
