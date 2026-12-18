<!--
title: fix(receipts): one receipt rule for savedir and imported-save receipts
head: Aaron-Fine:upstream-pr/contract-receipts
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#50
-->
> PR 1b of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Write receipts for a save's savedir and for imported save files go through
the same rule as every other receipt: project-relative POSIX inside the
project, absolute POSIX outside it. A save's `savedir` label and its receipt
now name the same, resolved directory.

## Motivation and related issue

- The savedir receipt of `renforge_saves save` and the receipts of the files
  `renforge_saves import` copied are `str(path)`. On Windows they use
  backslashes, while every other receipt uses `/`, and a savedir inside the
  project is not project-relative.
- The rule other receipts use lives in a private helper of `tools/live.py`,
  so `save_isolation.py` could not share it.

Follow-up to #116 (write receipts) and #125. Refs #115.

## Changes

- **Receipts** (`util/files.py`, `save_isolation.py`, `tools/live.py`):
  - The project-relative-else-absolute-POSIX rule moves from
    `tools.live._project_relative_path` into `util.files.receipt_path`, with
    `receipt_root`, `receipt_target` and `receipt_names` so a caller resolves
    the project root once. Scene snapshots, scenario captures, the savedir
    and imported save files all use it.
  - A path that cannot be resolved (`OSError`, or `RuntimeError` on a link
    loop on Python 3.11 and 3.12) is named as given, made absolute, so a
    receipt never fails the write it reports. The same holds for the project
    root.
  - A save's `savedir` label and its receipt come from one resolution, so
    both name where links lead. Imported files are named inside the resolved
    savedir without resolving each file again, so a published file that was
    replaced by a link is still named as published.
- **Tests**: the `_project_relative_path` test in
  `test_editor_coordinator.py` moves to `test_save_isolation.py` as tests of
  `receipt_path`; `test_live_screen.py` covers the savedir label and
  receipt.

## Validation

- `python -m compileall src tests`: passed (local)
- `python -m pytest -q -p no:cacheprovider`: 1571 passed, 125 skipped, 13
  failed (Python 3.13, Linux, local). The 13 failures are environment-only
  and fail the same way on `upstream/main` here: 10 in
  `test_i18n_locale_contract.py` (no UI toolchain),
  `test_server.py::test_register_tools_forwards_metadata_to_compatible_backends`,
  `test_tool_registration.py::test_public_tool_contract_matches_agent_safe_baseline`
  (no `fastmcp` installed), and
  `test_session_registry.py::test_windows_temp_registry_digest_is_process_stable`.
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - receipt tests compare against literal paths, Windows path shapes, a
    savedir inside the project, a savedir reached through a link, and a link
    loop.
- `python -m pytest -q` in fork CI: 1643 passed, 66 skipped (Python 3.12, ubuntu)
- CI on the fork at 0cc355a: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs, the package contract checks and the engine integration job
  (Ren'Py 8.5.3) passed.

## User-facing changes

- Savedir and import receipts use `/` on every OS. A savedir inside the
  project is project-relative in `files_touched`.
- A save's `savedir` field names the resolved directory, in the OS's native
  form. Launch and status replies still report the savedir as given, so on
  macOS they can say `/var/...` where a save reply says `/private/var/...`.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Windows callers that compared receipts as native strings get
  `/`-separated paths.
- A save's `savedir` field is the resolved path where it was the path as
  given.

## Documentation

`CHANGELOG.md` and `docs/MCP.md` (write receipts). No tool contract change.

## Reviewer notes

- One commit: the rule, its unresolvable-path fallback, and the
  one-resolution savedir label were separate fix-ups on the earlier combined
  branch.
- The link-loop test swaps `util.files`' own `Path`, not `pathlib.Path`.
- 1c (scenario report) also edits `run_scenario`. Here only the existing
  capture receipts switch to `receipt_path`; whichever of 1b and 1c lands
  second is rebased so that 1c's receipts use `receipt_path` too.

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
