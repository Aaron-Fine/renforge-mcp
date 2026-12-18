<!--
title: feat(launch): a configurable 180 s startup deadline, and no editor window on a crash
head: Aaron-Fine:upstream-pr/launch-defaults
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#38
-->
> PR 4 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

`RENFORGE_STARTUP_TIMEOUT` sets the server-wide startup deadline, which now
defaults to 180 seconds instead of 90, for every launch path. Launched games
get a Ren'Py editor that opens nothing, so a crash no longer opens a window on
the user's desktop.

## Motivation and related issue

The first run of a large game can spend well over a minute building caches,
so 90 seconds cuts some first launches short. Only the MCP `timeout`
argument, or a Python caller's `startup_timeout`, could change it; there was
no server-wide setting, and `renforge_autopilot` always used 90 seconds.

When a launched game crashes, Ren'Py opens `traceback.txt` in the system
editor. During an agent's session that is a stray window on the user's
desktop, and the error is already available in the project folder.

Refs #115 (launch reliability).

## Changes

- **Deadline** (`bridge/launcher.py`): `configured_startup_timeout()` reads
  `RENFORGE_STARTUP_TIMEOUT`; only a finite positive number written in ASCII
  digits counts (`180`, `1.5e2`), and any other value is ignored without an
  error. `default_startup_timeout()` returns it, else 180.
  `launch_with_bridge` and `autopilot` take `startup_timeout=None` and use
  it, so every launch path shares one deadline; an explicit `timeout` still
  wins, and `renforge_launch(timeout=0)` uses the default.
- **Delegated launches** (`tool_registration/lifecycle.py`): a launch handed
  to the dashboard carries this server's deadline only when it has one (the
  call's `timeout`, or a valid `RENFORGE_STARTUP_TIMEOUT` here); otherwise
  the dashboard uses its own default.
- **No-op editor** (`bridge/no_editor.py`): an `Editor` with no-op `begin`,
  `open` and `end`, set as `RENPY_EDIT_PY` for launched games. A
  `RENPY_EDIT_PY` already set in the server environment is kept.
- `scripts/smoke_renpy_launch.py` and `scripts/smoke_renpy_env.sh` use the
  configured deadline unless one is passed.
- The `renforge_launch` `timeout` description names the new default
  (contract snapshot regenerated).

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1647 passed, 66 skipped (Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - unit tests cover the default, a valid and an invalid
    `RENFORGE_STARTUP_TIMEOUT`, the no-op editor and a kept
    `RENPY_EDIT_PY`, and the deadline a delegated launch sends.
- CI on the fork at c9a7556: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.

## User-facing changes

- New configuration: `RENFORGE_STARTUP_TIMEOUT`.
- The default startup deadline is 180 seconds (was 90).
- In a launched game, the error screen's Open, Shift+E, the developer file
  list and the `EditFile` action do nothing, unless `RENPY_EDIT_PY` is set in
  the server environment.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- A game that hangs at startup now fails after 180 seconds instead of 90.
  On its own, this PR also makes a game that crashes during startup, and so
  stays on Ren'Py's error screen, wait 180 seconds before
  `BRIDGE_CONNECTION_TIMEOUT`.

## Documentation

`docs/MCP.md` (a new "Startup deadline and editor" section and the
`renforge_launch` row), `docs/CLOUD_ENVIRONMENT.md`
(`RENFORGE_STARTUP_TIMEOUT`), `CHANGELOG.md`, and the `renforge_launch`
`timeout` description.

## Reviewer notes

- A launch runs in the background and a game that exits fails at once, so
  the longer deadline only delays the failure of a game that hangs.
- PR 3 (startup errors) makes a game that crashes during startup fail within
  seconds, so with both merged the startup-crash paragraph of "Startup
  deadline and editor" needs updating; whichever lands second will do it.
- The no-op editor applies to every launch, including the user's own
  sessions. A launched game is driven through a tool,
  and setting `RENPY_EDIT_PY` restores an editor.
- A small `RENFORGE_STARTUP_TIMEOUT` is used as given; there is no lower
  bound.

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
