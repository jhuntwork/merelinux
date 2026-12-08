# System CA bundle ownership

## Decision

Keep the distro CA bundle at `/usr/share/mere/ca-bundle.pem`, owned by `ca-certs`.
Its bytes should follow the active system generation, including on upgrade and
rollback. Keep administrator-managed trust separate from that package-owned file.
Mere deliberately does not overwrite existing `/etc` files during activation;
CA refreshes should not require an exception to that rule.

## Staged rollout

1. Ship the package-owned bundle alongside the existing `/etc/ssl` paths. This
   stage changes no client defaults and does not migrate or delete local files.
   It lets new consumers require a `ca-certs` release that already provides the
   path, including on installations that upgrade packages one at a time.
2. Switch the curl and OpenSSL defaults together once the package-owned bundle is
   available to both, and retain explicit client overrides such as
   `SSL_CERT_FILE`. Test the cutover in Mere build namespaces: Mere 0.24
   seeds their minimal `/etc` from `/etc/ssl/certs/ca-certificates.crt`, but
   the projected `/usr/share` depends on the build profile. Audit rescue and
   container builds before removing any compatibility files. A host that
   installed its custom bundle at a legacy default path must
   have a documented transition to an explicit override **before** the default
   changes; preserving the file on disk is not enough if no consumer reads it.

Do not union the old default files into the new trust store as a compatibility
shortcut: that would keep roots trusted even after the distro removes them.
Do not overwrite or delete `/etc` files to perform the migration.

## Cutover checks

- A stock upgrade should make curl and Python/OpenSSL use the same current
  packaged roots. Test certificate validation and rejection of a root removed
  by the upgrade, not only the presence of a file.
- An explicit administrator override should remain byte-for-byte intact and
  continue to validate a chain anchored in the local CA.
- Upgrading or rolling back a generation should move the packaged bundle with
  the generation while leaving the administrator override alone.

The offline [CA upgrade probe](../../test/qemu/README.md#ca-bundle-upgrade-regression)
reproduces the legacy divergence and exercises administrator preservation.
Shipping the new file alone does not make the stock legacy probe pass; that
requires the consumer cutover.
