<!--
title: fix(shadow): shadow lint hardening after 0.7.6
head: Aaron-Fine:upstream-pr/fixes-shadow
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#29
-->
> PR 1 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Fixes in shadow lint, which `renforge_validate` and the Live Editor
commit/undo gate both use, and in the bounded command runner that lint
runs under. Each fix has a regression test that fails without it.

## Motivation and related issue

These came from a review of the 0.7.6 shadow code. Each was confirmed by
reproducing it in a test first. Two of them can lose or hide data: a shadow
build could delete a folder it did not create, and a cleanup failure could
replace the lint result.

Follow-up to #118 (shadow lint). No issue was filed; each item below was found in a review of the 0.7.6 shadow code.

## Changes

- A shadow build never deletes a folder it did not create. The exclusive
  `mkdir` sat inside the `try` whose handler removes the root, so an
  existing folder was deleted with its contents.
- A copy-time quota breach reports the bytes actually measured, which are
  past the limit, not the planned size.
- A cleanup failure no longer replaces the lint failure. The lint error
  carries `cleanup_error` in its details. A cleanup failure after a finished
  lint carries the lint verdict in `details.lint`.
- A linked folder under `game/` that holds a script Ren'Py loads makes the
  shadow incomplete (`linked_directory_with_source`). Such scripts are an
  orphan `.rpyc`/`.rpymc` and `*_ren.py`; they were skipped or replaced by
  an empty placeholder.
- A staged key's `game/` prefix follows the filesystem's name rules, so on
  Windows `Game/x.rpy` names the same file as `game/x.rpy`.
- All linked-folder scans of one shadow share one 50,000-entry, 5-second
  budget. Before, each link got its own, so many links multiplied the time
  spent before the lint timeout even started.
- A failed result that used zero-byte media placeholders carries a `hint`
  naming `RENFORGE_SHADOW_MEDIA=copy`, unless that mode is already set. Lint
  runs the project's `init` code, and that code can read media bytes.
- Bounded commands keep the output already printed when a descendant holds
  the pipes (`read1` instead of `read`). Both readers share one grace period
  instead of 5 seconds each. The capture is still marked truncated.
- Docs: the quota override example exports the variables for the server,
  and the shared, fixed linked-folder scan cap is documented.

## Validation

- `python -m compileall src tests`: ok
- `python -m pytest -q`: 1385 passed, 61 skipped (3ba2858: 1367 passed, 61 skipped)
- `npm --prefix ui run build`: ok (i18n GREEN); no UI changes
- Manual verification: each new test was run against the 0.7.6 code first
  and failed there.
- macOS: passed on `a8f47b2`; the only later commit edits CHANGELOG.md.

## User-facing changes

- `renforge_validate` adds `hint` to a failed result that used media
  placeholders, unless `RENFORGE_SHADOW_MEDIA=copy` is set.
- A lint error whose cleanup also failed carries `cleanup_error`.
  `SHADOW_CLEANUP_FAILED` after a finished lint carries `details.lint`.
- A linked folder under `game/` holding an orphan compiled script or a
  `*_ren.py` file now makes the shadow incomplete.
- A project whose linked folders together hold more than 50,000 entries, or
  take more than 5 seconds to scan, is now incomplete
  (`linked_directory_uninspectable`).

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None. The new result fields are additions. The two stricter verdicts (an
orphan compiled script in a linked folder, and the shared scan budget) fail
closed.

## Documentation

CHANGELOG (Unreleased), docs/MCP.md (shadow quotas and linked folders), and
the `renforge_validate` tool description (contract snapshot regenerated).

## Reviewer notes

- One existing fixture changed. `test_shadow_linked_asset_directory_uses_zero_byte_placeholders`
  used a stray `compiled.rpyc` as its cache file. Ren'Py loads an orphan
  `.rpyc`, so the test asserted the bug. It now uses `bytecode.rpyb`, which
  keeps its intent: a cache file gets no placeholder.
- The shared scan cap has no environment override. Raising the
  `RENFORGE_SHADOW_MAX_*` quotas does not raise it.
- Bounded commands still hold their reader threads and pipe handles until
  the descendant exits. Releasing them needs per-platform cancellable reads,
  which is left for a follow-up issue.
- Other follow-up issues, not in this PR:
  - the main walk drops an orphan `.rpyc` outside linked folders;
  - an OS `EFBIG` (for example `ulimit -f` or FAT32) is reported as a quota
    breach;
  - a linked `game/` can hide archived (`.rpa`) scripts behind placeholders;
  - a retry with `copy` after a placeholder failure.
- The clock test replaces the shadow module's own `time` reference, not the
  process-wide `time.monotonic`.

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
