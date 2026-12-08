<!--
title: fix: two small contract fixes (policy for staged validate, POSIX receipts)
head: Aaron-Fine:upstream-pr/contract-fixes
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#31
-->
> PR 3 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: 2 (stacked on it).

## Summary

Two small changes to the public contract, kept apart so they can be judged
on their own. This PR is stacked on PR 2 (isolation fixes); review only its
last four commits.

## Motivation and related issue

- The policy does not classify `renforge_validate`, so a call is always
  allowed. Lint runs the shadow's `init python` blocks with the server's
  privileges, and `staged` lets the caller supply those bytes. That is the
  capability `renforge_eval` gates as `open_world`.
- The savedir receipt of `renforge_saves save` and the receipts of the
  files `renforge_saves import` copied are `str(path)`. On Windows they use
  backslashes, while every other receipt uses `/`.

Follow-up to #116 (write receipts) and #125. Refs #115.

## Changes

- **Policy.** `renforge_validate` with non-empty `staged` is
  `renforge_validate.staged` (`open_world`), allowed by `authorize=true` or
  an allowlist entry. Without `staged` it is `observational`. A new
  `authorize` parameter is used only by the policy.
- **Receipts.** The project-relative-else-absolute-POSIX rule moves from
  `tools.live` into `util.files.receipt_path`, so `save_isolation` can use
  it, and the savedir and import receipts go through it. It also falls back
  to the absolute path when `resolve()` raises `RuntimeError` on a link
  loop (Python 3.11 and 3.12).

## Validation

- `python -m compileall src tests`: passed
- `python -m pytest -q`: 1390 passed, 61 skipped (base branch: 1385 passed, 61 skipped)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Manual verification:
  - the denied staged call never reaches `validate_project`;
  - with upstream's old rule in place, the in-project savedir test, the
    simulated-Windows receipt test and the link-loop test fail.
- macOS: passed before the branch was rebased onto the final isolation fixes (PR 2); the rebased commits have not run on macOS.

## User-facing changes

- `renforge_validate` gains `authorize`.
- Savedir and import receipts use `/` on every OS. A savedir inside the
  project is project-relative in `files_touched`. The `savedir` field is
  unchanged.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Under `RENFORGE_POLICY=enforce`, `renforge_validate` with `staged` needs
  `authorize=true` or an allowlist entry. Nothing changes with the default
  `off`.
- Windows callers that compared receipts as native strings get
  `/`-separated paths.

## Documentation

CHANGELOG, docs/POLICY.md (covered tools), docs/MCP.md (the `staged` policy
note and write receipts), and the `renforge_validate` parameter (contract
snapshot regenerated).

## Reviewer notes

- Each change has its own commits (policy: one; receipts: two), so either
  can be dropped on its own.
- The link-loop test swaps `util.files`' own `Path`, not `pathlib.Path`.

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
