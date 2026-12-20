# QEMU guest tests

This directory contains developer test tooling, not an installer or a supported
end-user image format. The first probe establishes whether software-emulated
Linux can provide the namespace operations needed by Mere. It does not test Mere
builds, dinit, disk-backed boot, or a bootloader.

## Namespace smoke test

Host dependencies:

- A POSIX shell, `mktemp`, `cpio` with `newc` output, `gzip`, `timeout`, and common
  POSIX utilities. The shell syntax is POSIX; not all external tools are POSIX.
- `qemu-system-x86_64` with TCG, PC firmware, and serial-console support.
- An x86_64 Linux kernel supporting initramfs, serial console, user/mount/PID
  namespaces, procfs, sysfs, devtmpfs, and tmpfs, with those facilities built in.
- A static BusyBox with `sh`, `--install`, `mount`, `umount`, `unshare` (including
  user mapping and fork options), `cat`, `uname`, `sync`, and `poweroff`.

Run from the repository root:

```sh
sh test/qemu/namespace-smoke /absolute/path/to/vmlinuz /absolute/path/to/busybox
```

The inputs must be supplied explicitly; the script does not download or install
host software. Keep their versions and checksums with any reported test result.
An Ubuntu 6.8.0-138-generic kernel, Ubuntu static BusyBox 1.36.1, and QEMU 8.2.2
were used for the initial successful run. These are test inputs, not a distro
kernel or userspace decision.

The script creates a disposable initramfs, starts QEMU with software emulation,
and prints the guest serial log. No host root privileges, loop devices, mounts,
KVM, networking, or writable guest disk are required.

The guest checks that it can:

1. Boot Linux and run the probe as init.
2. Enter new user, mount, and PID namespaces and map its user/group to root.
3. Run as PID 1 and mount a private procfs showing only the namespace's init.
4. Mount, write/read, and unmount a tmpfs.
5. Report `NAMESPACE_PROBE_PASS` and power off.

The launcher returns success only when QEMU exits successfully and the pass marker
is present. Kernel panics, failed probes, missing inputs, and timeouts produce a
nonzero exit status. Temporary files are removed on exit; redirect output to keep
the serial log. The default timeout is 120 seconds:

```sh
QEMU_TIMEOUT=180 sh test/qemu/namespace-smoke "$kernel" "$busybox" > guest.log 2>&1
```

Set `QEMU` to an executable wrapper if your QEMU needs firmware or module paths.
The value is one executable path, not a shell command with arguments. For example,
a wrapper can set `QEMU_MODULE_DIR`, then use `exec qemu-system-x86_64` with `-L`
and `-bios` arguments followed by `"$@"`. No machine-specific paths are baked
into the harness.

## Next steps

Track harness work in jhuntwork/merelinux#635, distro boot work in #634, and the
overall dinit transition in #633. Disk boot and package-manager execution
are covered separately below; the namespace probe alone is not evidence for them.

## Disk-backed Mere/dinit smoke test

Run the complete preparation and boot flow with an explicit Mere binary and a
new results directory:

```sh
QEMU_TIMEOUT=120 sh test/qemu/dinit-smoke /absolute/path/to/mere \
    /absolute/new/results
```

The launcher creates a temporary root and calls `prepare-root` to download the
public configuration and key and install `linux`, `busybox`, and `dinit` into
profile `guest`. That same storage tree becomes the guest root: only the
profile's directory views are copied into place; the store is not copied into a
second staging tree. `mke2fs -d` populates a disposable ext4 disk directly from
that root. No host mounts, loop devices, KVM, or host namespaces are needed.

The supplied Mere binary must run on the host. Additional host tools are `curl`,
`sha256sum`, `readlink`, `truncate`, and `mke2fs` supporting directory population,
plus QEMU, `timeout`, and shell utilities. The launcher checks its assembly tools
before setup; `prepare-root` checks its own dependencies before downloading.
No host software is installed automatically.

The guest kernel must have ext4, IDE/ATA disk support, serial console, and
automatic devtmpfs mounting built in. QEMU loads the installed kernel directly
with `root=/dev/sda` and `init=/bin/dinit`; no initramfs is passed. The harness
supplies a minimal test-only service graph under `/etc`, verifies PID 1 and the
mounted root, then requests shutdown through dinit. Package `etc-defaults` are
not activated. Bootloader behavior, production boot services, shutdown ordering,
persistent-disk integrity, and package-manager service reconciliation remain
separate tests under #634.

The results directory must not already exist. It preserves `setup.log`,
`serial.log`, and `inputs/` outside the disposable root. Inputs include the Mere
version and SHA-256, host architecture, public configuration and key with hashes,
and resolved `profile.kdl` with package versions, releases, and content hashes.
The first run selects current published packages. Replay those identities with:

```sh
sh test/qemu/dinit-smoke /absolute/path/to/mere /absolute/new/replay-results \
    /absolute/previous/results/inputs
```

Replay requires the same Mere binary digest and host architecture and reuses the
recorded config and key. It still needs network access and repository retention
of the recorded packages and metadata; saved inputs are not an offline archive.
Initial configuration/key trust comes from HTTPS. Keep the recorded inputs with
reported results. A failed run retains available logs while deleting its
disposable root and disk. `QEMU_DISK_SIZE` defaults to `384M`; `QEMU` and
`QEMU_TIMEOUT` work as described above.

`prepare-root` can also be run separately for inspection:

```sh
sh test/qemu/prepare-root /absolute/path/to/mere /absolute/new/storage-root
```

It refuses an existing storage root, records inputs in `test-inputs/`, and accepts
a previous inputs directory as an optional third argument. Standalone setup
leaves its root in place, including partial state on failure. The combined boot
launcher always creates its own disposable root rather than reusing that state.

The initial successful disk-boot inputs were Mere linux 6.18.42-2, BusyBox
1.37.0-10, and dinit 0.22.1-1 (x86_64), with QEMU 8.2.2 TCG. These versions
record observed evidence rather than a frozen dependency set. The launcher
requires successful QEMU exit, the boot pass marker, dinit's kernel shutdown
message, and kernel power-off message. This remains developer tooling rather
than an end-user installer or production boot configuration.

Set `MERE_BOOT_ROOT_MODE=overlay` to run the same packaged boot cases with
`mere-boot`'s ephemeral tmpfs upper layer. The default is `direct`. The overlay
run keeps the kernel root read-only and verifies the existing dinit boot graph,
console, recovery, reboot, and shutdown behavior without changing the package
set or service ordering.

## Offline Mere shell/build smoke test

```sh
QEMU_TIMEOUT=120 sh test/qemu/mere-smoke /absolute/path/to/static/mere \
    /absolute/new/mere-results
```

This extends `dinit-smoke` using the same preparation, image assembly, shutdown,
and cleanup flow. Supply an x86_64 static ELF Mere binary (the published binary
is suitable). The additional host dependency is `readelf` for recording ELF
program headers and rejecting an interpreter-dependent executable. Preparation
also needs `sed`. The guest profile adds `zstd` and its dependencies so the guest
can decompress and inspect its freshly built archive. Other host requirements
are the same as the disk smoke test.

Host preparation downloads packages and metadata. QEMU has no network device:
the guest uses a `file:///guest-repo` mirror assembled from the signed upstream
metadata and downloaded package cache. Only the transport URL changes; the
upstream key, fingerprint, and signature verification remain in use. This mirror
currently expects the single public Mere repository configuration. It is not a
networking test.

After checking dinit and disk boot, the guest:

1. Runs the supplied Mere binary and enters profile `guest` to execute a marker.
2. Generates a disposable development signing key in its own home directory.
3. Builds the local `recipes/probe` fixture through Mere's isolated build path.
4. Decompresses and extracts the resulting package, requiring exactly one archive
   and the expected `usr/share/guest-probe/result` payload (`guest-build`).
5. Builds `recipes/fail`, requiring Mere exit status 1, the recipe's exit code 7
   in its diagnostic, and no package archive from that failing build.
6. Reports success and powers off through dinit.

The host requires all scenario markers as well as the normal shutdown markers
and successful QEMU exit. A failed guest probe prevents normal shutdown and the
host timeout returns failure. `serial.log` preserves build output and the failure
diagnostic; `inputs/` also records ELF headers, the guest repository configuration,
metadata/archive hashes, and fixture sources. The generated private key, built
archive, and guest filesystem are disposable and are not retained.

Replay with a third argument pointing at a prior **mere-smoke** `inputs/`
directory. Replay from a plain dinit run lacks the required zstd package and is
rejected before boot. As with `dinit-smoke`, host replay still needs network
access and repository retention; guest execution is offline. The fixture tests
Mere shell/build behavior, not production service integration or bootloader setup.

## Recipe-local installed-package smoke tests

A recipe may opt in by placing `smoke.json` beside `recipe.kdl`. The test
installs every package the recipe builds and runs one check for each, so the
declaration has a check for every package:

```json
{
  "tools": ["busybox"],
  "checks": [
    {
      "package": "pcre2",
      "argv": ["/usr/bin/pcre2grep", "-u", "-n", "^\\p{Lu}\\p{Ll}+ \\d{4}$"],
      "stdin": "Mere 2026\n",
      "timeoutSeconds": 10
    },
    {
      "package": "pcre2-dev",
      "argv": ["/bin/sh", "-ec", "test \"$(pcre2-config --libs8)\" = -lpcre2-8"],
      "timeoutSeconds": 20
    }
  ]
}
```

A recipe that builds one package may write its one check at the top level:

```json
{
  "package": "htop",
  "argv": ["/usr/bin/htop", "--version"],
  "timeoutSeconds": 10
}
```

Each check names a package, and the checks must name exactly the recipe's
`package` blocks, each once. `argv` starts with an absolute executable path and
is passed literally, without a shell. Optional `stdin` supplies a UTF-8
fixture of at most 64 KiB to the command. A check must return nonzero on
failure. Check what the package is for: run a program, load a shared library
(`ldd` is part of musl), or, for a `-dev` package, compare its pkg-config
metadata, headers and `*-config` script with the installed version and confirm
its static libraries are archives. Optional `tools` lists one to eight public
packages, for example `busybox` for `/bin/sh` or `pkgconf` for `pkg-config`,
that are added to the guest profile; a tool cannot be a package of the recipe.
Tools come from the public dependency snapshot, so the test needs `--deps`.
`timeoutSeconds` bounds one check (1–600 seconds), and the checks together may
take at most 600 seconds. System scenarios such as packaged D-Bus startup
belong in the separate boot suite below.

Pull request validation checks a declaration when `smoke.json` or its adjacent
`recipe.kdl` changes, and checks all declarations when the validator changes.
This validates the declaration only; it does not build packages or boot QEMU.

```sh
python3 test/qemu/recipe-smoke validate recipes/extra/pcre2
python3 test/qemu/recipe-smoke run \
    /absolute/path/to/static/mere /absolute/new/candidate-results \
    /path/to/signed/local/repo /path/to/signing-public-key.pub \
    recipes/extra/pcre2 10.50-1 \
    --package "pcre2:$pcre2_sha256" --package "pcre2-dev:$pcre2_dev_sha256"
```

Give `--package PACKAGE:ARCHIVE_SHA256` once for every package the recipe
built. For packages with runtime dependencies, such as `recipes/core/python`,
add `--deps /path/to/public-snapshot`. The directory contains `repo.db`,
`repo.db.sig`, and a `packages/` directory with the required archives from that
signed public repository snapshot. Include only the archives needed by the
probe; the guest cannot fetch missing dependencies. The dependency snapshot
uses the same public repository key as boot preparation. The test resolves the
build's packages and their runtime dependencies, not an entire release set.

The runner accepts the signed local development repository from `mere dev
import` (`repo.db`, `repo.db.sig`, and `packages/`), its public key, the build's
exact `version-release`, and the lowercase SHA-256 of each x86_64 archive. No
private key is needed. It reads package identity from the signed `repo.db` and
builds archive names from it; it does not parse file names. The repository
must hold exactly the checked packages: an unchecked package, a missing one, a
package for another architecture, or a different `version-release` stops the
run. The launcher hashes every archive and copies them all. Mere verifies
repository signatures and realizes one fresh profile that requests every
package of the build, each pinned to its store content hash. Repository
priority only breaks ties, so a package of the same build could otherwise
resolve to a public one with a different version. Before running the checks,
the guest requires each package of this build in the resolved profile with the
candidate's content hash, and requires that each archive was installed from the
staged copy. An archive already in the boot guest's cache is not accepted as
evidence of a candidate install.

The guest runs every check, even after one fails, and prints
`CANDIDATE_CHECK package=NAME exit=CODE` for each. It prints
`CANDIDATE_PACKAGE_SMOKE_PASS` only when every check exited 0.

The x86_64 runner uses the disk-backed boot tools, Python 3, `readelf`, a static
Mere binary (tested with 0.29.0), and, when not root, `unshare` (or `bwrap`
when there is no `unshare`) with unprivileged user namespaces. Host
preparation may use the network; the guest has no
network device. No host mounts, KVM, or loop devices are required. Increase
`QEMU_DISK_SIZE` for larger candidates or dependency mirrors. The runner gives
the guest 180 seconds for boot, installation and power-off plus the checks'
declared time; a larger `QEMU_TIMEOUT` raises that limit. Installing a
candidate with large dependencies, such as Python and Perl, takes longer than
dinit's default start timeout of 60 seconds under emulation.

Results include `setup.log`, `serial.log`, the resolved profile when available,
and `inputs/` with boot identities, archive and repository hashes, each check's
exact argv, and the declaration. The serial log records each check's exit
status. Success requires `CANDIDATE_PACKAGE_SMOKE_PASS` and a clean guest
power-off.

## CA bundle upgrade regression

```sh
QEMU_TIMEOUT=120 sh test/qemu/ca-upgrade-smoke \
    /absolute/static/mere /absolute/new/ca-upgrade-results \
    /path/to/trust-inputs /path/to/before-repo /path/to/after-repo
```

Supply the official `config.kdl` and `mere.pub` in `trust-inputs` (for example
from a previous QEMU run's `inputs/`), and two snapshots of the same public
repository (`repo.db`, `repo.db.sig`, and `packages/`). Keep the snapshots and
archives together. The before snapshot must make `linux`, `busybox`, `dinit`,
`python`, and `ca-certs` and their dependencies installable. The before package must
provide regular `/etc/ssl` defaults and a bundle at `/usr/share/mere/ca-bundle.pem`.
The after snapshot must upgrade `ca-certs` to a package that ships symlink
defaults. For example, use `ca-certs` 8.23.0-3 before and 8.23.0-4 after; Python
can stay on the same version. Only include the archives needed for initial
installation and upgrade (including new dependencies) to keep the disposable
disks small. The launcher changes only the repository transport URLs. Mere
still verifies the public metadata and package signatures. Neither host
preparation nor the guest needs network access.

- **Stock paths:** The fixture removes only the untouched defaults in the
  disposable guest, so the next activation tests unoccupied `/etc/ssl` paths.
  It verifies all three relative symlinks, rolls back and forward to check that
  the same links follow the active generation, then deletes the obsolete
  generation and runs `mere store clean`. The test requires the old bundle's
  store object to be gone and all three links to still resolve to the active one.
- **Administrator trust:** The fixture adds a local test CA to `/etc/ssl/cert.pem`
  before upgrading. It requires all three existing files to survive byte for
  byte and Python to still load the local CA through its default SSL context.
  It does not expect Mere to migrate any existing files.

Both scenarios preserve their profile/package identities, signed input hashes,
setup logs, and serial logs. This opt-in test requires the disk-backed smoke-test
tools, a static x86_64 Mere binary at version 0.25.0 or later, `readelf`,
`openssl`, Python 3, and, when not root, `unshare` with unprivileged user
namespaces.

## Published boot contract

```sh
QEMU_TIMEOUT=180 sh test/qemu/packaged-boot-smoke /absolute/path/to/mere \
    /absolute/new/boot-results
```

This x86_64 launcher installs the published `linux`, `busybox`, `dinit`, `shadow`,
`mdevd`, `mere-boot`, and `dbus` packages into a fresh **system** profile with the dinit
provider selected. Mere activates their `/etc` defaults and generates their
service definitions. The launcher keeps the packaged boot graph and helpers;
it adds only machine configuration, an optional serial login, and a test service
that records whether `/run` and an fstab filesystem are still mounted when it
stops. No recipes are built and no production services are replaced.

Host requirements are Python 3.9 or later, a host-runnable Mere binary, an
x86_64 host, QEMU with TCG/PC firmware, `mke2fs`, `e2fsck`, `debugfs`, `openssl`,
`bwrap`, and the `prepare-root` utilities listed above. QEMU, `openssl` and
`bwrap` are available as the `qemu`, `openssl` and `bubblewrap` Mere packages.
Activating the system profile and populating the disk with `mke2fs -d` need
root, so unless it is already run as root the launcher re-executes itself under
`bwrap --unshare-user --uid 0 --gid 0`. That needs unprivileged user namespaces
but no real root privileges, host mounts, loop devices, KVM, or automatic host
software installation. The packaged kernel needs the built-in disk/filesystem
facilities described above.
`QEMU` accepts one executable or wrapper path. `QEMU_TIMEOUT` is the deadline in
seconds for each scenario (including both reboot cycles); `QEMU_DISK_MIB`
defaults to 512 per disposable image.

Five independent ext4 images exercise:

1. Boot from a read-only root through `/sbin/init`, authenticate through the
   packaged serial getty/login, check foundational mounts, runtime permissions,
   hostname, coldplug completion directory and the dinit control socket, then
   power off.
2. Repeat those checks, write persistent data, reboot, authenticate again, verify
   the data and first shutdown's service-stop record, and power off.
3. Fail a required fstab mount, wait for dinit's boot-failure menu, select `e`,
   reject an incorrect password, accept the fixture root password, and verify
   root identity and a working `dinitctl` before explicitly powering off.
4. Log in as the unprivileged fixture user `pamtest` (same public password),
   which exercises `pam_unix` and its setuid `unix_chkpwd` helper for a
   non-root caller. Check that a wrong password is rejected and the getty offers
   a new login, that `pam_nologin` refuses `pamtest` while `/run/nologin`
   exists and still lets root in, and that `pamtest` can log in again once the
   file is removed.
5. Start the packaged `dbus` service through dinit, wait for the system bus
   socket, and check that root and `pamtest` can both call `ListNames` on it.
   As `pamtest`, also start a fresh session with the packaged default config
   via `dbus-run-session` and call `ListNames` on the session bus.
   The fixture adds a `messagebus` account, which the daemon needs to drop
   privileges; Mere does not create accounts.

QEMU has no network device and directly loads the packaged kernel, without an
initramfs or bootloader. Each image must pass `e2fsck -fn` before and after boot;
the checker never repairs a filesystem. Successful normal shutdowns must leave
one stop record per boot proving the runtime and fstab mounts survived service
shutdown. Recovery must show exactly one menu and no reboot. Failed commands,
missing markers, unexpected menus, timeouts, and inconsistent filesystems fail
the launcher.

The root account and its public password `mere-guest-test` are **disposable test
fixtures**, not package defaults or installation guidance. Never boot these
images with networking or use this account configuration on an actual system.
The temporary root and disks are deleted, including on failure. The new results
directory retains setup/serial/assembly logs, before/after filesystem reports,
and stop records. `inputs/` records the Mere binary digest/version, package
identities, upstream configuration/key and hashes, effective provider config,
kernel digest, QEMU version, and test driver/fixtures.

Replay package identities and trust inputs with:

```sh
QEMU=/path/to/qemu-wrapper sh test/qemu/packaged-boot-smoke /absolute/path/to/mere \
    /absolute/new/replay-results /absolute/previous/boot-results/inputs
```

Use inputs from this launcher. Replay requires the same Mere digest and host
architecture, network access during preparation, and retention of the recorded
packages by the repository. It is not an offline archive. QEMU version and host
tools are recorded or supplied separately; replay does not pin them. Guest
execution is offline. This covers the minimum packaged boot contract under #634;
bootloader setup, package upgrade/removal/rollback, and broader service lifecycle
behavior remain separate work.

## Service and package lifecycle

```sh
QEMU_TIMEOUT=600 sh test/qemu/lifecycle-smoke /absolute/path/to/static/mere \
    /absolute/new/lifecycle-results
```

This uses the published boot system above and runs the supplied static x86_64
Mere binary inside the guest. Additional host dependency: `readelf`. Guest
preparation makes a file-backed mirror from the verified upstream metadata and
package cache. Only the repository transport URL changes; signature and key
fingerprint checks remain enabled. There is no guest network device.

The guest generates a disposable signing key and builds two releases of the
`guest-lifecycle` fixture using `--no-cache`. It imports those signed archives
into a temporary local repository, then checks:

- Install and upgrade realize the right native service definitions, including
  services added and removed between package releases.
- Removal removes package-owned service definitions; generation activation
  restores the earlier package version and service set.
- Administrator service overrides and an edited `/etc` configuration survive
  upgrade, removal, and rollback.
- The upgraded daemon runs its new payload; the rolled-back daemon runs the
  earlier payload. Services are explicitly stopped/unloaded before removal and
  rollback; automatic restart or live reconciliation is not asserted.
- Start, stop, restart, SIGHUP reload, detailed status, and log retrieval work.
  PID changes distinguish restart from reload.
- Enable changes persistent boot intent without starting a stopped daemon.
  Disable leaves a running daemon's PID unchanged. Status reports persistent
  intent independently of live state.
- Across two actual reboots, enabled services start and disabled services stay
  stopped. The system completes three boot/shutdown cycles with the packaged
  graph, preserved data, and mount-lifetime records. Read-only filesystem checks
  bracket the complete three-cycle scenario.

The launcher reports success only after every phase and the final power-off.
Failures shut the guest down and leave the failing command in `serial.log`;
missing markers or failed filesystem checks make the host command fail. The
per-scenario timeout includes package builds and all three boot cycles.

The selected Mere binary must implement these service semantics; an older
release with a known lifecycle defect should fail, rather than skip the check.
The optional third argument replays the package identities and trust inputs,
with the same binary-digest and repository-retention requirements as the boot
launcher. The results also retain ELF headers, offline mirror hashes/config,
and lifecycle fixture sources. The private development key and guest-built
archives are discarded with the guest disk. This remains developer tooling,
not an installer, a bootloader test, or a claim of automatic running-service
replacement during package transactions.
