<!--
title: feat(observe): add renforge_observe; choose and click from an observation
head: Aaron-Fine:upstream-pr/observe
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#40
-->
> PR 7 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: 6 (stacked on it).

## Summary

Adds `renforge_observe`, a read-only tool that returns one compact snapshot
of the current interaction: dialogue, label, the controls that move the game
on, the game's own interface (`chrome`), key bindings, stability, lifecycle
and ending evidence, a `forward` hint, and an optional bounded PNG.
`renforge_select_choice` and `renforge_click_element` can act on an
observation: a menu entry runs its own action, and a choice made from an
observation that is out of date is refused as `stale`.

This PR is stacked on PR 6 (control discovery). A cross-fork PR can only
target `main`, so it also shows PR 6's 33 commits. Review the 97 commits
that `upstream-pr/collector` does not have, starting at 733fa1a
(feat(observe): add renforge_observe and act on observed controls): 91 of
this PR's own and six merges that bring in PR 6's later commits. 919ea44,
391ebaa, 93d7194, a2ab58a and 6ed047a bring in its review fixes, keeping
both sides where the two PRs change the same lines (CHANGELOG.md, test
imports); 6ed047a also moves this PR's menu tests to PR 6's `_menu_entry`
helper. c4e715a brings in PR 6's renamed helpers and renames this PR's
calls of them to match. Or compare `upstream-pr/collector` with
`upstream-pr/observe`.

## Motivation and related issue

An agent playing a game today combines `renforge_game_state`,
`renforge_list_choices`, `renforge_list_ui_elements` and a screenshot, and
still has to work out on its own whether the game waits for a click, a choice
or nothing. It cannot tell a decision from the quick menu, a loop from new
content, or a script ending from a return to the main menu, and nothing stops
it from acting on a screen that changed since it looked. `renforge_observe`
answers those in one call, from the records PR 6 collects.

Refs #115 (item 3, the agent play loop).

## Changes

- **`renforge_observe(project_path, screenshot=true)`** (policy:
  `observational`): `session_id`, `interaction` (the `ui.interact`
  generation), `observation_id` (a hash of the interaction's screens and
  controls), `stable` with `unstable_reason` (`transition`, `pause`,
  `not_ready`), `dialogue` (`who`, `what`), `statement`, `label`, `seen`,
  `screens` (with `modal` and `kept_up`), `controls`, `chrome`, `readout`,
  `keys`, `input_candidates`, `omitted`, `lifecycle` and `ending`,
  `game_error`, and `forward` (`dismiss`, `wait`, `choose` or `none`).
  Defaults and repeats are left out (`compact.py`); the bridge returns raw
  records and the host classifies them (`interaction.classify`).
- **Screenshot**: scaled down to at most 384 KiB of PNG
  (`util/images.bounded_png`), whose pixels must decode, whose chunks must
  have four-letter ASCII names and valid CRCs, and whose IEND chunk must be
  intact, with `frame_hash` and a `frame` descriptor. A requested screenshot
  that cannot be captured is an error (`screenshot capture failed`).
  A `frame` descriptor guard is matched by its `frame_id` alone; a plain hash
  object is still read by `sha256` before `frame_id`, as before.
  `renforge_click_at` accepts that descriptor as `expected_frame_id`, so
  screenshot coordinates refer to the delivered image; a descriptor from
  another session or of another capture size is refused.
- **Endings**: `lifecycle.phase` is `ended` only after a confirmed root
  script `return` reaches the main menu; a main menu alone is not an ending.
  `renforge_poll_events` reports one `ending` event (`reason:
  "script_return"`).
- **Choices** (`renforge_select_choice`): new optional `interaction`,
  `session_id` and `observation_id`; with them, a changed game is refused with
  `stale` and an unsettled screen with `unstable`, and the refusal carries the
  current `observation`. A menu entry or key binding runs its action (`via:
  "action"`), so clipped entries can be chosen. Text matching more than one
  choice is refused (`ambiguous choice; provide its listed index`, with
  `matches`); text with its listed `index` picks among equal captions.
  Refusals are `ok: false` with an `error`. `renforge_list_choices` returns
  the listing's `observation_id`, so a listed index can be sent with its
  guard. A guarded selection, or a click with a `frame` descriptor in
  `expected_frame_id` or `expected_screenshot`, sent to a game whose running
  bridge predates the guards is refused with `GUARD_UNSUPPORTED` (the
  bridge's `ping` now names the guards it checks).
- **Clicks** (`renforge_click_element`): accepts ids from
  `renforge_observe`; runs a semantic control's action once the screen is
  settled (else `unstable`); refuses a control listed as `covered` or not
  `clickable` with `UI element has no eligible click` instead of clicking
  whatever is on top. A drawn semantic control that another control takes
  the pointer over is `covered` too, so its action does not run; an entry
  clipped out of view has nothing drawn to check and still runs. A quick
  save, quick load or rollback run this way emits its business event, so
  `wait_for_effect` resolves. A pointer click that waits for its effect gets
  its own interaction id when none was sent, and only an event carrying that
  id ends the wait; a strict correlation wait that names no interaction is
  refused.
- **Nested interactions**: an action that opens a nested interaction (a menu
  screen outside the game menu) replies early with `nested_interaction: true`
  and the caller's `interaction_id`; observe to see it. A
  `renforge_run_scenario` `select_choice`, `click` or `click_at` step
  answered this way is marked `nested_interaction: true`. When the action
  ends, a `nested_action.ended` event (`command`, `ok`, `error`) says how; a
  failure, raised or returned, is also a `bridge.error` event.
- **Bridge faults**: a fault in the bridge's per-interaction callback no
  longer reaches the game. It is reported once as a `bridge.error` event,
  which `renforge_get_errors` also returns.
- **No game**: live tools, the screenshot tools included, return `code:
  "NO_RUNNING_GAME"`, or `GAME_STARTING` while a launch is starting, instead of
  `bridge metadata failed validation`.
- **Autopilot** selects a menu entry by caption and listed index, so entries
  that share a caption are both explored, and reports refused choices in
  `choice_errors`. A selection refused as `stale` or `unstable` is listed
  again and retried, up to three attempts, while the captions are unchanged.
- **Say events** carry the speaker's display name as `who` (for `extend`,
  the speaker it continues); a line shown twice is recorded twice. A speaker
  name is substituted only through plain variables, never by running game
  code again (a property, `__getattr__` or `__getattribute__` is not read),
  and is reported unknown otherwise.

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1941 passed, 72 skipped (fork CI, Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Manual verification:
  - two new real-engine tests in `test_integration_sdk.py`: a modal screen's
    Hide button is clickable and dismisses it; ending detection tells a
    script `return` from `renpy.full_restart()` (parametrized).
- CI on the fork at 6ed047a: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.
- macOS: passed at 6ed047a.

## User-facing changes

- New tool `renforge_observe`; with `screenshot=true`, a capture that fails
  is an error.
- `renforge_select_choice` gains `interaction`, `session_id` and
  `observation_id`; `renforge_click_at` `expected_frame_id` also takes an
  object (the `frame` descriptor). Contract snapshot regenerated.
- `renforge_list_choices` returns `observation_id`.
- New error codes `NO_RUNNING_GAME`, `GAME_STARTING` and
  `GUARD_UNSUPPORTED`; new events `ending`, `nested_action.ended` and
  `bridge.error`; new reply fields `nested_interaction`, `via`,
  `unlisted_receiver`, `choice_errors`.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- `renforge_select_choice` refuses text that matches more than one choice
  (it took the shortest substring match), and returns refusals as `ok:
  false` with `error`.
- `renforge_click_element` refuses a covered or not clickable control instead
  of clicking through to the control on top.
- `renforge_list_choices` now includes clipped and disabled entries of the
  active menu.
- Callers that matched `bridge metadata failed validation` get `code:
  "NO_RUNNING_GAME"` or `GAME_STARTING`.

## Documentation

`docs/MCP.md` (new Observe section, the tool rows, the observation click
path), `docs/POLICY.md` (`renforge_observe` among the covered tools; a
scenario click or choice step is `mutating`, a standalone
`renforge_click_element` or `renforge_select_choice` call is unmanaged, and
either runs the game's own action), `docs/ARCHITECTURE.md` (how observe
reads and classifies the collector's records), `CHANGELOG.md`, and the tool
descriptions.

## Reviewer notes

- The observation classifier is in `interaction.py`, which PR 6 embeds into
  the bridge, so host and bridge classify the same way.
- A pointer click is not held back on an unsettled screen, except by
  `renforge_select_choice` when the caller passes an observation's ids.
  Running an action is.
- `observation_id` hashes the session, interaction, screens, controls,
  input candidates and lifecycle, not readout text, so a change to readout
  alone does not make a choice stale.
- `_renforge_observe_dialogue` and `_renforge_observe_raw` hand each step to
  a named helper: the say-screen scan, the stored-line fallback, the
  statement and label, the game error, the elements, the observation id and
  the screenshot. The callbacks `_renforge_install_callbacks` installs hand
  the answer to a nested request and the root-gameplay check to helpers too.
  The bridge runtime tests show screens through one `_showing()` helper.

## Known limits

- A click that falls back to the synthetic cursor is pressed about 0.1 s
  after its frame guard passed, and only a new interaction cancels it, so a
  hover redraw in the same interaction can put another control under the
  point. `docs/MCP.md` says so. A fix would check the frame guard and the
  receiving widget again at press time.
- `renforge_select_choice` and `renforge_click_at` cannot send an
  `interaction_id`, so when nested actions answered early overlap, their
  `nested_action.ended` events do not say which request ended. A fix would
  give every command that can answer early an id, returned in its reply and
  put on the event.
- After a stale refusal, autopilot accepts a fresh listing with the same
  captions in the same order, so a different menu with the same captions can
  be chosen while the old branch counts as explored. A fix would compare a
  stable menu identity before retrying.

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
