# Mere contract checks

Tooling in this repository and in the Swamp extensions depends on specific Mere
behavior: which commands and flags exist, what `mere dev import` stores, how
package identity is named, and what a few commands print. `mere-contract`
states each of those assumptions as a check, with the specification section
that backs it where there is one.

```sh
python3 test/mere-contract/mere-contract /absolute/path/to/mere surface
python3 test/mere-contract/mere-contract /absolute/path/to/mere surface build
```

- `surface` needs only the binary. It compares `mere describe` with the
  commands and flags the tooling uses.
- `build` builds the two-package fixture under `fixtures/pair` in a throwaway
  root and imports it. It needs network access to the public repository and
  runs a build, so run it where builds are allowed, not in hosted CI.

Run both tiers against each new Mere release before moving tooling to it. A
failure means Mere or its specification changed. Update the consumer or file
an issue; do not change a check to match without reading the specification.
Add a check when tooling starts to rely on a new behavior.
