<!--
title: fix(policy): staged validate and wait_until expr need authorize under enforce
head: Aaron-Fine:upstream-pr/contract-policy
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#49
-->
> PR 1a of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Under `RENFORGE_POLICY=enforce`, `renforge_validate` with `staged` text and
`renforge_wait_until` with an `expr` now need `authorize=true` (or an
allowlist entry), like `renforge_eval`. Nothing changes with the default
`off`.

## Motivation and related issue

- The policy does not classify `renforge_validate`, so a call is always
  allowed. Lint runs the shadow's `init python` blocks with the server's
  privileges, and `staged` lets the caller supply those bytes. That is the
  capability `renforge_eval` gates as `open_world`.
- `renforge_wait_until` with an `expr` runs Python in the game on every poll,
  as a scenario `wait` step with an `expr` does, but the scenario step is
  `open_world` while the tool is unmanaged.

Refs #115.

## Changes

- **Policy** (`policy.py`):
  - `renforge_validate` with non-empty `staged` is `renforge_validate.staged`
    (`open_world`); without `staged` it is `observational`.
  - `renforge_wait_until` with an `expr` is `renforge_wait_until.expr`
    (`open_world`); an `expr` that is not a non-empty string is `malformed`;
    a `label` or `screen` wait is `observational`.
  - `renforge_eval` and `renforge_wait_until` share one malformed-expression
    check.
- **Tools** (`tool_registration/project_analysis.py`,
  `tool_registration/runtime_state.py`, `tool_definitions.py`): both tools
  gain an `authorize` parameter, used only by the policy and not forwarded.
  Their descriptions say which form needs it, and the `expr` text says it is
  open-world. The contract snapshot is regenerated for those two tools.
- **Docs**: the server instructions, `docs/POLICY.md` (open-world row,
  denied-calls list, covered tools with the operation ids an allowlist
  needs) and `docs/MCP.md` (policy intro, the `staged` and `expr` notes) list
  both gates.

## Validation

- `python -m compileall src tests`: passed (local)
- `python -m pytest -q -p no:cacheprovider`: 1558 passed, 127 skipped, 13
  failed (Python 3.13, Linux, local). The 13 failures are environment-only
  and fail the same way on `upstream/main` here: 10 in
  `test_i18n_locale_contract.py` (no UI toolchain),
  `test_server.py::test_register_tools_forwards_metadata_to_compatible_backends`,
  `test_tool_registration.py::test_public_tool_contract_matches_agent_safe_baseline`
  (no `fastmcp` installed), and
  `test_session_registry.py::test_windows_temp_registry_digest_is_process_stable`.
- `npm --prefix ui run build`: Not applicable (no change under `ui/`)
- Manual verification:
  - without `fastmcp` locally, the tests that call the tools through a
    client are skipped, so the wrappers were called directly under
    `enforce`: a staged validate and an `expr` wait are denied with
    `POLICY_DENIED` (operations `renforge_validate.staged`,
    `renforge_wait_until.expr`) and never reach `validate_project` or
    `live.wait_until`; with `authorize=true`, and for a plain validate or a
    `screen` wait, they run, and `authorize` is not forwarded;
  - the contract snapshot was checked against `TOOL_DEFINITIONS` and the
    wrapper signatures (descriptions, parameter texts and sets, schemas,
    defaults) for all 56 tools.
- `python -m pytest -q` in fork CI: 1632 passed, 66 skipped (Python 3.12, ubuntu)
- CI on the fork at 70fa7e3: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs, the package contract checks and the engine integration job
  (Ren'Py 8.5.3) passed.

## User-facing changes

- `renforge_validate` and `renforge_wait_until` gain `authorize`.
- Activity log entries for a `renforge_wait_until` with an `expr` record the
  expression as `<redacted>`, as for other open-world calls.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Under `RENFORGE_POLICY=enforce`, `renforge_validate` with `staged` and
  `renforge_wait_until` with an `expr` need `authorize=true` or an allowlist
  entry (`renforge_validate.staged`, `renforge_wait_until.expr`). Nothing
  changes with the default `off`.

## Documentation

`CHANGELOG.md`, `docs/POLICY.md` (covered tools and risk classes),
`docs/MCP.md` (the policy intro, the `staged` and `expr` notes), the server
instructions, and the `renforge_validate` and `renforge_wait_until`
descriptions and parameters (contract snapshot regenerated).

## Reviewer notes

- Two commits, one per gate; the second also moves `renforge_eval`'s
  malformed-expression check into the helper both tools share.
- `renforge_set_var` stays unmanaged, like the other live tools the policy
  does not cover; classifying it would be a separate change.
- 1d changes other lines of the `renforge_validate` definition and its
  snapshot entry (`checks`, `timeout`); the two merge cleanly in either order.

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
