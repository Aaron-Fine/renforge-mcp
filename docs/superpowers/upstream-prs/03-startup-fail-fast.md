<!--
title: feat(launch): report a game's startup error at once
head: Aaron-Fine:upstream-pr/startup-fail-fast
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#37
-->
> PR 3 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

A game that stops on Ren'Py's error screen before RenForge's bridge has
published now fails within seconds with `GAME_STARTUP_ERROR` and the game's
own error report, instead of waiting out the whole startup deadline. Every
launch failure once the game has started carries `details.log_tail`, the end
of the `log.txt` this launch wrote. A game that exits before the bridge comes
up is classified by its own messages, not by any mention of "display".

## Motivation and related issue

- A script that does not parse, or an exception in init code that runs before
  the bridge's init block, leaves the game on its error screen. The launch
  then waits out the deadline and returns `BRIDGE_CONNECTION_TIMEOUT` with no
  reason.
- A timeout or an early exit does not say where startup stopped, and some
  games quit on their own checks and say why only in `log.txt`.
- An exit whose output mentions "display", "x11" or "wayland" anywhere (for
  example a traceback through Ren'Py's display code) is reported as
  `DISPLAY_START_FAILED`, and `stdout`/`stderr` are passed on with terminal
  escapes in them.

Refs #115 (launch reliability).

## Changes

All in `bridge/launcher.py`:

- **Startup reports**: before spawning, the launcher stamps `traceback.txt`,
  `errors.txt` and `log.txt` (mtime, size, inode). A report written during
  this launch, read without following links and bounded, fails the launch
  with `GAME_STARTUP_ERROR` once it has been there 3 seconds and the bridge
  has still not published. `details.file` names the report,
  `details.report` holds its short part, and the message quotes the error
  line. A report with no text yet (Ren'Py writes its byte-order mark first)
  does not count, and the report is read again when the error is built.
- **After the bridge publishes**: `errors.txt` is checked once more when the
  bridge answers, since duplicate labels are reported after init. Any other
  later error screen still gives a ready launch, as before. At the deadline,
  a report written during the launch replaces `BRIDGE_CONNECTION_TIMEOUT`
  with the report's error.
- **Early exits**: an exit is `DISPLAY_START_FAILED` only on SDL's or Ren'Py's
  own message (`No available video device`, `x11 not available`,
  `Couldn't open X11 display` and similar, `Could not set video mode.`), or
  when this launch's `log.txt` says the display never opened. Otherwise a
  report makes it `GAME_STARTUP_ERROR`; without one, SDL's or ALSA's own
  audio failure message (`Couldn't open audio device`, `No available audio
  device`, `Audio target '...' not available`) makes it
  `AUDIO_INITIALIZATION_FAILED`, and anything else is
  `RENPY_PROCESS_EXITED`, whose fix now points at `details.log_tail` first.
  `stdout` and `stderr` have control characters and terminal escapes removed
  and are cut to 4,000 characters, keeping the end.
- **Display failure while running**: a game that wrote a report and whose
  `log.txt` says the display never opened is `DISPLAY_START_FAILED`, with the
  report attached, even while it keeps running.
- **`details.log_tail`**: up to 8 non-empty lines from the end of this
  launch's `log.txt`, on `GAME_STARTUP_ERROR`, `DISPLAY_START_FAILED`,
  `AUDIO_INITIALIZATION_FAILED`, `RENPY_PROCESS_EXITED` and
  `BRIDGE_CONNECTION_TIMEOUT`. These errors also carry `details.phases` and
  `details.environment`.
- The `renforge_launch`, `renforge_jump` and `renforge_new_game` descriptions
  name the new code and field (contract snapshot regenerated).

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1689 passed, 69 skipped (Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - unit tests run the launcher against a fake game on a clock that moves
    only on sleep, covering each classification above, a run with no new
    report, a report or log that is a link, a report caught before its text,
    and a bridge that publishes within the grace period;
  - two new real-engine tests in `test_integration_sdk.py`: an init error
    fails within 30 seconds with the report and leaves no injected files, and
    a `DISPLAY` that cannot open keeps `DISPLAY_START_FAILED`.
- CI on the fork at 74d20cf: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.

## User-facing changes

- New error code `GAME_STARTUP_ERROR`, from `renforge_launch`,
  `renforge_jump` and `renforge_new_game`.
- New field `details.log_tail` on launch failures once the game has started;
  `details.file` and `details.report` on display and audio failures that
  wrote a report.
- `DISPLAY_START_FAILED` says "The game could not open its display before the
  bridge came up." and its fix adds "(or launch with display='xvfb')".
- A troubleshooting row for `GAME_STARTUP_ERROR` in `docs/MCP.md`.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- A launch that used to time out on an init or parse error now fails early
  with `GAME_STARTUP_ERROR`.
- Some early exits change code: a bare mention of display, X11 or Wayland no
  longer makes `DISPLAY_START_FAILED`, an exit with a report is
  `GAME_STARTUP_ERROR` whatever its output says about audio, an exit without a
  report that only mentions audio with "fail" or "error" (such as
  `Selected audio device: default` before an unrelated crash) is
  `RENPY_PROCESS_EXITED` (was `AUDIO_INITIALIZATION_FAILED`), and an exit whose
  `log.txt` says the display never opened is `DISPLAY_START_FAILED` (was
  `RENPY_PROCESS_EXITED`).
- A game whose own `config.exception_handler` handles an error raised before
  the bridge's init block, and then needs more than 3 seconds to reach that
  block, is stopped with `GAME_STARTUP_ERROR` although it would have run.
  `docs/MCP.md` lists this as a known limit.

## Documentation

`docs/MCP.md` (a new "Startup failures" section, the `renforge_launch`,
`renforge_jump` and `renforge_new_game` rows, a troubleshooting row),
`docs/ARCHITECTURE.md` (fast startup failure), `CHANGELOG.md`, and the three
tool descriptions.

## Reviewer notes

- Launch results carry the game's own diagnostics with control characters
  and terminal escapes removed but otherwise unredacted: at most 4,000
  characters of the report (the head of `errors.txt`, the tail of
  `traceback.txt`), an error line of at most 300 characters, 8 lines of
  `log.txt` of at most 300 characters each, and 4,000 characters each of
  `stdout` and `stderr`. `docs/MCP.md` says so.
- A launch is never retried, and the error does not suggest a relaunch.
- RenForge does not change SDL's video driver. When `SDL_VIDEODRIVER` pins a
  driver that cannot start, SDL's "<driver> not available" message counts as
  a display failure.
- Errors before the game starts, a cancelled launch, and the bridge's own
  manifest publication errors carry no `log_tail`.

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
