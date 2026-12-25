<!--
title: feat(explain): add renforge_explain, read from the loaded syntax trees
head: Aaron-Fine:upstream-pr/explain
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#42
-->
> PR 9 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: 7 (stacked on it).

## Summary

Adds `renforge_explain`, a read-only tool that says where game content is
defined and what it does: an index of labels and screens, a label's
statements, a screen's displayable tree, the screen-language statement behind
an observed control with the `if`/`for`/`use` conditions around it, a text
search over every loaded statement, and bounded reads of named store
variables. It reads the running game's loaded syntax trees, so it also works
for games that ship only `.rpa`/`.rpyc` files.

This PR is stacked on PR 7 (observe), which is stacked on PR 6, and does not
depend on PR 8 (act). A cross-fork PR can only target `main`, so it also
shows PRs 6 and 7's 130 commits. This PR's own commits are the 31 from
baf2e2d (feat(explain): add renforge_explain, read from the loaded syntax
trees) to dd12e08 (fix(bridge): explain leaves a screen's locals out of only
that screen's conditions), and eleven review commits, e5063e5 to 326ca7c,
09c1239, and 82b64f6 to 0b42360. The 31 were written on an earlier PR 7
commit. Twenty-six merge commits, 50fee50, 48ecc1d, bf3de6e, 61a40c1,
f40d083, 7f748be, c1441ad, 2d278c4, d305d2d, e2871a3, 1f981e3, e8a6121,
f49864f, f4a157f, e1b883c, 71552e4, 2c1e5d0, 037448f, 0047d0d, d6be957,
a204729, ba95800, fba55e1, 7d2be77, 94cec7a and 63f6c50, bring in PR 7's
later commits. They add nothing of their own beyond keeping both sides where
the two PRs add lines to the same place (the tool table in `docs/MCP.md` and
the end of `tests/test_bridge_runtime.py`), and, in d6be957, renaming this
PR's calls of PR 6's helpers to their new names. Commit 2517a2e adds
`renforge_explain` to the covered tools in `docs/POLICY.md`. GitHub lists
commits by date, so PR 7's later commits may appear among this PR's. To see
only this PR's changes, compare `upstream-pr/observe` with
`upstream-pr/explain`.

## Motivation and related issue

`renforge_observe` says what is on screen, not why. When a button is missing,
a choice is disabled, or a line never appears, an agent needs the condition
that decides it and the current value of the variables that condition reads.
For a game that ships only compiled scripts there is no source to read on
disk. The engine already holds the parsed scripts, with `file:line` on every
statement.

Refs #115 (item 3, the agent play loop).

## Changes

- **`renforge_explain(project_path, label, screen, id, limit, source, query,
  search, variables)`** (policy: `observational`), at most one selector:
  - none: labels and screens with `file:line`, filtered by a
    case-insensitive `query` name substring, with file counts;
  - `label`: the label's statements, flattened depth first; `falls_into`
    names labels a block-less label runs on into;
  - `screen`: the displayable tree with `if`/`showif`/`for`/`use` branches;
  - `id` (a control from `renforge_observe` or `renforge_list_ui_elements`)
    or `source` (a `file:line`): the statement, its keyword arguments, and
    the enclosing conditions. When several `use` paths lead to an `id`
    control, `conditions` keeps only their shared leading conditions and
    `paths` lists each (at most 8; when some were left out,
    `paths_truncated` is true, the paths found are still listed, even one,
    and no condition is claimed). A script statement's text is cut at 4,000
    characters (`text_truncated`), and a menu, `if` or `while` lists what
    each branch does;
  - `search`: text in every loaded statement (dialogue, Python source,
    conditions, menu choices, jump targets), with `file:line` and the
    enclosing label or screen;
  - `variables`: up to 100 store variables or dotted fields (`player.day`),
    read as data. Passed alone; never through a module or a `_`-private
    field. A name may be any Python identifier (NFKC-normalised, as the
    compiler stores it), and a name passed twice is read once.
- **`values`**: results for a label, screen, id or source carry the current
  values of the plain variables their conditions read, when any could be
  read. A dotted operand is read as an attribute, not a dict key; a loop's
  names (any Python identifier) are left out only for the conditions in the
  scope the loop runs in; names past 40 are named in `values_truncated`
  without being read.
- **Bounded, side-effect-free reads**: values are read from instance and
  class namespaces, so no function, method, property or `__getattr__` of the
  game's own classes runs, and lookups compare only exact string keys, so a
  game-defined key object is never compared with a name. Limits: 40 entries
  per container, 3 levels, 200 characters per string, dict key or enum
  member name, 400 values, an int wider than 1024 bits as `<int: N bits>`, 16 MiB of encoded
  values per reply; `truncated` and `cut` say what was left out. Reads are
  cycle-safe, and a name that cannot be read is an error entry of its own.
- `limit` (1-2000, default 200) bounds statements, nodes or index entries;
  `renforge_observe`'s description points at `renforge_explain(id=...)`.
- The explain code is in its own file, `src/renforge/bridge/explain.rpy`, so
  this PR adds 11 lines to `bridge.rpy` rather than about 1,490.
  `bridge_payload()` appends it to `bridge.rpy` as an `init 1 python:` block,
  which Ren'Py runs after the bridge's block; it calls the bridge's helpers
  and registers `explain` in `_RENFORGE_HANDLERS` itself. The game still gets
  one injected bridge file, so the artifact manifest, its digest and cleanup
  are unchanged, as for the editor's split panels.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 2052 passed, 73 skipped (fork CI, Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Manual verification:
  - a new real-engine test in `test_integration_sdk.py` compiles a game,
    removes its `.rpy` files, and checks the label index, a label's menu
    conditions, bounded variable reads, and the conditions traced for a
    control on a used screen and inside a tuple `for` loop.
- CI on the fork at 63f6c50: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed. The engine job runs `explain.rpy` as its
  own `init 1` block in a real game.
- macOS: passed at 63f6c50.

## User-facing changes

- New tool `renforge_explain`; `renforge_observe`'s description mentions it
  (contract snapshot regenerated).

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None

## Documentation

`docs/MCP.md` (new Explain section and the tool rows), `docs/ARCHITECTURE.md`
(tool count, and how `explain.rpy` joins the injected bridge), `docs/POLICY.md` (covered tools), `CHANGELOG.md`, and the tool descriptions.

## Reviewer notes

- The one place game code runs is `id`: it finds the control as
  `renforge_observe` does, which calls each button action's `get_selected()`
  and `get_sensitive()`, as Ren'Py itself does on every interaction. The
  tool description and `docs/MCP.md` say so. Every other selector only reads
  syntax trees and namespaces.
- It is classified `observational`, like `renforge_observe`, and annotated
  read-only and idempotent.
- To review the move, run `git show --color-moved 9ecec0b`: apart from the
  handler registration, every line is shown as moved. The next two commits
  only rename explain's generic store names (`_RENFORGE_VALUE_*` →
  `_RENFORGE_EXPLAIN_VALUE_*` and so on) and split the value reader into
  enum, scalar, container and object helpers (and share the menu-choice
  text that a label's walk and the search each built), with no change in
  behaviour.

## Known limits

- `source` has no host screen, so its conditions do not include a host's
  conditions or the `use` that leads to it; `id` traces from the screen the
  control is shown in. A fix would take a host screen as a second argument
  to `source`.
- The `use`-path search does not follow a `use` back into a screen it is
  already searching, and stops after 256 screen searches. Past that bound
  `paths_truncated` is set and no condition is claimed, so a control reached
  through many shared screens can come back with no conditions. Raising the
  bound trades reply time for completeness.

## Series

#115 first proposed this work as two large PRs (about 20,000 lines, nearly
half tests) and asked whether smaller pieces would be preferred, and the
maintainer asked to settle shape and split first. Launch isolation (#125) and
a first round of fixes (#131 to #137) have since merged. The rest comes here
as twelve PRs, one change each, so that each can be reviewed, merged, or
declined on its own, and a question about one does not hold up the others.
PRs 1a-1d and 2-5 are launch, engine and contract fixes; 1a-1d began as one
contract-fixes PR that held four independent changes. PRs 6-9 are the agent
play loop (item 3 of #115).

| # | PR | Depends on |
|---|----|------------|
| 1a | fix(policy): staged validate and wait_until expr need authorize under enforce | none |
| 1b | fix(receipts): one receipt rule for savedir and imported-save receipts | none |
| 1c | fix(scenario): keep a save step's receipt in the scenario report | none |
| 1d | fix(validate): the schema refuses an empty checks list and states the timeout range | none |
| 2 | feat(sdk): run each game on the Ren'Py minor it was made for | none |
| 3 | feat(launch): report a game's startup error at once | none |
| 4 | feat(launch): a configurable 180 s startup deadline, and no editor window on a crash | none |
| 5 | fix(launch): finish cleanup after failed launches and stops | none |
| 6 | feat(bridge): discover controls from Ren'Py's own render and focus data | none |
| 7 | feat(observe): add renforge_observe; choose and click from an observation | 6 (stacked on it) |
| 8 | feat(act): add renforge_act with bounded native-skip progression | 7 (stacked on it) |
| 9 | feat(explain): add renforge_explain, read from the loaded syntax trees | 7 (stacked on it) |

Apart from the stacked play-loop PRs, any order works. Each adds to the
Unreleased section of CHANGELOG.md. Beyond that, PRs 2 to 5 overlap in
`docs/MCP.md`, `src/renforge/bridge/launcher.py`, the `renforge_launch`
description and its contract snapshot, and the launcher tests; 1b and 1c
both change `run_scenario` in `src/renforge/tools/live.py`; 1a overlaps PR 2
in the contract snapshot, and 1d overlaps it in `docs/MCP.md`; and several
PRs add tests at the end of the same test files. 1a and 1d both change the
`renforge_validate` definition and its snapshot entry, but on separate lines,
so they merge cleanly. PRs 8 and 9 each add a tool on top of 7, so they
overlap in most files they touch, including the tool count in
`docs/ARCHITECTURE.md`. After each merge the remaining branches will be
rebased on `main`, so none of these conflicts is left to the maintainer.
Several also touch files that #130 changes; whichever lands second will be
rebased.

**macOS CI.** GitHub sometimes does not assign a macOS runner to this
repository's jobs: the job waits, then is cancelled without running a single
step. If the macOS job here is cancelled or fails without test output, that
is most likely the cause, not the change; the Linux and Windows jobs are the
ones to read. Validation says which commits passed on macOS on the fork.

## Final checklist

- [x] The PR is focused on one coherent change.
- [x] Tests were added or updated for behavior changes.
- [x] Generated `src/renforge/ui/static/` assets remain untracked; CI and release builds produce them.
- [x] No credentials, tokens, personal paths, or other secrets are included.
- [ ] I understand the submitted code and can explain how it works. (for the submitter)

🤖 Generated with [Claude Code](https://claude.com/claude-code)
