<!--
title: feat(sdk): run each game on the Ren'Py minor it was made for
head: Aaron-Fine:upstream-pr/engine-select
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#36
-->
> PR 2 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

`version="stable"` now picks the SDK of the Ren'Py minor a game records for
itself, and every path that runs the SDK on a game refuses engines older than
8.0, and malformed version selectors or pins, before it downloads, writes or
launches anything.

## Motivation and related issue

Today `stable` always means the configured SDK (8.5.3 by default). Ren'Py
does not load scripts across a minor version, so an 8.1 game can fail to
parse on 8.5. Nothing refuses a 7.x game or SDK before RenForge downloads
an SDK, injects the bridge and starts the game.

Part of #115, item 2 (the engine half). Refs #115.

## Changes

- **Engine record** (`sdk.py`, `bundled_engine_version`): with `stable`, a
  game's engine is read from, in order, a `renpy_version` pin in the
  project's `renforge.json`, the shipped `renpy/vc_version.py` (or
  `renpy/__init__.py` on 8.0, which keeps its version there), else
  `game/script_version.txt`. A project-local or cached SDK must then have the
  same minor and the same or a newer patch. An explicit `version`, a project
  with no record, and `RENPY_SDK_HOME` keep the major-version rule, and
  `RENPY_SDK_HOME` wins even for a game that records another minor.
- **Version grammar**: a version is three dotted ASCII numbers, each at most
  four digits without a leading zero. A `version` or an engine file may carry
  a build suffix after the triple; a pin may not. A `script_version.txt` must
  hold a complete three-number tuple. An engine file
  outside the grammar records nothing; a pin or `version` outside it is an
  error.
- **Reading a game folder**: version files are read only as small regular
  files: a file that is a link, a FIFO or a device is ignored, and a `renpy/`
  or `game/` folder link is followed only while it stays inside the project.
  An SDK root is still read following its own links. A deeply nested
  `renforge.json` counts as unparseable.
- **Dual 7.x/8.0 builds**: a 7.4 or 7.5 build that also ships an 8.0 engine
  counts as 8.0 only with a Python 3 runtime in `lib/`; without `lib/`, a
  `renpy/` with `.pyo` files and no `__pycache__/` is the Python 2 engine.
- **Refusals** (`require_supported_runtime`): a game or selected SDK older
  than 8.0 gives `UNSUPPORTED_RENPY_VERSION` (`details.source` is
  `bundled_engine` or `selected_sdk`); a malformed `version`,
  `RENPY_SDK_STABLE_VERSION` or `renforge.json` pin gives
  `INVALID_RENPY_VERSION`, with `details.source` and `details.value` (control
  characters escaped, cut to 80 characters, a non-string named by its type).
  Both use `phase="checking_runtime_compatibility"`. The record is read once
  per operation: `resolve_supported_sdk` runs the check and passes the record
  it read to `get_or_install_sdk`, so the check and the SDK choice judge the
  same record. Launch calls the two separately, because it refuses before
  session reuse and injection, long before it resolves the SDK.
- **Callers**: launch (and so `renforge_jump` and `renforge_new_game`),
  autopilot, the low-level Python launcher, `renforge_validate`, dashboard
  lint, and the one-shot SDK commands (translations, dialogue export, web
  build, distribution). `renforge_validate` follows the game's engine but
  still never uses an SDK found inside the project, and its refusal adds
  `checks` and `details.project_path`.
- **Downloads**: when the exact release a game records cannot be downloaded
  (including TLS and truncated-response errors), the error says how to pin
  another release of that minor, pass `version`, or set `RENPY_SDK_HOME`.
- **Dashboard story map** (`ui/graph.py`): the dump is skipped, and the map
  built from the scan alone, for a refused game. The cache key now includes
  the engine-version files and which engine of a dual build runs, so fixing a
  pin or updating the engine rebuilds the map.
- **8.0 SDKs**: an 8.0.x SDK is recognised by its `renpy/__init__.py`, so
  `version="8.0.3"` can use a cached or downloaded 8.0 SDK.
- The demo game pins 8.5.3 in `renforge.json`, and the demo-based
  integration tests use that pin.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1708 passed, 67 skipped (Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no change under `ui/`;
  `src/renforge/ui/graph.py` is the Python dashboard backend)
- Manual verification:
  - unit tests check that a refused launch resolves no SDK and injects
    nothing, a refused autopilot run resolves no SDK, and the low-level
    launcher refuses a 7.x SDK before it takes the project lock;
  - the demo-based tests in `test_integration_sdk.py` and the Live Editor
    acceptance file run on the engine the demo pins.
- CI on the fork at 471e536: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.

## User-facing changes

- New error codes `UNSUPPORTED_RENPY_VERSION` and `INVALID_RENPY_VERSION`.
- New optional `renforge.json` key `renpy_version`.
- RenForge may download more SDKs, one per minor a game records, also from
  read-only tools that run the SDK (the dashboard's story map, translation
  statistics, dialogue export).
- The `version` descriptions of `renforge_launch`, `renforge_validate`,
  `renforge_jump` and `renforge_new_game`, and the `renforge_launch` and
  `renforge_validate` descriptions, explain the selection and the refusals
  (contract snapshot regenerated).

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Ren'Py 7.x games and SDKs are refused before launch, validate, autopilot
  and the one-shot SDK commands.
- A game that records its engine no longer uses a cached or project SDK of
  another minor.
- A malformed `renforge.json` `renpy_version` is an error, not ignored.
- A `version` or `RENPY_SDK_STABLE_VERSION` with a leading zero, a component
  over four digits, or non-ASCII digits, accepted before, is refused.
- A project's recorded engine can make `renforge_validate` (default
  `version`) download that minor's SDK, where before it used the server's
  stable SDK. Pass an explicit `version` or set `RENPY_SDK_HOME` to keep the
  old behaviour.

## Documentation

`docs/MCP.md` (runtime compatibility, a new "Which SDK is used" section, the
`renforge_validate` `version` note), `docs/ARCHITECTURE.md` (SDK resolution),
`docs/CLOUD_ENVIRONMENT.md` (the demo pin and the integration suite),
`CHANGELOG.md`, and the tool descriptions listed above.

## Reviewer notes

- Main's bridge already runs on 8.0-8.2 (see Runtime compatibility in
  `docs/MCP.md`); this PR is what sends those games to their own engines.
- "Bundled engine" means the managed SDK that matches the game's version;
  the game's own executable is never run.
- `RENPY_SDK_HOME` never yields to a recorded minor; changing that is one
  argument in `get_or_install_sdk`.
- Adding a `script_version.txt` to a source project is not a neutral pin:
  Ren'Py turns developer mode off when it exists. `renforge.json`, which
  Ren'Py never reads, is the pin for source projects.
- An interrupted install can leave a version's cache slot empty until the
  next install, as before.
- Upstream's `tests/test_lint.py` and `tests/test_translation.py` each get a
  one-line patch-target change (and the `sdk` import it needs): they patch
  `sdk.get_or_install_sdk`, which `resolve_supported_sdk` now calls, instead
  of the name the module under test imported.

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
