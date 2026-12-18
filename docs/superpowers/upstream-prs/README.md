# Upstream PR series: what is left of #115

Fork-only. The files next to this one are the descriptions for the twelve PRs
still to open on `alex-jordan547/renforge-mcp`. Each file starts with an HTML
comment giving the title, head branch, and fork dry-run PR; paste everything
below that comment as the description.

## Already upstream

Launch isolation (#125) and the first eight-PR series: shadow fixes (#132),
isolation fixes (#131), one-shot saves (#133), bridge fixes (#134), and the
review fixes #135, #136 and #137. Upstream `main` is a254a73 (2026-12-13).

## The twelve PRs

| # | Branch | Fork dry run | Depends on |
|---|--------|--------------|------------|
| 1a | `upstream-pr/contract-policy` | #49 | none |
| 1b | `upstream-pr/contract-receipts` | #50 | none |
| 1c | `upstream-pr/contract-scenario` | #51 | none |
| 1d | `upstream-pr/contract-validate` | #52 | none |
| 2 | `upstream-pr/engine-select` | #36 | none |
| 3 | `upstream-pr/startup-fail-fast` | #37 | none |
| 4 | `upstream-pr/launch-defaults` | #38 | none |
| 5 | `upstream-pr/fixes2-launch-cleanup` | #46 | none |
| 6 | `upstream-pr/collector` | #39 | none |
| 7 | `upstream-pr/observe` | #40 | 6 (stacked) |
| 8 | `upstream-pr/act` | #41 | 7 (stacked) |
| 9 | `upstream-pr/explain` | #42 | 7 (stacked) |

All branches start at upstream `main` a254a73. PRs 6 to 9 are the agent play
loop (item 3 of #115). A cross-fork PR can only target `main`, so 7 shows 6's
commits and 8 and 9 show 6's and 7's; each description says which commits to
review. Opening 6 and 7 first and 8 and 9 once 7 merges keeps the diffs
readable.

## Overlaps between the branches

Pairwise merge check (`git merge-tree`), not counting CHANGELOG.md, which every
branch adds to:

- 1a and 2: contract snapshot. 1d and 2: `docs/MCP.md`.
- 1b and 1c: `run_scenario` in `tools/live.py` (resolved toward 1b's
  `receipt_path`). 1a and 1d change the `renforge_validate` definition and
  snapshot entry on separate lines and merge cleanly.
- 2, 3, 4, 5 (launch path): `docs/MCP.md`, `bridge/launcher.py`,
  `tool_definitions.py`, contract snapshot, launcher tests,
  `test_tool_registration.py`, `test_integration_sdk.py`.
- 1a with 7, 8, 9: end of `test_policy.py`. 1b with 5:
  `test_editor_coordinator.py`. 1d with 9: end of `test_tool_definitions.py`.
- 2 and 3 with 8 and 9: end of `test_integration_sdk.py`.
- 4 and 8: `bridge/launcher.py`, `docs/CLOUD_ENVIRONMENT.md`.
- 8 and 9 (siblings on 7): most shared files, and the tool count in
  `docs/ARCHITECTURE.md` (58 in each; 59 once both merge).

After each upstream merge, rebase the remaining branches on `main` and re-run
CI on the fork before asking for the next review. Upstream #130 (runtime state
outside projects, another contributor) also overlaps several of these files;
whichever lands second rebases.

## Status on 2026-12-17

- Every branch passed Linux (3.11, 3.12), Windows, macOS and the Ren'Py 8.5.3
  engine job on the fork at its current head.
- CodeRabbit: #40 (observe) has fixes for its follow-up review waiting for
  CodeRabbit to confirm them; no other dry run has open threads. #37 and #38
  have a clean review on their latest commits.
- No fork-only files, personal paths, game names or model names in any branch
  diff.

## Rework on 2026-12-18

- PR 1 (contract fixes, dry run #31) is split into 1a-1d, one change each,
  each on `main` (dry runs #49 to #52). `01-contract-fixes.md` is removed.
- 2 (471e536): a new `resolve_supported_sdk` runs the check and passes the
  record it read to `get_or_install_sdk`; launch still calls the two apart.
- 6 (24dc1a4): the collector's helpers are `_renforge_control_*` and
  `_renforge_location_tuple`, not `_renforge_observe_*` and
  `_renforge_explain_location_tuple`.
- 7 (d6ae087): the long observe functions are split into named helpers, and
  the runtime tests share `_showing()`.
- 8 (90d36c6): the act handler and the play step are split; `act()` and
  `advance_until()` in `tools/live.py` are private.
- 9 (a204729): explain is in its own `bridge/explain.rpy`, appended to the
  injected bridge; its store names are prefixed and its value reader split.

7, 8 and 9 merge the renames and splits in from the PRs below them. The
changes to 2 and 6 to 9 are refactors and change no behaviour.

## After opening

- Replace "PR N" in each description with the upstream PR number.
- Fixes go to the `upstream-pr/*` branches on the fork.

## Still fork-only after these twelve

- `renforge_mod` (walkthrough mods under `game/mods/<name>`).
- `renforge_session` (persistent saves, start at a label, import a player
  save).
- The state directory outside the game folder (`RENFORGE_STATE_DIR`), which
  both of the above use and which overlaps upstream #130.
- `RENFORGE_TOOLSETS` tool groups, and the fork's extra CI (bubblewrap sandbox
  tests, bandit).
