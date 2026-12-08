# Upstream PR series (item 2 of #115, plus review fixes)

Fork-only. The files next to this one are the descriptions for the eight PRs
to open on `alex-jordan547/renforge-mcp`. Each file starts with an HTML
comment giving the title, head branch, and the fork dry-run PR; paste
everything below that comment as the description.

## Why the series is split

Upstream issue #115 proposed the fork's work as two large PRs (about 20,000
lines, nearly half tests) and asked whether smaller pieces were preferred.
Launch isolation landed alone as #125, and the maintainer then asked to settle
"shape and split" for the next PRs. The engine and launch part of item 2 was
first prepared as two draft PRs (fork dry runs #32 and #33, about 3,700 added
lines), each mixing three or four independent changes. They were split into
five PRs, one change each, so that each can be reviewed, merged, or declined
on its own, and a question about one does not hold up the others. Three
smaller fix PRs from the review of the 0.7.6 code join them. The agent play
loop (item 3) comes later.

| # | Branch | Fork dry run | Depends on |
|---|--------|--------------|------------|
| 1 | `upstream-pr/fixes-shadow` | #29 | none |
| 2 | `upstream-pr/fixes-isolation` | #30 | none |
| 3 | `upstream-pr/contract-fixes` | #31 | 2 (stacked) |
| 4 | `upstream-pr/oneshot-saves` | #34 | none |
| 5 | `upstream-pr/bridge-fixes` | #35 | none |
| 6 | `upstream-pr/engine-select` | #36 | 5 at runtime, 4 for the `.rpe` adapters |
| 7 | `upstream-pr/startup-fail-fast` | #37 | none |
| 8 | `upstream-pr/launch-defaults` | #38 | none |

All branches start at upstream `main` 3ba2858 (0.7.6), which upstream `main`
still was on 2026-12-08.

PR 3 is stacked on PR 2. A cross-fork PR cannot target another PR's branch
upstream, so opening it against `main` shows PR 2's commits too (its
description says to review only the last four). Its commits apply to 0.7.6 on
their own except for an end-of-file conflict in `tests/test_save_isolation.py`.
Either open it now with that note, or open it once PR 2 merges.

## Sanity check (2026-12-08)

- No fork-only files (`TODO.md`, `docs/superpowers/**`, `.coderabbit.yaml`,
  `.claude/**`, `scripts/capture_observe_baseline.py`), personal paths, game
  names, or model names in any branch diff.
- Every docs claim checked against code: new error codes
  (`GAME_STARTUP_ERROR`, `UNSUPPORTED_RENPY_VERSION`, `INVALID_RENPY_VERSION`),
  `details.log_tail`, `RENFORGE_STARTUP_TIMEOUT`, `RENPY_EDIT_PY`, the
  `renforge_validate.staged` policy, and `RENPY_MULTIPERSISTENT` are in
  `docs/MCP.md` (and `docs/POLICY.md` where relevant).
- All eight merged onto 3ba2858: conflicts only in CHANGELOG.md, the
  `renforge_launch` description and snapshot, the first lines of
  `launch_with_bridge` (PRs 6 and 8), and test-file ends. Full suite on the
  combination: 1537 passed, 73 skipped.
- No unresolved review threads on any dry run.
- Overlap with upstream #130 (open, "Move project runtime state outside
  Ren'Py projects", another contributor): textual conflicts in
  `activity_log.py` (PRs 2, 3), `tools/live.py` (PR 3), `ui/graph.py` (PR 6),
  and the contract snapshot (PRs 1, 6, 7). Whichever lands second rebases.

## macOS CI

Each change passed the macOS job on an earlier version of its branch:

- PRs 1 and 2: passed on `a8f47b2` and `7a591d7`; only CHANGELOG.md changed
  after.
- PR 3: passed before its rebase onto PR 2's final commits.
- PRs 5, 6, 7: passed on the final commit.
- PRs 4 and 8: passed inside the combined drafts (#32, #33); one later commit
  each (`106d24e`, `befdf4e`) has not run on macOS.

Since 2026-12-01, macOS jobs on the fork are often cancelled after 15 to 27
minutes without a runner assigned and without running any step. This is
GitHub runner capacity, not a test failure, and upstream CI may show the same.
Every description says so.

## After opening

- Replace "PR N" in each description with the upstream PR number.
- Watch each PR for CI and review comments; fixes go to the `upstream-pr/*`
  branches on the fork.
