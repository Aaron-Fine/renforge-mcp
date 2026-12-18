<!--
title: fix(scenario): keep a save step's receipt in the scenario report
head: Aaron-Fine:upstream-pr/contract-scenario
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#51
-->
> PR 1c of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

A scenario report's `files_touched` keeps the receipt of each `save` step,
in step order with the captures and failure screenshots, so a report that
fails after a save still names the write that already happened.

## Motivation and related issue

- `renforge_run_scenario`'s `files_touched` lists captures and failure
  screenshots but never the save folder a `save` step wrote.

Follow-up to #116 (write receipts). Refs #115.

## Changes

- **Scenario report** (`tools/live.py`): a `save` step's receipt (the
  `files_touched` of the `renforge_saves` reply it ran) is added to the
  report's receipts in step order with the captures and screenshots, and a
  repeated path, such as two saves into one savedir, is listed once.
- **Tests** (`test_run_scenario.py`): a scenario that captures, saves twice
  and then fails lists the capture, the savedir once, and the failure
  screenshot, in that order.

## Validation

- `python -m compileall src tests`: passed (local)
- `python -m pytest -q -p no:cacheprovider`: 1558 passed, 125 skipped, 13
  failed (Python 3.13, Linux, local). The 13 failures are environment-only
  and fail the same way on `upstream/main` here: 10 in
  `test_i18n_locale_contract.py` (no UI toolchain),
  `test_server.py::test_register_tools_forwards_metadata_to_compatible_backends`,
  `test_tool_registration.py::test_public_tool_contract_matches_agent_safe_baseline`
  (no `fastmcp` installed), and
  `test_session_registry.py::test_windows_temp_registry_digest_is_process_stable`.
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - `tests/test_run_scenario.py`: 11 passed, including the existing
    failure-diagnostics test, whose report still lists only its screenshot.
- `python -m pytest -q` in fork CI: 1630 passed, 66 skipped (Python 3.12, ubuntu)
- CI on the fork at 3345160: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs, the package contract checks and the engine integration job
  (Ren'Py 8.5.3) passed.

## User-facing changes

- `renforge_run_scenario`'s `files_touched` includes the save folder of each
  `save` step.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None.

## Documentation

`CHANGELOG.md`. No tool contract change.

## Reviewer notes

- The save step's receipt is taken as the save reply formats it. On `main`
  that is the savedir as the bridge reported it (native separators), while
  captures are project-relative POSIX; 1b makes the save receipt follow the
  same rule as the captures. This PR does not depend on 1b.
- 1b also edits `run_scenario` (it renames the receipt helper). Whichever of
  1b and 1c lands second is rebased; the combined result calls
  `receipt_path` for captures and screenshots.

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
