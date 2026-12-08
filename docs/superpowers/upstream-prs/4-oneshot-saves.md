<!--
title: fix(tools): keep one-shot Ren'Py commands out of the player's saves
head: Aaron-Fine:upstream-pr/oneshot-saves
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#34
-->
> PR 4 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Dashboard lint, shadow lint (`renforge_validate`, editor commit/undo), graph dumps, and the translation and dialogue tools no longer rewrite the player's persistent data. Their adapters now ship as `.rpe` zips, which every Ren'Py 8 loads.

## Motivation and related issue

Ren'Py writes a game's persistent data whenever it starts, `lint` included, so each of these one-shot commands rewrote `~/.renpy/<game>/persistent` and `game/saves/persistent`. Separately, the JSON-dump adapter used the `.rpe.py` form, which Ren'Py loads only from 8.3, so graph inspection on 8.0-8.2 ran without it.

Part of #115, item 2. Refs #115

## Changes

- `save_isolation.renpy_tool_environment()` gives each run a disposable HOME, one disposable save location and a disposable `RENPY_MULTIPERSISTENT`, all removed afterwards. Its save adapter reapplies the savedir just before persistent data loads, so a game whose `python early` sets `config.savedir` still reads none of the player's.
- `lint.py`, `editor/shadow.py`, `dump.py` and `translation.py` run the SDK under it.
- The save and dump adapters are `.rpe` zips (`autorun.py`). The dump is written inside the run's own temporary folder, so a timeout's partial file goes with it.

## Validation

- `python -m compileall -q src tests`: passed
- `python -m pytest -q`: 1378 passed, 64 skipped (14 new tests)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Real engine (`RENFORGE_SDK_TESTS=1`, Xvfb). The 3 new minimal-game tests pass on 8.0.3, 8.1.3, 8.2.3, 8.3.7, 8.4.1, 8.5.3 and 8.6.0: lint leaves `~/.renpy` and `game/saves` alone; lint keeps its private savedir under a `python early` `config.savedir`; the `.rpe` dump adapter runs (asserted by a marker). On `main` the two lint tests fail, and the adapter test fails on 8.2.3. Full `test_integration_sdk.py` on 8.5.3: 23 passed, 1 failed (`test_live_imagebutton_idle_hover_pipeline`, the 1 px hover offset that also fails on `main` in this local Xvfb setup).
- macOS: this code passed as part of the earlier combined draft; one later commit (`106d24e`, a private `RENPY_PATH_TO_SAVES` for one-shot runs) has not run on macOS.

## User-facing changes

- Lint, validation, graph and translation runs no longer write the player's persistent data or saves.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None. No public contract change; the tool snapshot is unchanged.

## Documentation

- `docs/MCP.md`: one-shot command isolation. `docs/ARCHITECTURE.md`: the `.rpe` dump adapter. `docs/CLOUD_ENVIRONMENT.md`: minimal fixture games. `CHANGELOG.md`: Unreleased.

## Reviewer notes

- `main` cannot resolve an 8.0 SDK (its `vc_version.py` has no `version =` line), so `RENFORGE_SDK_VERSION=8.0.3` silently uses a cached 8.1. The 8.0.3 run loaded PR 6's (engine select) version detection for that run only.
- The minimal-game helpers in `tests/test_integration_sdk.py` also appear in PR 5 (bridge fixes); whichever merges second keeps one copy.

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
