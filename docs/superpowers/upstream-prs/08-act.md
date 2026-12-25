<!--
title: feat(act): add renforge_act with bounded native-skip progression
head: Aaron-Fine:upstream-pr/act
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#41
-->
> PR 8 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: 7 (stacked on it).

## Summary

Adds `renforge_act`, the play step: act on one control from an observation,
press a key, or just continue, then let the game progress with Ren'Py's own
skip, bounded, until the next decision, and return the next observation. The
preferences that progression changes are restored when it stops, on every
exit path. It never selects a control on its own.

This PR is stacked on PR 7 (observe), which is stacked on PR 6. A cross-fork
PR can only target `main`, so it also shows those PRs' 130 commits. This PR's
own commits are the 32 from ea56ec1 (feat(act): add renforge_act with bounded
native-skip progression) to c8412f9 (fix(play): settle looks again when less
than one poll is left), and eighteen review commits, 36bb774 to 3e5523e,
90d36c6, and 212ff07 to cca9552. The 32 were written on an earlier PR 7
commit. Twenty-six merge commits, e14c614, 236fb9d, 31fd876, e163692,
459a4f6, 8a09909, 869c580, 329bb51, f27595a, 762da73, 11a93f7, 6b752f0,
a6fa69b, d2bd3e9, 03426c7, a7e118d, 491551d, 45a9eb5, c8269c8, 1dc36f9,
4de5508, cb1ff99, 38dcad7, 29044d9, 128af4c and 4093f14, bring in PR 7's
later commits. They add nothing of their own beyond keeping both sides where
the two PRs add lines to the same place (the covered tools in
`docs/POLICY.md`, the tool table in `docs/MCP.md`, the ends of
`tests/test_bridge_runtime.py` and `tests/test_bridge_client.py`,
`_renforge_observe_raw`, and `observe` in `tools/live.py`), renaming this
PR's calls of PR 6's helpers to their new names (1dc36f9), and moving this
PR's menu tests to PR 6's `_menu_entry` helper (4093f14). GitHub lists
commits by date, so PR 7's later commits may appear among this PR's. To see
only this PR's changes, compare `upstream-pr/observe` with
`upstream-pr/act`.

## Motivation and related issue

With `renforge_observe` alone, an agent playing a game spends one or two tool
calls per line of dialogue: observe, advance, observe again. Most lines need
no decision. `renforge_act` turns "click past everything until something
needs a decision" into one call, using Ren'Py's native skip, and reports what
it passed (`crossed`) so nothing is read blind.

Refs #115 (item 3, the agent play loop).

## Changes

- **`renforge_act(project_path, observation_id, id, value, screenshot,
  timeout)`** (policy: `mutating`):
  - `id` is a control or chrome id from the observation, or `key/<name>`
    (a-z, arrows, escape, return, space, tab); no `id` continues from the
    current state.
  - `value` is text for an input (submitted with Enter), a number for a bar,
    `{x, y}` for a viewport, a control id for a drag's drop target (empty
    string drops on nothing), or `true`/`false` to hold or release a key.
  - Refusals: `stale`, `unstable`, `missing` (with the current observation),
    `disabled`, `covered`, `value_required`, `text_required`, `unsupported`,
    `unsupported_input`, `key_or_control`, `no_pointer_target`, and an
    unknown key. Text or a value sent to a control that only takes a click
    is refused as `unsupported` before any input. Continuing is never
    refused.
  - Returns `ok`, `action_outcome` (`succeeded`, `refused`, `unknown`,
    `none`), the next compact observation with `observation_status`, and
    `progress` (`stop`, `steps`, `crossed` with `seen: true` on repeated
    lines, `ending`), plus a `hint` when nothing could continue. A requested
    screenshot the bridge did not capture leaves the settled text
    observation current with `observation_status: "bridge_error"` and the
    reason in `progress.observation_error`; the action's outcome stands.
  - `timeout` (0.1 to 120 s, default 30) budgets the action and the
    progression; a request that times out while the game is busy is asked
    again while the budget remains.
- **Progression** (`progression.py`, new, and the bridge): a leased native
  skip that stops at every new interaction and resumes only after checking a
  line the player would click past. It stops before choices, inputs, custom
  actionable screens, interactions it cannot classify, a line already passed
  in this call (`stop: "loop"`), an ending, the main menu, an error, or the
  budget. A stuck pause is clicked once; a click the bridge refuses as stale or
  unstable (nothing posted) is tried again, up to three tries. When cleanup
  finds that the run already ended (`max_steps`, `loop`), it reports that
  stop rather than `timeout`; a bridge lost, or a game that exited or
  crashed, while clicking past a line with no budget left is the outcome,
  not a timeout. A repeated line recovered from a saved frame keeps
  `seen: true` in `crossed`.
- **Restored settings**: while it progresses, the game's skip preferences,
  text speed, transitions and `config.skip_delay` (set to 0) are changed;
  they are restored when it stops, including when the game quits, reloads or
  raises. A fault in the bridge's own progression check ends it with `stop:
  "error"`, `progress.ok: false` and `progress.error`, instead of reaching the
  game's error screen.
- **Bridge commands**: `act`, `progression` (start, poll or stop) and
  `dismiss_if` (dismiss only while a given line is still current, used to
  click past a line that only has optional buttons beside it). The client's
  `progression` options never replace the operation's id.
- **Observe**: `forward` hints point at `renforge_act`; each `keys` entry
  names the `key/<name>` that fires it (`act`); the bridge's `observe` reply
  carries a running progression's record.
- **Events**: `renforge_poll_events` replies carry `oldest_cursor` and
  `truncated` (events after `since` already left the bounded buffer). Say
  events carry `say_id` and `seen`.
- **Launch defaults**: launched games run with vsync off
  (`RENPY_GL_VSYNC=0`) unless `RENFORGE_VSYNC=on` or `RENPY_GL_VSYNC` is set,
  and sessions with isolated preferences start with transitions off unless
  `RENFORGE_TRANSITIONS=on`. These never change the player's own preferences.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 2139 passed, 79 skipped (fork CI, Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Manual verification:
  - five new real-engine tests in `test_integration_sdk.py`: act edits an
    input then advances to a decision; bounded progression restores
    preferences and stops at a custom hub; native skip obeys its step budget
    and returns the next stable line; terminal boundaries (a custom screen, a
    clean exit, a non-zero exit) do not count as story endings; the play loop
    reaches a gate, refuses a stale choice, marks repeated lines, and chooses
    (with temporary saves, so the demo's own saves are untouched).
- CI on the fork at 4093f14: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.
- macOS: passed at 4093f14.

## User-facing changes

- New tool `renforge_act`; `renforge_observe`'s description now points at it
  (contract snapshot regenerated).
- New environment variables `RENFORGE_VSYNC` and `RENFORGE_TRANSITIONS`.
- New fields `oldest_cursor` and `truncated` on `renforge_poll_events`, and
  `say_id` and `seen` on say events. `progress.observation_error` when a
  requested screenshot was not captured.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- Every launched game now runs with vsync off unless `RENFORGE_VSYNC=on` or
  `RENPY_GL_VSYNC` is set. Vsync makes each frame wait for the display, and a
  hidden or locked window can be throttled to tens of milliseconds a frame,
  which caps skipping at a few lines a second.
- Sessions with isolated preferences start with transitions off unless
  `RENFORGE_TRANSITIONS=on`. Sessions that use the player's own preferences
  are not changed.

## Documentation

`docs/MCP.md` (new Act section, the `renforge_act` row, the observe and act
examples, which pick a listed control only when there is one, and when an
observation counts as current),
`docs/ARCHITECTURE.md` (progression), `docs/POLICY.md` (`renforge_act` is
`mutating`), `docs/CLOUD_ENVIRONMENT.md` (the two new variables),
`CHANGELOG.md`, and the tool descriptions.

## Reviewer notes

- Progression skips unread lines too. Each line it passes is returned in
  `crossed`, so the agent still sees the text.
- The policy classifies the call, not the button behind an `id`: acting on a
  `chrome` id can save, load, return to the main menu or quit, as
  `renforge_control` does, still at `mutating` risk. `docs/POLICY.md` says so.
- The top-level `ok` is the action's; `progress.ok` is the progression's. A
  lost reply to an input is `action_outcome: "unknown"` with `retry_safe:
  false`; the description tells agents not to repeat a successful or
  uncertain action because the follow-up observation failed.
- The launch defaults could be a PR of their own; they are here because
  progression is what needs them.
- The bridge's `act` handler hands a click to `_renforge_act_click` and text
  to `_renforge_act_text`. In `tools/live.py`, `play`'s continue step is
  `_play_continue`, and `_advance_with_client` leaves the settled frame to
  `_apply_settled_frame`. `play` is the entry point; `_act` and
  `_advance_until` are private and not in `__all__`.

## Known limits

- The progression check tests the lease deadline before it observes, so a
  slow observe can still turn skip on or post a dismiss after the lease has
  ended. A fix would check the deadline again after observing and
  classifying.
- The per-control fingerprint that refreshes a token leaves out the effects
  of sibling actions, so a changed side effect can refresh an old token. A
  fix would fingerprint the whole action list for equality.
- Ren'Py's rollback, load and restart signals derive from `BaseException`,
  and the act handlers catch only `Exception`, so their metadata is lost on
  those paths. A fix would add a `BaseException` branch that attaches the
  metadata and re-raises.
- `dismiss_if` is bounded only by the socket deadline and can post after the
  caller gave up. A fix would send an `expires_at` that the bridge checks
  before posting.
- A held key is recorded only by its physical key, so a late release can end
  a later hold of the same key. A fix would give each hold a token, checked
  with the session on release.
- A continue with no control resolves the bridge separately in each phase,
  so a game replaced in between can slip in. A fix would use one client per
  step and stop if its session changes.
- When the lease ends it restores the saved preferences even where game
  script changed them during the run. A fix would restore only values still
  equal to what the lease set.
- Tests: the `running_bridge` pump also ticks progression, so some tests can
  race it. A fix would stop the pump after setup in those tests.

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
