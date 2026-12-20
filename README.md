# Mere Linux

Mere Linux is an independent Linux distribution built on
[musl](https://musl.libc.org/) libc and its own package manager,
[`mere`](https://github.com/jhuntwork/mere). This repository holds the package
recipes that define the distribution, the tests that check them, and a few
helper scripts. The project's home is <https://merelinux.org>.

## What makes it different

- **A package manager with a store.** `mere` keeps every package as an
  immutable, content-addressed object under `/mere/store`. A profile is a set
  of symlinks into the store, and each change to a profile creates a new
  generation. Switching generations and rolling back are atomic, and several
  versions of a package can coexist.
- **Isolated builds.** Recipes are [KDL](https://kdl.dev/) files. `mere`
  builds each one in a Linux user namespace that contains only the
  dependencies the recipe lists.
- **A small, replaceable userland.** musl instead of glibc, LLVM/Clang instead
  of a GNU-first toolchain, and BusyBox for the base utilities.
- **dinit for init and services.** Recipes declare services, and `mere enable`,
  `start`, `stop` and `status` control them. Device events are handled by
  mdevd, with skalibs and utmps alongside it.
- **`/etc` belongs to you.** Packages ship defaults, and `mere etc` shows where
  your files differ from them without overwriting your changes.

The [Tour of Mere](https://merelinux.org/tour/) walks through these ideas with
examples.

## Status

Mere Linux is under active development, and rough edges are expected. The
maintainer runs a system that boots, uses the network, and runs a Wayland
desktop and Firefox. There is no installer yet, so setting up your own system
means doing the steps by hand. An installer is planned.

## Try it

### On your current Linux system

`mere` is one static binary, and everything it manages lives under `/mere`, so
it can run beside your normal distribution without changing it. Download the
binary for your architecture (x86_64 or aarch64) from the
[latest release](https://github.com/jhuntwork/mere/releases/latest), then:

```sh
sudo install -m 755 mere /usr/local/bin/
sudo mere store init
mere profile create test
mere install -p test python
mere shell -p test
```

`mere shell` opens a shell in which the profile's packages are available, and
`exit` returns you to your own system. The `mere`
[Try It guide](https://github.com/jhuntwork/mere#try-it) explains each step and
what to explore next.

### In a container

```sh
docker run --rm -it mere/base
```

[`mere/base`](https://hub.docker.com/r/mere/base) contains `mere`, BusyBox and
the CA bundle. [`mere/ci`](https://hub.docker.com/r/mere/ci) adds the build
toolchain. Both are published for amd64 and arm64, and a `v<version>` tag
selects a particular `mere` release.

### On a disk of its own

Without an installer, a bare-metal or virtual-machine system is assembled by
hand: partition and format a disk, initialize a Mere root on it
(`mere --root PATH store init`), install packages into that root, and write the
configuration. This repository has the packages such a system needs, including
`linux`, `dinit`, `busybox` and the `limine` bootloader. The scripts in
[`misc-util/`](misc-util/) and [docs/rescue-image.md](docs/rescue-image.md)
show one way to assemble a bootable disk image from Mere packages. The
[Discord](https://discord.gg/t2xeTVdutx) is the best place to ask for help.

## What is in the repository

| Path                 | Contents                                                                     |
| -------------------- | ---------------------------------------------------------------------------- |
| `recipes/core/`      | What is needed to install, build, manage and repair a system                 |
| `recipes/extra/`     | Development tools, libraries, runtimes and utilities                         |
| `recipes/desktop/`   | The graphical desktop stack and its applications                             |
| `docs/`              | Design notes and the build-evidence documentation                            |
| `misc-util/`         | Scripts that assemble disk and rescue images                                 |
| `test/`              | QEMU smoke tests, `mere` contract tests, and the build-evidence verification |

Each package has its own directory, `recipes/<category>/<package>/`, holding
`recipe.kdl`, plus any patches, config files and sources the recipe bundles. A
package may also have a `smoke.json`, a test that installs every package the
recipe builds in a virtual machine and runs a check against each. The categories only organize
the tree. Every package is published to one repository,
`https://pkgs.merelinux.org/mere`, for each architecture the recipe lists.

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) covers the recipe format, building and
testing a recipe locally, and the commit message rules. In short:

```sh
mere dev validate recipes/<category>/<package>/recipe.kdl
mere dev build recipes/<category>/<package>/recipe.kdl
```

When a recipe change merges to `main`, CI builds it and publishes the packages.
A pull request also gets a `recipe/lifecycle-evidence` check, which verifies a
signed build record for the exact tree. See
[docs/recipe-development-attestations.md](docs/recipe-development-attestations.md).

## Community

Join the [Discord](https://discord.gg/t2xeTVdutx), or open an issue or pull
request here. The project's use of AI is described in
[On AI](https://merelinux.org/posts/on-ai/).

## License

MIT, see [LICENSE](LICENSE). Each package keeps its upstream license, which its
recipe lists under `licenses`.
