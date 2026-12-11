# Contributing Recipes

Thanks for your interest in contributing to Mere Linux!

## What you'll need

- The `mere` binary ([download](https://github.com/jhuntwork/mere/releases/latest))
- An initialized store (`sudo mere store init`)
- The official repo config and key:
  ```sh
  sudo curl -so /mere/config.kdl https://pkgs.merelinux.org/config.kdl
  sudo curl -so /mere/keys/mere.pub https://pkgs.merelinux.org/mere.pub
  ```

## Writing a recipe

Recipes live at `recipes/<category>/<package-name>/recipe.kdl`.

For the full format reference, see the
[Recipe Specification](https://github.com/jhuntwork/mere/blob/main/docs/design/recipe_spec.md).

A minimal recipe looks like:

```kdl
recipe {
    name "mypackage"
    version "1.0.0"
    release 1
    description "Short description"
    url "https://upstream.example.com"
    licenses "MIT"
    archs "aarch64" "x86_64"
    depends "busybox" "llvm" "musl-dev"
}

source "https://example.com/mypackage-${recipe.version}.tar.gz" {
    blake3 "<hash>"
}

build {
    script r#"
        make
    "#
}

install {
    script r#"
        make DESTDIR="$DESTDIR" install
    "#
}

package "mypackage" {
    files "usr/bin/" \
          "usr/lib/"
}
```

## Computing the source hash

```sh
mere dev hash /path/to/downloaded-source.tar.gz
```

This prints the BLAKE3 hash to use in your recipe's `source` block.

## Validating without building

```sh
mere dev validate recipes/<category>/<package-name>/recipe.kdl
```

Checks the recipe syntax and structure without running a build.

## Building locally

```sh
mere dev build recipes/<category>/<package-name>/recipe.kdl
```

This downloads sources, verifies hashes, builds in an isolated namespace,
and produces `.pkg.tar.zst` archives in `/mere/dev/outputs/`.

Use `-v` for verbose output if something fails.

## Testing your built packages

### Set up a signing key (first time only)

```sh
mere dev key generate
```

This generates a local Ed25519 key pair for signing dev packages.
The key is stored at `~/.mere/keys/mere.key` by default.

### Import to a local repo

```sh
mere dev import local
```

This signs and imports all built packages from `/mere/dev/outputs/` into a
local development repository at `/mere/dev/repo/local/`. You can use any
name in place of `local`.

### Install and test

Create a profile and install your package into it:

```sh
mere profile create test
mere install -p test mypackage
```

Then try it out in an isolated shell:

```sh
mere shell -p test
mypackage --version
```

This drops you into a shell with only your profile's packages available.
Type `exit` to return to your host environment.

## Submitting

1. Fork this repository
2. Create a branch for your recipe
3. Ensure `mere dev build` succeeds for your recipe
4. Open a pull request. Use your commit message as its description (see
   [Commit messages and pull requests](#commit-messages-and-pull-requests))

## Commit messages and pull requests

The commit message is the permanent public record of a change, and the
pull request description is the same text. Write it for a maintainer
reading the history years from now, who has the diff but was not part of
your session. The diff shows what changed, so the message says why.

### Subject

For a change that only touches recipes, name the recipe and say what
changes, in at most 69 characters:

- `libfoo: upgrade to 2.4.1`
- `libfoo: add version 1.0.0`
- `libfoo: carry upstream fixes for three parser issues`

For any other change, such as CI, tests or documentation:

Write the subject as a command: start with a capital letter, do not end
with a period, and use at most 50 characters. Lead with a verb such as
Add, Cut, Fix, Bump, Make, Start, Stop, Refactor, Reformat, Optimize or
Document, so `Fix the store lock held during admission`, not `Fixed` or
`Fixes`. Do not use a conventional-commit prefix such as `fix:`.

### Body

- Explain why the change is needed and which choices were made.
- For an upgrade, say what the new version fixes or changes for people who
  run the distribution, and why this version and not another.
- Say what else must change as a result, such as the packages that embed
  a static library and need a rebuild.
- Link the upstream release notes, advisories or issues behind the change
  so a reader can check them.
- Wrap lines at 72 characters, leaving URLs and code as they are.
  Markdown (lists, links, inline code) is welcome and should still read
  well as plain text.
- Keep each commit to one idea.

Leave out how the change was tested or built, results, digests, key
fingerprints, and what you tried. CI and the recorded build evidence
cover those for every change, and in a commit message they only age.
Also leave out claims such as "tests pass", trailers such as
`Co-authored-by`, and notes about who or what wrote the change. First
person is fine for a decision ("we kept the old default because..."),
and not for narrating your testing.

### Example

```text
libfoo: upgrade to 2.4.1

Pick up the fix for CVE-2026-0001, a heap overflow when parsing crafted
headers, which the 2.3 series does not receive. 2.4 also changes the
default timeout from 30s to 10s; nothing in this tree overrides it.

libfoo is built as a static library, so installed packages only change
when their dependents are rebuilt: bar and baz embed it.

The release notes are at:
https://example.org/libfoo/releases/2.4.1
```

## Tips

- Look at existing recipes in `recipes/` for patterns
- Build dependencies go in the `depends` field and are installed into the
  build profile automatically
- Use `${recipe.version}` and `${recipe.name}` in source URLs for consistency
- Split packages (e.g. `-dev`) use multiple `package` blocks with different
  `files` patterns
- If your build needs `cmake`, `meson`, `ninja`, etc., add them to `depends`
