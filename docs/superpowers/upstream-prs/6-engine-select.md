<!--
title: feat(sdk): run each game on the Ren'Py minor it was made for
head: Aaron-Fine:upstream-pr/engine-select
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#36
-->
> PR 6 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: 5 at runtime (8.0-8.2 games need its bridge); 4 for the `.rpe` adapters.

## Summary

`version="stable"` now picks the SDK of the Ren'Py minor a game records for itself, and launches refuse engines older than 8.0 before doing anything.

## Motivation and related issue

Today `stable` always means the configured SDK (8.5.3). Ren'Py does not load scripts across a minor version, so an 8.1 game can fail to parse on it.

Part of #115, item 2 (the engine half). Refs #115

## Changes

- `sdk.py`: `stable` follows the game's engine: a `renpy_version` pin in `renforge.json`, else the shipped `renpy/vc_version.py` (or 8.0's `renpy/__init__.py`), else `game/script_version.txt`. A project-local or cached SDK must then have the same minor, same or newer patch. Explicit `version`, unrecorded projects and `RENPY_SDK_HOME` keep the major-version rule; `RENPY_SDK_HOME` always wins. Version files are read bounded and only when regular.
- `require_supported_runtime`: pre-8.0 games/SDKs give `UNSUPPORTED_RENPY_VERSION`, malformed selectors/pins `INVALID_RENPY_VERSION`, before any download or launch (launch/jump/new_game, autopilot, Python launcher, validate).
- `renforge_validate` follows the game's engine, still without project SDKs. The demo pins 8.5.3.

## Validation

- `python -m compileall -q src tests`: passed
- `python -m pytest -q`: 1404 passed, 62 skipped (33 new tests)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Real engine (Xvfb): demo tests now resolve the demo's pin. `test_integration_sdk.py` with `RENFORGE_SDK_VERSION` 8.5.3: 21 passed, 1 failed; with 8.0.3: 21 passed, 1 failed (the same demo tests, on the pinned 8.5.3). The failure is the 1 px hover offset that also fails on `main` locally. Acceptance file: 2 failed, the two real-mouse Live Editor drags that also fail on `main` locally.
- macOS: passed on the final commit.

## User-facing changes

- New error codes `UNSUPPORTED_RENPY_VERSION`, `INVALID_RENPY_VERSION`; new `renforge.json` pin. RenForge may download more SDKs, also from read-only tools that run the SDK.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Ren'Py 7.x games and SDKs are refused at launch.
- A recorded game no longer uses a cached SDK of another minor.
- A malformed `renforge.json` `renpy_version` is an error.

## Documentation

- `docs/MCP.md`: Runtime compatibility, "Which SDK is used". `docs/ARCHITECTURE.md`: SDK resolution. `docs/CLOUD_ENVIRONMENT.md`: the demo pin. `CHANGELOG.md`.

## Reviewer notes

- Merge after PR 5 (bridge fixes): this sends 8.0-8.2 games to their own engines, where the bridge needs that PR to start (8.0) and record dialogue (8.0-8.2). PR 4's (one-shot commands) `.rpe` adapters matter there too.
- "Bundled engine" means the managed SDK matching the game's version; the game's own executable is never run.
- `RENPY_SDK_HOME` never yields to a recorded minor; changing that is one argument in `get_or_install_sdk`.
- A project's recorded engine can now make `renforge_validate` (default `version`) download that minor's SDK, where before it reused whatever SDK the server had. The version must be a valid 8.x; set `RENPY_SDK_HOME`, or pass an explicit `version`, to keep the old behaviour. An interrupted install can leave a version's cache slot empty until the next install, as before.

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
