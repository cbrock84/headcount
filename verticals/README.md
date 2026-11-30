# Verticals

A vertical is the core made specific to one industry. `scripts/build-vertical.py` reads a vertical's
config and emits a standalone repository from it — the whole core, plus what that industry adds.

```
python3 scripts/build-vertical.py industrial            → dist/headcount-industrial/
python3 scripts/build-vertical.py industrial --verify    emit to a temp dir, run its checks, keep nothing
python3 scripts/build-vertical.py --all --verify         the same for every vertical; this is what CI runs
```

## The rule

**Generation is one-way. Generated output is never hand-edited.** D8 chose a generator over overlays
because productization is planned, and this rule is the entire cost of that choice. An edit made
downstream is lost on the next emit, silently — which is worse than a fork, because the divergence
is invisible.

`dist/` is gitignored for the same reason. A committed copy of the output is a hand-editable copy in
front of every contributor. What replaces it is `--verify`, which emits into a temporary directory,
initializes it the way a consumer's clone would be, and runs the emitted repository's own checks
against it. CI runs that on every push, so the emit cannot rot unnoticed without anything being
stored (D36).

## Layout

```
verticals/<slug>/
  vertical.toml                              what the vertical is
  skills/<department>/<skill>/SKILL.md       industry-only skills, added to that department
  context/<department>/<skill>.md            extends a core skill of that name
  overlay/**                                 copied verbatim over the emitted tree, last
```

Skills and fragments are **discovered on disk, never listed** in the config. A list is a second place
to forget, and a skill added to the directory but not the list would be silently dropped from every
emit — the failure `build-readme.py` already guards against for departments.

## What a vertical may do

| | |
|---|---|
| Add a skill | `skills/<department>/<skill>/SKILL.md`. Colliding with a core skill's name fails the emit. |
| Extend a core skill | `context/<department>/<skill>.md`, spliced in ahead of the skill's `## Never` block. |
| Add a department | A `[[department]]` entry in the config. |
| Drop a department | `[emit] exclude_departments` in the config. |
| Carry its own license | A `[license]` table, and the license text itself at `overlay/LICENSE`. |
| Replace an emitted file | `overlay/<path>`. Anything under `overlay/plugins/` fails the emit. |
| Drop the Sponsor button | `[emit] sponsor = false`. |

**A vertical may bring a department the core has no reason to carry.** Industrial does not: its
skills belong to `operations` and `people`, which already exist. Education does — a curriculum
function is not a thinner version of anything in a cross-industry core, and filing it under an
existing department to avoid the feature would misroute every request that reached it.

```toml
[[department]]
name = "education"
title = "Education"
description = "Standards alignment, learning-materials design, assessment construction."
keywords = ["curriculum", "standards"]
```

The generator does what the surface map requires of a new department, because nobody is there to do
it by hand: it writes the plugin manifest, adds the marketplace entry, inserts the roster row and
surface block into the emitted map, and generates the charter. It also drops the `verticals` and
`sources` rows from the emitted map — their inputs stay upstream, so downstream those rows would
claim paths that are not there.

**Every emitted department installs in ChatGPT and Codex as well as Claude Code.** The generator
writes `.codex-plugin/plugin.json` for each department from its emitted Claude manifest, using the
same function `build-port.py` uses for the core, and writes `.agents/plugins/marketplace.json` from
the emitted marketplace. A department a vertical brings gets both, like any other.

**A vertical that is sold says so in its config, not in its output.** The first one was emitted and
then edited by hand — a license file swapped in, a notice added to the README, the Sponsor button
left behind — and the README went on saying "MIT, the same as the core" above a proprietary
`LICENSE`. Everything that was edited by hand now has somewhere upstream to live:

```toml
[vertical]
notice = "> **Private, licensed product.** ..."     # shown under the tagline in the README

[license]
spdx = "SEE LICENSE IN LICENSE"                      # written into the added departments' manifests
summary = "The Compliance department is proprietary; the rest is MIT. See `LICENSE`."

[emit]
sponsor = false                                      # a paid repository does not ask twice
banner = false                                       # its source is not in the public upstream
```

The license text itself is `overlay/LICENSE`. Core departments keep the core's MIT license in their
manifests whatever the vertical declares, because they are the core's to license.

It may **not** edit a core skill in place. A core skill that is wrong for every industry is wrong in
the core; fixing it there means every vertical gets the fix on its next emit, which is the whole
reason for generating rather than forking.

Fragments carry their own `##` heading and are spliced ahead of `## Never` rather than appended,
because every skill closes with its rules and material after them reads as an afterthought.

## Adding a vertical

1. `verticals/<slug>/vertical.toml` — `[vertical]` slug, title, tagline, description, rationale;
   `[repo]` url and upstream. The slug must equal the directory name.
2. Write the skills and fragments.
3. `python3 scripts/build-vertical.py <slug> --verify` until it passes.
4. `./scripts/check-all.sh` — the vertical check runs `--all --verify`, so a broken vertical fails
   the build for everything.

**Vertical content is checked through the emit, not directly.** The core checkers glob `plugins/**`,
which this directory is not, so a thin description, a British spelling, a mixed `## Never` block or
a dangling `department:skill` reference in a vertical skill surfaces when the emitted repository
runs those same checks against itself. It is caught before anything ships, and the failure names
the emitted path rather than the source — look for the same file under `verticals/<slug>/`.

Naming follows D22: each vertical is `headcount-<slug>`, which is what the emitted marketplace and
install strings use.

## Publishing

The emitted tree is a complete repository. It carries its own README, its own `CONTRIBUTING.md`
pointing contributions back here, and the checks that still mean something downstream. The three
that verify generated documents stay upstream, where the generators that write them live.

`scripts/publish-vertical.py` pushes it to the repository named by `[repo] url`:

```
python3 scripts/publish-vertical.py --all --dry-run     emit, check, commit locally, push nothing
python3 scripts/publish-vertical.py --all               publish every vertical marked for it
python3 scripts/publish-vertical.py industrial --tag v1.2.0
```

**Publishing is opt-in.** Only a vertical with `publish = true` under `[repo]` is pushed. One
without it is skipped by `--all` and refused by name, so a pack that is sold or unfinished cannot
reach a public repository because its directory exists.

The `publish packs` workflow runs the same script when a release is published in this repository,
and tags each pack with the release's tag. It can also be started by hand from the Actions tab,
with a dry-run option. Each publish replaces the pack repository's tree and adds one commit naming
the core commit it was emitted from. A pack that has not changed gets no commit.

The workflow needs one secret in this repository, `PACKS_PUBLISH_TOKEN`: a fine-grained personal
access token limited to the pack repositories, with **Contents: read and write** and
**Workflows: read and write**. The second is required because the emitted tree includes
`.github/workflows/checks.yml`, and GitHub refuses a push that touches a workflow file without it.
