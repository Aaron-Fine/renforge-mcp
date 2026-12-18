<!--
title: fix: contract fixes (policy for staged validate and wait_until expr, one receipt rule)
head: Aaron-Fine:upstream-pr/contract-fixes
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#31
-->
> PR 1 of 9 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Small changes to the public contract, kept apart so each can be judged on
its own. Under `RENFORGE_POLICY=enforce`, `renforge_validate` with `staged`
text and `renforge_wait_until` with an `expr` now need `authorize=true`, like
`renforge_eval`. Write receipts for a save's savedir and for imported save
files go through the same rule as every other receipt, and a scenario report
keeps the receipt of a `save` step. `renforge_validate`'s schema now matches
what the runtime accepts for `checks` and `timeout`.

## Motivation and related issue

- The policy does not classify `renforge_validate`, so a call is always
  allowed. Lint runs the shadow's `init python` blocks with the server's
  privileges, and `staged` lets the caller supply those bytes. That is the
  capability `renforge_eval` gates as `open_world`.
- `renforge_wait_until` with an `expr` runs Python in the game on every poll,
  as a scenario `wait` step with an `expr` does, but the scenario step is
  `open_world` while the tool is unmanaged.
- The savedir receipt of `renforge_saves save` and the receipts of the files
  `renforge_saves import` copied are `str(path)`. On Windows they use
  backslashes, while every other receipt uses `/`, and a savedir inside the
  project is not project-relative.
- `renforge_run_scenario`'s `files_touched` lists captures and failure
  screenshots but never the save folder a `save` step wrote.
- `renforge_validate`'s schema accepts `checks: []`, which the runtime
  refuses, and the `timeout` text promises to clamp values the schema already
  refuses.

Follow-up to #116 (write receipts) and #125. Refs #115.

## Changes

- **Policy** (`policy.py`):
  - `renforge_validate` with non-empty `staged` is `renforge_validate.staged`
    (`open_world`); without `staged` it is `observational`.
  - `renforge_wait_until` with an `expr` is `renforge_wait_until.expr`
    (`open_world`); an `expr` that is not a non-empty string is `malformed`;
    a `label` or `screen` wait is `observational`.
  - Both tools gain an `authorize` parameter, used only by the policy. Either
    operation can also be allowed by an allowlist entry. `renforge_eval` and
    `renforge_wait_until` share one malformed-expression check.
  - The server instructions, `docs/POLICY.md` and `docs/MCP.md` list both
    gates.
- **Receipts** (`util/files.py`, `save_isolation.py`, `tools/live.py`):
  - The project-relative-else-absolute-POSIX rule moves from
    `tools.live._project_relative_path` into `util.files.receipt_path`, with
    `receipt_root`, `receipt_target` and `receipt_names` so a caller resolves
    the project root once. Scene snapshots, captures, the savedir and
    imported save files all use it.
  - A path that cannot be resolved (`OSError`, or `RuntimeError` on a link
    loop on Python 3.11 and 3.12) is named as given, made absolute, so a
    receipt never fails the write it reports. The same holds for the project
    root.
  - A save's `savedir` label and its receipt come from one resolution, so
    both name where links lead. Imported files are named inside the resolved
    savedir without resolving each file again, so a published file that was
    replaced by a link is still named as published.
- **Scenario report** (`tools/live.py`): a `save` step's receipt is added to
  `files_touched` in step order with the captures and screenshots, and a
  repeated path is listed once.
- **Validate schema** (`tool_definitions.py`): `checks` gets `minItems: 1`
  (omitted and `null` stay valid; a repeated `"lint"` is accepted and lints
  once), and the `timeout` text states the 0-600 range and that a value below
  1 second is raised to 1. The contract snapshot is regenerated.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1648 passed, 66 skipped (Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - a denied staged validate never reaches `validate_project`, and a denied
    `expr` wait never reaches `live.wait_until`;
  - receipt tests compare against literal paths, Windows path shapes, a
    savedir inside the project, a savedir reached through a link, and a link
    loop.
- CI on the fork at 278b9b1: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.

## User-facing changes

- `renforge_validate` and `renforge_wait_until` gain `authorize`.
- Activity log entries for a `renforge_wait_until` with an `expr` record the
  expression as `<redacted>`, as for other open-world calls.
- Savedir and import receipts use `/` on every OS. A savedir inside the
  project is project-relative in `files_touched`.
- A save's `savedir` field names the resolved directory, in the OS's native
  form. Launch and status replies still report the savedir as given, so on
  macOS they can say `/var/...` where a save reply says `/private/var/...`.
- `renforge_run_scenario`'s `files_touched` includes the save folder of each
  `save` step.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Under `RENFORGE_POLICY=enforce`, `renforge_validate` with `staged` and
  `renforge_wait_until` with an `expr` need `authorize=true` or an allowlist
  entry (`renforge_validate.staged`, `renforge_wait_until.expr`). Nothing
  changes with the default `off`.
- Windows callers that compared receipts as native strings get
  `/`-separated paths.
- A save's `savedir` field is the resolved path where it was the path as
  given.
- `checks: []` is refused by the schema instead of by the runtime.

## Documentation

`CHANGELOG.md`, `docs/POLICY.md` (covered tools and risk classes),
`docs/MCP.md` (the policy intro, the `staged` and `expr` notes, the
`renforge_validate` `checks` and `timeout` text, write receipts), the server
instructions, and the `renforge_validate` and `renforge_wait_until`
descriptions and parameters (contract snapshot regenerated).

## Reviewer notes

- `renforge_set_var` stays unmanaged, like the other live tools the policy
  does not cover; classifying it would be a separate change.
- The policy, receipt, scenario and schema changes have their own commits;
  a few later docs and CHANGELOG commits span more than one of them.
- The link-loop test swaps `util.files`' own `Path`, not `pathlib.Path`.

## Series

#115 first proposed this work as two large PRs (about 20,000 lines, nearly
half tests) and asked whether smaller pieces would be preferred, and the
maintainer asked to settle shape and split first. Launch isolation (#125) and
a first round of fixes (#131 to #137) have since merged. The rest comes here
as nine PRs, one change each, so that each can be reviewed, merged, or
declined on its own, and a question about one does not hold up the others.
PRs 1-5 are launch, engine and contract fixes. PRs 6-9 are the agent play
loop (item 3 of #115).

| # | PR | Depends on |
|---|----|------------|
| 1 | fix: contract fixes (policy for staged validate and wait_until expr, one receipt rule) | none |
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
description and its contract snapshot, and the launcher tests; PR 1 overlaps
PR 2 in `docs/MCP.md` and the snapshot; and several PRs add tests at the end
of the same test files. PRs 8 and 9 each add a tool on top of 7, so they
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
