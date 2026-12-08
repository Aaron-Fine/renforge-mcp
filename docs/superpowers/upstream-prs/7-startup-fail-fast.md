<!--
title: feat(launch): report a game's startup error at once
head: Aaron-Fine:upstream-pr/startup-fail-fast
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#37
-->
> PR 7 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

A game that stops on Ren'Py's error screen during startup now fails within seconds with `GAME_STARTUP_ERROR` and the game's own error report, instead of waiting out the whole startup deadline. Timeouts and early exits say where startup stopped (`details.log_tail`).

## Motivation and related issue

Today an init error, or a script that does not parse, gives `BRIDGE_CONNECTION_TIMEOUT` after 90 s with no reason.

Refs #115 (launch reliability).

## Changes

- `GAME_STARTUP_ERROR`: the launcher stamps `traceback.txt` and `errors.txt` before spawning and fails on a new one with `details.file`, the short `details.report`, and the error line in the message. `errors.txt` is checked again once the bridge answers, since scripts that do not parse still start it; a game that exits instead of showing its error screen gets the same code with its output.
- A display or audio failure also writes `traceback.txt`; it keeps `DISPLAY_START_FAILED` or `AUDIO_INITIALIZATION_FAILED` with the report attached. A display that never opened is recognised from `log.txt`, even while the game keeps running.
- Reports and `log.txt` are read bounded and never through a link; an earlier run's report, or one with no text yet, does not count. The report is re-read when the error is built.
- `details.log_tail` (the end of this launch's `log.txt`) on timeouts and early exits.

## Validation

- `python -m compileall -q src tests`: passed
- `python -m pytest -q`: 1397 passed, 64 skipped (30 new unit tests, 3 new real-engine tests)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Real engine (Xvfb, `RENFORGE_SDK_TESTS=1`): `test_integration_sdk.py`, one engine at a time.
  - New tests (an init error fails fast and leaves no injected files; a `DISPLAY` that cannot open keeps `DISPLAY_START_FAILED`): passed on 8.1.3 through 8.6.0. On `main` they time out (8.5.3) or end in `RENPY_PROCESS_EXITED` (8.0.3).
  - Full file on 8.5.3: 23 passed, 1 failed (a 1 px hover offset that also fails on `main` locally).
  - On 8.0.3, `main`'s bridge does not start, so its bridge tests fail as on `main`, and so does the display test (the bridge's own init error comes first, now reported as `GAME_STARTUP_ERROR`). With PR 5 (bridge fixes) applied, all three new tests pass on 8.0.3.
- macOS: passed on the final commit.

## User-facing changes

- New error code `GAME_STARTUP_ERROR`; new field `details.log_tail`; `details.file`/`details.report` on display and audio failures that wrote a report.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- A launch that used to time out on an init or parse error now fails early with `GAME_STARTUP_ERROR`.

## Documentation

- `docs/MCP.md`: Startup failures, including `SDL_VIDEODRIVER=wayland,x11` as an opt-in for locked Wayland desktops, plus troubleshooting rows. `docs/ARCHITECTURE.md`: fast startup failure. `CHANGELOG.md`.

## Reviewer notes

- Launch results carry the game's own diagnostics, unredacted: at most 4,000 characters of the report (the head of `errors.txt`, the tail of `traceback.txt`), 8 lines of `log.txt`, and 4,000 characters each of `stdout` and `stderr`. `docs/MCP.md` says so.
- A launch is never retried. An error raised while Ren'Py compiled changed scripts can clear on the next launch; the suggested fix says so and leaves relaunching to the agent.
- RenForge does not change SDL's video driver. Defaulting Wayland sessions to `wayland,x11` would also make games with a shaped presplash exit, so it is documented as an opt-in.
- Textual conflicts only with the other open PRs (CHANGELOG, `docs/MCP.md`, the `renforge_launch` description, test file ends). The real-engine tests repeat the small `_minimal_game` helper PRs 4 and 5 add; whichever merges second drops its copy.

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
