<!--
title: fix: isolation, saves and stop-receipt fixes after #125
head: Aaron-Fine:upstream-pr/fixes-isolation
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#30
-->
> PR 2 of 8 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

Follow-ups to launch isolation (#125). The PR opens with the macOS fix for
the opt-in SDK isolation test that was asked for after #125 merged. The rest
are fixes to the reuse check, save listing and import, and stop and save
receipts, plus test hygiene. Each fix has a regression test that fails
without it.

## Motivation and related issue

On macOS the opt-in SDK isolation test passed the raw temporary savedir to
`import_host_slots`. It failed with `SAVE_IMPORT_FAILED: savedir destination
must not be a symlink: /var`. The other items came from a review of the
0.7.6 isolation code, and each was reproduced in a test first.

Follow-up to #125. Refs #115.

## Changes

- **SDK test.** It imports into the canonical savedir, resolving only the
  shared temp folder as `renforge_saves import` does. It passes again where
  the temp dir sits under a link.
- **Reuse check:**
  - a relative save location or HOME that a running game reports never
    counts as isolated, because the game resolves it from its own working
    directory;
  - a `renforge-session-*` folder counts as a session root only if it
    exists as a real folder, not a link or junction, on every OS. On POSIX
    it must also be owned by this user, since another user may make that
    folder in a shared `/tmp`.
- **Save listing and import:**
  - `config.save_directory` is read only from regular script files in
    `game/`, never through a linked `game/*.rpy`;
  - a `slots` iterable is read only one name past the 1000-slot cap
    (Python API);
  - on Linux, no-follow file operations open ancestors search-only
    (`O_PATH`), so a save folder below an ancestor that can be traversed but
    not listed still works. Links are still refused.
- **Stop receipts:**
  - a dangling link left by a failed cleanup is not listed in
    `files_deleted`;
  - a stop that fails partway still lists the files it deleted;
  - removed Live Editor asset folders are listed, after their files.
- **Other:**
  - launch status drops a stale language-mismatch message once the game
    reports the requested language;
  - a Live Editor save of a file under `game/game/` names that file in
    `files_touched`;
  - the activity journal keeps the sidecar it just wrote, even after the
    clock moved backward, and keeps the entry when a late path cannot be
    encoded.
- **Docs.** The `home` option says what an omitted `home` resolves to
  beside a `savedir` path (it follows `RENFORGE_ISOLATION`).
- **Tests:**
  - ambient `RENFORGE_POLICY*` settings are cleared in the shared setup;
  - the FIFO tests fail on a deadline instead of hanging;
  - the close-lock test waits until `close()` is actually blocked;
  - the slot scan is also checked to run outside the close lock;
  - the 249-character slot test skips where Windows long paths are off.

## Validation

- `python -m compileall src tests`: ok
- `python -m pytest -q`: 1385 passed, 61 skipped (3ba2858: 1367 passed, 61 skipped)
- `npm --prefix ui run build`: ok (i18n GREEN); no UI changes
- Manual verification:
  - `RENFORGE_SDK_TESTS=1 RENFORGE_SDK_VERSION=8.5.3 pytest tests/test_integration_sdk.py -k isolation`
    under xvfb on Linux: passed. It also passed with `TMPDIR` pointing at a
    symlink, the setup that reproduced the macOS failure before the fix.
  - Under an exported `RENFORGE_POLICY=enforce`, two `test_server.py` tests
    failed at 3ba2858. The shared setup now clears that setting.
  - Each new test was run against the 0.7.6 code first and failed there.
- macOS: passed on `7a591d7`, including the macOS fix this PR opens with; the only later commit edits CHANGELOG.md.

## User-facing changes

- An isolated launch refuses to reuse a running game that reports a
  relative save location or HOME, or whose session root is missing, a
  link, or (on POSIX) another user's. This fails closed.
- Stop receipts are more exact. A dangling link is no longer listed, a
  partial failure keeps the files it deleted, and asset folders are listed.
- Launch status no longer shows a mismatch message beside
  `language_applied: true`.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

None.

## Documentation

CHANGELOG (Unreleased) and the `home` option description (contract
snapshot regenerated).

## Reviewer notes

- Two existing tests changed because they encoded a bug or a risky pattern:
  - `test_editor_save_receipt_reads_only_a_completed_commit` asserted that
    a record `game/hud.rpy` is the file `game/screens.rpy`. Editor
    records are always game-relative, so it is `game/game/hud.rpy`, and
    the assertion is now the nested case.
  - `test_partial_savedir_cleanup_still_reports_the_paths_it_removed`
    replaced the shared `shutil.rmtree`. It now patches the launcher
    module's own reference, and so does the new dangling-link test.
- New tests patch module-local names (`util.files`'s and `save_isolation`'s
  own `os`), not process-wide `os.open` or `os.getuid`.
- On Windows the session-root check compares no owner (per-user `%TEMP%`).
  An owner-SID check, for machines with a shared `TEMP`, is left for a
  follow-up issue.
- The search-only open is Linux-only. On macOS and BSD, Python exposes no
  `O_SEARCH`, so the old read-only open stays.
- The long-path skip only matters on Windows with long paths disabled, and
  was not run there.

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
