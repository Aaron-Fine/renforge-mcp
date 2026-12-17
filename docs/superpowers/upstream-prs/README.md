# Upstream PR series: what is left of #115

Fork-only. The files next to this one are the descriptions for the nine PRs
still to open on `alex-jordan547/renforge-mcp`. Each file starts with an HTML
comment giving the title, head branch, and fork dry-run PR; paste everything
below that comment as the description.

## Already upstream

Launch isolation (#125) and the first eight-PR series: shadow fixes (#132),
isolation fixes (#131), one-shot saves (#133), bridge fixes (#134), and the
review fixes #135, #136 and #137. Upstream `main` is a254a73 (2026-12-13).

## The nine PRs

| # | Branch | Fork dry run | Depends on |
|---|--------|--------------|------------|
| 1 | `upstream-pr/contract-fixes` | #31 | none |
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

- 1 and 2: `docs/MCP.md`, contract snapshot.
- 2, 3, 4, 5 (launch path): `docs/MCP.md`, `bridge/launcher.py`,
  `tool_definitions.py`, contract snapshot, launcher tests,
  `test_tool_registration.py`, `test_integration_sdk.py`.
- 1 with 5, 7, 8, 9: test file ends (`test_editor_coordinator.py`,
  `test_policy.py`, `test_tool_definitions.py`).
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

## After opening

- Replace "PR N" in each description with the upstream PR number.
- Fixes go to the `upstream-pr/*` branches on the fork.

## Still fork-only after these nine

- `renforge_mod` (walkthrough mods under `game/mods/<name>`).
- `renforge_session` (persistent saves, start at a label, import a player
  save).
- The state directory outside the game folder (`RENFORGE_STATE_DIR`), which
  both of the above use and which overlaps upstream #130.
- `RENFORGE_TOOLSETS` tool groups, and the fork's extra CI (bubblewrap sandbox
  tests, bandit).
