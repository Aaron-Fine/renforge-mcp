<!--
title: fix(launch): finish cleanup after failed launches and stops
head: Aaron-Fine:upstream-pr/fixes2-launch-cleanup
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#46
-->
> PR 5 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

A failed launch no longer keeps the project lock until RenForge exits, and
`renforge_stop` no longer reports a stop that did not finish as a success.
The cleanup after a failed launch retries for at most 60 seconds once the game
has exited, then logs what it left behind. An incomplete stop returns
`ok: false` with `BRIDGE_TEARDOWN_INCOMPLETE` and can be retried. Three
smaller fixes keep a failed step from leaving files or sockets behind, and
one lets read-only paths work under a Windows drive or share root that denies
listing.

## Motivation and related issue

- The reaper that finishes a failed launch retried every 0.1 s forever, and
  removed the session folder only after the bridge files. A bridge file it
  can never remove (an ownership conflict) kept the temporary session folder
  and the project lock until RenForge exited, so every later launch of the
  project was refused as locked with no reason given.
- `renforge_stop` returned `ok: true` whatever the session's teardown
  reported, so a game still running, or bridge files still in `game/`, showed
  as stopped, on the dashboard too. When `close()` raised, the reply was an
  `UnboundLocalError` from the cleanup code instead of the error itself.
- An interrupted bridge file write (Ctrl+C during a launch) left a partial
  file that failed its digest check and blocked later launches.
- The Live Editor left its listening socket open when binding it or
  starting its accept thread failed.
- On Windows, a read-only path chain opened a drive or share root with list
  access, so a root that allows traversal but denies listing failed save
  listing and source reads.

Refs #115 (launch reliability).

## Changes

- **Failed-launch cleanup** (`bridge/launcher.py`): the session folder is
  removed first, on its own, since it does not depend on the bridge files.
  Whatever is left is retried with backoff (0.1 s up to 1 s) for
  `_REAP_ARTIFACT_SECONDS` (60 s) after the game has exited. The project lock
  is held only while bridge files are left, so a session folder alone is
  retried without the lock and does not make the automatic relaunch fail
  with `BRIDGE_PROJECT_LOCKED`. What is still left, with the last error for
  bridge files, is logged as a warning on the `renforge.bridge.launcher`
  logger. A cleanup thread that cannot start is logged instead of replacing
  the launch's own error.
- **Stop** (`tools/live.py`): when the session is not closed after `close()`,
  `renforge_stop` returns `ok: false`, `code: "BRIDGE_TEARDOWN_INCOMPLETE"`,
  an `error` naming the `failed` items, and the cleanup payload. The session
  stays registered. The dashboard maps that code to the new error code
  `live_stop_incomplete` ("Game did not stop completely; press Stop again").
- **Partial files** (`util/files.py`): `write_exclusive_bytes` removes the
  partial file on any exception, `KeyboardInterrupt` included, and a removal
  that fails (on Windows, while another process holds the file open) no
  longer replaces the write's own error.
- **Live Editor** (`editor/coordinator.py`): `EditorCoordinator.start()`
  closes and forgets the listener when bind, address lookup or the accept
  thread fails, so a later `start()` makes a new one.
- **Windows roots** (`util/files.py`): the read-only chain asks the anchor
  for list access only when the anchor is the folder being listed.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1661 passed, 66 skipped (Python 3.12, ubuntu; 18 new tests)
- `npm --prefix ui run build`: passed in the fork CI UI build job (it runs `i18n:check` first)
- Manual verification:
  - the reaper tests run on a fake clock: a bridge file that never goes away
    releases the lock after the bound, and a session folder left alone is
    retried without the lock;
  - a simulated interrupt during a bridge file write leaves no partial file.
- CI on the fork at c3088c9: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.
- macOS: passed on the final commit.

## User-facing changes

- `renforge_stop` can return `ok: false` with `BRIDGE_TEARDOWN_INCOMPLETE`
  and `failed`; calling it again retries the stop.
- The dashboard shows "Game did not stop completely; press Stop again"
  instead of showing the game as stopped.
- After a failed launch, a relaunch of the same project is refused as locked
  for at most 60 seconds after the game exited, instead of until RenForge
  exits. What could not be removed is logged on the MCP server's stderr.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

One new key, `errors.live_stop_incomplete`, in `en.json` and `zh-CN.json`.

## Breaking changes

- A stop that did not finish now returns `ok: false` (it was `ok: true`).
  Callers that treated any `renforge_stop` reply as success should check `ok`.

## Documentation

`docs/MCP.md` (the `renforge_stop` row) and `CHANGELOG.md`.

## Reviewer notes

- After the 60-second bound, bridge files can stay in `game/`. The next
  launch's own artifact checks report them, as before; only the lock is
  released earlier.
- Each fix has its own commits, so any of them can be dropped on its own.
- The `zh-CN` string was written for this PR; a native speaker may want to
  check its wording.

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
