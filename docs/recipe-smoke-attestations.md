# Recipe smoke attestations

A recipe smoke attestation records that an authorized maintainer tested an
installed candidate package before submitting a change. It is not a production
package signature and does not prove that a later rebuild produced the same
archive. The v1 proof covers one tested x86_64 archive and the exact Git tree
used for the test, not a different prospective merge tree.

## Evidence format

The payload is an in-toto Statement v1 with predicate type
`https://merelinux.org/attestation/recipe-smoke/v1`, signed as a blob with a
detached Cosign bundle. The single subject names the candidate archive and
records its SHA-256. The predicate contains:

| Field | Meaning |
| --- | --- |
| `repository`, `tree` | GitHub `owner/name` and Git tree object ID of the tested checkout |
| `recipe`, `package`, `arch` | Recipe identifier (`category/name`), tested package output, and architecture |
| `smoke` | `runner: "recipe-smoke"` and integer `exitCode: 0` |
| `materials.mereSha256` | SHA-256 of the Mere binary used by the run |
| `materials.runnerSha256` | SHA-256 of the runner's checksum manifest |
| `materials.dependencyManifestSha256` | SHA-256 of the dependency snapshot's `SHA256SUMS` |

A runner checksum manifest consists of `sha256sum`-format lines, sorted by
repository-relative path, for `candidate-probe`, `candidate-smoke`,
`dinit-smoke`, `prepare-root`, and `recipe-smoke` under `test/qemu/`.
Retain the manifest, logs, and resolved profile alongside the run for diagnosis.
The verifier checks the signed material digests are present; v1 does not
independently approve particular tool or dependency digests.

A producer must build and test from a checkout of the committed tree it
claims, obtain the archive digest and test outcome from that same Swamp run,
and sign only on success. Use a dedicated attestation key, separate from the
disposable Mere package-signing key. Do not let untrusted build code access the
attestation key. A signature establishes who vouches for the evidence, not the
integrity of a compromised signing host.

## Verification

Supply the expected identity and a trusted public key from policy independent
of the proof (for CI, load the verifier and key from the protected base branch).
Derive the expected tree from the current PR head, without executing its code.
Then run, for example:

```sh
python3 test/verify-recipe-attestation.py \
    --public-key /trusted-policy/maintainer.pub \
    --statement /path/to/statement.json --bundle /path/to/bundle.json \
    --repository jhuntwork/merelinux --tree "$pr_head_tree" \
    --recipe extra/htop --package htop --arch x86_64
```

Use a trusted Cosign 3 binary; `--cosign` selects its executable. Verification
uses the pinned public key, without relying on transparency-log evidence. It
checks the signature before parsing the statement, then checks the expected
identity and success claim. Verification requires neither Swamp nor QEMU.

Keep the evidence outside the tested source tree. A tree-keyed Git ref can
carry it without changing the PR tree; the signature, not the ref, establishes
trust. For a PR check, use protected-base policy to select the required recipes,
packages and architectures. Verify the current head and do not report that the
merge result was tested unless its tree is identical to the attested one.

The verifier is standalone. This repository does not yet enroll an
attestation key, fetch evidence automatically, or run the verifier on PRs.
To run the verifier's tests locally with disposable keys:

```sh
COSIGN=/absolute/path/to/cosign python3 test/recipe-attestation-test.py -v
```
