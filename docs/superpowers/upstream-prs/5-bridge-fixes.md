<!--
title: fix(bridge): store-safe names, picklable saves, loads that restart, Ren'Py 8.0-8.2
head: Aaron-Fine:upstream-pr/bridge-fixes
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#35
-->
> PR 5 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

The injected bridge no longer breaks when a game's store shadows a builtin or one of its imports, saves with the bridge injected work again, Quit/Load/Main Menu requests reach the engine, and the bridge starts and records dialogue on Ren'Py 8.0-8.2.

## Motivation and related issue

- `init python` runs with the store as globals: a game's `define id = Character(...)` made the bridge's `id(node)` say a line, and `default types = [...]` replaced its `types` module.
- In `init python`, `object` is `RevertableObject`, so every save failed with "cannot pickle '_thread.lock' object".
- Restart/quit signals were caught as errors, so those buttons, and loads on 8.0/8.1, never took effect.
- 8.0 has no `config.label_callbacks`, so the bridge did not start; 8.0-8.2 recorded no dialogue.

Part of #115, item 2. Refs #115

## Changes

- `bridge/guard.py` rewrites the injected bridge and Live Editor so every builtin read and top-level import uses a private `_rfb_` name, keeping line numbers. Names Ren'Py rebinds on purpose stay store names; unsafe source is refused.
- Runtime objects derive from `builtins.object`. Restart and quit count as control flow; an inline load replies `restarting: true`.
- 8.0's `config.label_callback` is chained. On 8.0-8.2 dialogue is reported as written, `[...]` unsubstituted.

## Validation

- `python -m compileall -q src tests`: passed
- `python -m pytest -q`: 1393 passed, 62 skipped (18 new tests)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Real engine (Xvfb): the new store-shadowing game test (play, dialogue incl. `extend` and a counting interpolation, save, load) passes on 8.0.3 through 8.6.0 (7 versions). On `main` it fails on 8.0.3 (the bridge never comes up). Full `test_integration_sdk.py` on 8.5.3: 21 passed, 1 failed (`test_live_imagebutton_idle_hover_pipeline`, the 1 px hover offset that also fails on `main` locally).
- macOS: passed on the final commit.

## User-facing changes

- Saves, loads and Quit/Main Menu buttons work through the tools; games that shadow builtins work.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None. Contract snapshot unchanged.

## Documentation

- `docs/ARCHITECTURE.md`: the guard. `docs/MCP.md`: 8.0-8.2 dialogue. `CHANGELOG.md`: Unreleased.

## Reviewer notes

- The guard runs on every launch (about 35 ms bridge, 56 ms Live Editor).
- `main` cannot resolve an 8.0 SDK, so 8.0 becomes reachable with PR 6 (engine select); the 8.0.3 run loaded that PR's version detection for the run only.
- An inline 8.0/8.1 load emits `load.completed` before the engine restarts.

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
