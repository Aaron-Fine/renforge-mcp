<!--
title: fix(validate): the schema refuses an empty checks list and states the timeout range
head: Aaron-Fine:upstream-pr/contract-validate
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#52
-->
> PR 1d of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

`renforge_validate`'s schema now refuses what the runtime refuses: it
refuses an empty `checks` list, and the `timeout` text states the 0-600
range instead of promising to clamp values the schema already refuses.

## Motivation and related issue

- `renforge_validate`'s schema accepts `checks: []`, which the runtime
  refuses.
- The `timeout` text says explicit values are clamped to 1-600, but the
  schema already refuses anything outside 0-600.

Refs #115.

## Changes

- **Validate schema** (`tool_definitions.py`): `checks` gets `minItems: 1`
  (omitted and `null` stay valid; a repeated `"lint"` is accepted and lints
  once, as the runtime does), its text names the `lint` check, and the
  `timeout` text states the 0-600 range and that a value below 1 second is
  raised to 1. The contract snapshot is regenerated.
- **Docs** (`docs/MCP.md`): the `checks` and `timeout` paragraph follows.
- **Tests** (`test_tool_definitions.py`): the emitted schema admits omitted,
  `null`, `["lint"]` and `["lint", "lint"]`, refuses `[]` and `["LINT"]`,
  and accepts `timeout` 0 and 600 but not 601.

## Validation

- `python -m compileall src tests`: passed (local)
- `python -m pytest -q -p no:cacheprovider`: 1557 passed, 126 skipped, 13
  failed (Python 3.13, Linux, local). The 13 failures are environment-only
  and fail the same way on `upstream/main` here: 10 in
  `test_i18n_locale_contract.py` (no UI toolchain),
  `test_server.py::test_register_tools_forwards_metadata_to_compatible_backends`,
  `test_tool_registration.py::test_public_tool_contract_matches_agent_safe_baseline`
  (no `fastmcp` installed), and
  `test_session_registry.py::test_windows_temp_registry_digest_is_process_stable`.
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - the new schema test needs `fastmcp` and is skipped locally, so its
    assertions were run with `jsonschema` against the regenerated snapshot
    entry, and passed;
  - the contract snapshot was checked against `TOOL_DEFINITIONS` and the
    wrapper signatures (descriptions, parameter texts and sets, schemas,
    defaults) for all 56 tools.
- `python -m pytest -q` in fork CI: 1630 passed, 66 skipped (Python 3.12, ubuntu)
- CI on the fork at 993823f: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs, the package contract checks and the engine integration job
  (Ren'Py 8.5.3) passed.

## User-facing changes

- A client that validates the schema refuses `checks: []` before calling.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- `checks: []` is refused by the schema instead of by the runtime.

## Documentation

`CHANGELOG.md`, `docs/MCP.md` (the `renforge_validate` `checks` and
`timeout` text), and the `renforge_validate` `checks` and `timeout`
parameters (contract snapshot regenerated).

## Reviewer notes

- `minItems` applies to the array branch only, so omitted and `null` stay
  valid.
- The `checks` items keep upstream's `"lint"` enum, which is stricter than
  the runtime: the runtime strips and lowercases each name, so it also takes
  `"LINT"` or `" lint "`. The schema keeps naming the one spelling a client
  should send, and this PR leaves that as it was.
- 1a changes other lines of the `renforge_validate` definition and its
  snapshot entry (the description and a new `authorize`); the two merge
  cleanly in either order.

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
