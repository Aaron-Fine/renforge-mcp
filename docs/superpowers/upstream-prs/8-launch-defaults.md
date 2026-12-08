<!--
title: feat(launch): a configurable 180 s startup deadline, and no editor window on a crash
head: Aaron-Fine:upstream-pr/launch-defaults
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#38
-->
> PR 8 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

`RENFORGE_STARTUP_TIMEOUT` sets the server-wide startup deadline, which now defaults to 180 s instead of 90. Launched games get a Ren'Py editor that opens nothing, so a crash no longer opens a window on the user's desktop.

## Motivation and related issue

The first run of a large game can spend well over a minute building caches, so 90 s cuts some first launches short, and only the MCP `timeout` argument could change it. Autopilot and the Python launcher had no way to change it at all.

When a launched game crashes, Ren'Py opens `traceback.txt` in the system editor. During an agent's session that is a stray window on the user's desktop, and the error is already available through RenForge's tools.

Refs #115 (launch reliability).

## Changes

- `default_startup_timeout()`: `RENFORGE_STARTUP_TIMEOUT` seconds, else 180. A value that is not a finite positive number is ignored. `launch_with_bridge` and `autopilot` take `startup_timeout=None` and use it, so every launch path shares one deadline; an explicit `timeout` still wins.
- `bridge/no_editor.py`: an `Editor` with no-op `begin`, `open` and `end`, set as `RENPY_EDIT_PY` for launched games. One already set in the server environment is kept.

## Validation

- `python -m compileall -q src tests`: passed
- `python -m pytest -q`: 1370 passed, 61 skipped (3 new tests)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Real engine (Xvfb, `RENFORGE_SDK_TESTS=1`): the full `test_integration_sdk.py` on 8.5.3: 20 passed, 1 failed (the 1 px imagebutton hover offset that also fails on `main` locally). On 8.0.3, the same tests fail as on `main` (its bridge does not start on 8.0 until PR 5 (bridge fixes)).
- macOS: this code passed as part of the earlier combined draft; one later commit (`befdf4e`, a delegated launch uses the server's deadline) has not run on macOS.

## User-facing changes

- New configuration: `RENFORGE_STARTUP_TIMEOUT`.
- The default startup deadline is 180 s (was 90).
- A crashed game's error screen "Open" action does nothing, unless `RENPY_EDIT_PY` is set in the server environment.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- A game that hangs at startup now fails after 180 s instead of 90.

## Documentation

- `docs/MCP.md`: "Startup deadline and editor", and the `renforge_launch` row. `docs/CLOUD_ENVIRONMENT.md`: `RENFORGE_STARTUP_TIMEOUT`. `CHANGELOG.md`.

## Reviewer notes

- A launch runs in the background and a game that exits fails at once, so the longer deadline only delays the failure of a game that hangs.
- The no-op editor applies to every launch, including the user's own sessions. A launched game is driven through a tool, and setting `RENPY_EDIT_PY` restores an editor.

## Series

#115 first proposed this work as two large PRs (about 20,000 lines, nearly
half tests) and asked whether smaller pieces would be preferred. Launch
isolation then landed on its own as #125. The engine and launch part of
item 2 was next prepared as two PRs of about 3,700 added lines, each mixing
three or four independent changes. Here it is split into PRs 4-8, one change
each, so that each can be reviewed, merged, or declined on its own, and a
question about one does not hold up the others. PRs 1-3 are smaller fixes
from a review of the 0.7.6 shadow-lint and isolation code.
The agent play loop (item 3) is not in this series.

| # | PR | Depends on |
|---|----|------------|
| 1 | fix(shadow): shadow lint hardening after 0.7.6 | none |
| 2 | fix: isolation, saves and stop-receipt fixes after #125 | none |
| 3 | fix: two small contract fixes (policy for staged validate, POSIX receipts) | 2 (stacked on it) |
| 4 | fix(tools): keep one-shot Ren'Py commands out of the player's saves | none |
| 5 | fix(bridge): store-safe names, picklable saves, loads that restart, Ren'Py 8.0-8.2 | none |
| 6 | feat(sdk): run each game on the Ren'Py minor it was made for | 5 at runtime (8.0-8.2 games need its bridge); 4 for the `.rpe` adapters |
| 7 | feat(launch): report a game's startup error at once | none |
| 8 | feat(launch): a configurable 180 s startup deadline, and no editor window on a crash | none |

Apart from 3 (stacked on 2) and 6 (best merged after 5), any order works.
Between themselves they conflict only in CHANGELOG.md, `docs/MCP.md`, the
`renforge_launch` description and its contract snapshot, the first lines of
`launch_with_bridge`, and the ends of test files. With all eight merged onto
0.7.6 and those conflicts resolved, the full suite passes (1537 passed,
73 skipped). Several also touch files that #130 changes; whichever lands
second will be rebased.

**macOS CI.** Every change in this series was tested on macOS in CI on an
earlier version of its branch (see Validation). Since then, GitHub has often
not assigned a macOS runner: the job waits, then is cancelled without running
a single step. If the macOS job here is cancelled or fails without test
output, that is most likely the cause, not the change; the Linux and Windows
jobs are the ones to read.

## Final checklist

- [x] The PR is focused on one coherent change.
- [x] Tests were added or updated for behavior changes.
- [x] Generated `src/renforge/ui/static/` assets remain untracked; CI and release builds produce them.
- [x] No credentials, tokens, personal paths, or other secrets are included.
- [ ] I understand the submitted code and can explain how it works. (for the submitter)

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_011nJrsUG6GL8R3yUG6sHAn3
