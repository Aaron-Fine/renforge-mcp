<!--
title: feat(bridge): discover controls from Ren'Py's own render and focus data
head: Aaron-Fine:upstream-pr/collector
base: main (alex-jordan547/renforge-mcp)
fork dry run: Aaron-Fine/renforge-mcp#39
-->
> PR 6 of 12 in a series split from #115 so each change can be reviewed on its own (see **Series** below). Depends on: none.

## Summary

The UI tools share one control collector built from Ren'Py's own focus list,
hit test and completed render, instead of rebuilding geometry and modal
blocking by hand. `renforge_list_ui_elements` also lists controls outside the
focus list (inputs, bars, viewports, drags, buttons a modal screen hides,
menu entries clipped out of view) with a canonical `control_id`, `operations`
and a `source` (`file:line`). No new tool. This is the first of the four
play-loop PRs: `renforge_observe` (PR 7) reads the same records.

## Motivation and related issue

- Upstream lists controls from `renpy.display.focus.focus_list` only, so an
  input, a bar, a drag, a disabled button or a clipped menu entry is not
  listed at all.
- `renforge_list_choices` keeps only controls on a screen named `choice`, so
  menus drawn by a custom or NVL screen list no choices.
- `covered` is decided by whether a later control's bounds contain the
  element's centre. That does not follow modal screens, `focus_mask` buttons
  or clipping, so it can disagree with what a click actually reaches.
- `renforge_send_input` text was posted character by character and appended
  to a prefilled input (a default player name) instead of replacing it.

Refs #115 (item 3, the agent play loop).

## Changes

- **One collector** (`bridge/bridge.rpy`): controls are collected once per
  request from engine focus records, supported widgets and the active menu's
  entries on every layer. Bounds come from a bounded walk of the completed
  render, with transforms and clipping applied; `covered` and `clickable`
  follow the engine's own hit test (`focus_at_point`), including modal screens
  and focus-masked buttons. `renforge_list_ui_elements`, `renforge_hit_test`,
  `renforge_scene_tree`, `renforge_hover_element`,
  `renforge_get_ui_element_bounds` and `renforge_list_choices` read the same
  records. The collector stops at 400 controls. `renforge_scene_tree` counts
  the controls past the cap in `omitted.by_reason.max_controls` and the menu
  entries past it in `max_menu_entries`, with `truncated: true`; an item past
  the cap that cannot be read is counted in `max_menu_entries_unread` instead
  of stopping the scan.
- **Shared contract** (`src/renforge/interaction.py`, new): control ids, roles
  and operations. It uses only the standard library and runs on the Python
  embedded in Ren'Py 8.0 onward. `bridge_payload()` puts its source into the
  bridge in place of one marker, so the host and the bridge use one
  implementation; the bridge tests run that same payload.
- **Element ids**: existing ids keep their form. Each element adds
  `control_id` (a canonical `screen/...` id that the UI-element tools also
  accept), `operations`, `source`, `occurrences`, and `click_point` when a
  bounded focus probe proved one. A clipped menu entry is listed with
  `semantic: true`, `bounds: null` and a `bounds_reason`. A drawn button with
  no action is listed with `enabled: false`.
- **Choices**: `renforge_list_choices` lists the active Ren'Py menu's entries
  on any screen and layer that have an on-screen focus rectangle. Duplicate
  captions stay distinct. Only items that Ren'Py's own menu built
  (`renpy.exports.MenuEntry`, through `menu`, `screen=` menus and NVL menus)
  count, so a game screen with its own `items` list is not a menu.
- **Clicks and hover**: `renforge_click_element` clicks the proven
  `click_point`, else the centre of the focus rectangle, and refuses a control
  without a focus rectangle with `UI element has no pointer target`.
  `renforge_hover_element` moves to the point a click would use, and refuses a
  control others cover with `UI element has no eligible click`.
  `renforge_hit_test` returns `topmost: null` with `unlisted_receiver: true`
  when the engine hit a widget the list does not hold.
- **Coordinate clicks**: `renforge_click_at` accepts fractional coordinates;
  a point outside the screenshot (`coordinate_space="screenshot"`, also for
  `renforge_hit_test` and `renforge_send_input` scroll) returns `point is
  outside the screenshot`. A game displayable that decides hover while
  rendering gets the click after the pointer has rested on it for 0.1 s.
- **Input**: `renforge_send_input` text replaces the focused input's text
  through its input value and applies its allow, exclude and length filters;
  the reply has `replaced: true`, `text=""` clears the input, refused text
  returns `text_rejected`, and an input that is not editable refuses text.
  An error raised by the input's value or callback is returned, and the input
  keeps (and shows) the text it had.
- **Scene tree**: `renforge_scene_tree` reports `input_candidates`, custom
  displayables that handle input themselves, with no inferred action.
- **Tests**: shared bridge fakes move to `tests/bridge_harness.py` and
  `tests/conftest.py`; `pyproject.toml` adds `tests` to pytest's
  `pythonpath` so they import under every import mode
  (`tests/test_suite_layout.py` checks that no test module imports another).

## Validation

- `python -m compileall src tests`: passed (fork CI)
- `python -m pytest -q`: 1717 passed, 69 skipped (fork CI, Python 3.12, ubuntu)
- `npm --prefix ui run build`: Not applicable (no UI change)
- Manual verification:
  - three new real-engine tests in `test_integration_sdk.py`: a coordinate
    click on a custom displayable that decides hover while rendering; a
    scaled, scrolling menu on a custom layer; autopilot finishing past a menu
    with clipped entries.
- CI on the fork at 37ddc37: the Linux (Python 3.11 and 3.12), Windows and
  macOS jobs and the engine integration job (Ren'Py 8.5.3,
  `test_integration_sdk.py`) passed.
- macOS: passed at 37ddc37.

## User-facing changes

- New fields on `renforge_list_ui_elements` elements: `control_id`,
  `operations`, `source`, `occurrences`, `click_point`, `semantic`,
  `bounds_reason`. New `input_candidates` on `renforge_scene_tree`, and
  `unlisted_receiver` on `renforge_hit_test`. New `omitted.by_reason` counts
  `max_menu_entries` and `max_menu_entries_unread` on `renforge_scene_tree`.
- The UI-element tools accept a `control_id` wherever they accept an element
  id.
- Tool descriptions changed for `renforge_click_element`, `renforge_hit_test`,
  `renforge_hover_element`, `renforge_list_choices`,
  `renforge_list_ui_elements`, `renforge_scene_tree`, and the `text`
  parameter of `renforge_send_input` (contract snapshot regenerated). No tool
  or parameter is added or removed.

## Internationalization

- [x] New user-visible copy uses i18n keys, or this PR adds no user-visible copy.
- [x] `npm --prefix ui run i18n:check` passes, or i18n is not applicable.

## Breaking changes

- `renforge_list_choices` is no longer limited to a screen named `choice`.
  A game that shows the `choice` screen itself with hand-made items, not
  through `menu` or `renpy.display_menu`, is no longer treated as a menu.
- `renforge_send_input` text replaces the input's text instead of appending
  to it.
- `renforge_click_element` refuses a control without a focus rectangle, and
  `renforge_hover_element` a covered control, instead of moving the pointer.
- `renforge_get_ui_element_bounds` reports `painted_bounds_source:
  "completed-render-alpha"` (was `rendered-alpha`).
- `renforge_hit_test` `topmost` can be null when the point hits something.

## Documentation

`docs/MCP.md` (new Control discovery section, the UI tool rows, the scene-tree
`max_controls` and `max_menu_entries` notes), `docs/ARCHITECTURE.md` (shared
control contract and discovery), `CHANGELOG.md`, and the tool descriptions
listed above.

## Reviewer notes

- Most of the size is `bridge.rpy` (about 2,500 added lines) and its tests.
  Inspection never runs a displayable's input handling or calls its render
  method; alpha checks rasterize the cached render.
- Unhandled custom input is reported as an uncertain region. A game's own
  displayable is listed as a control only when its `action` (or one `*click*`
  attribute) holds Ren'Py Actions; class names are a fallback for roles.
- A coordinate click that rests 0.1 s is serialized in the bridge, held to a
  0.75 s lease and an interaction-generation guard, and replies after it has
  released the pointer. `expected_frame_id` is checked when the request
  arrives, not again before the delayed press.
- The `pyproject.toml` change affects only pytest.
- The collector's helpers for reading actions, values and widget facts are
  named `_renforge_control_*`, and the `(file, line)` normaliser
  `_renforge_location_tuple`; observe (PR 7) and explain (PR 9) call them
  under those names.

## Known limits

- `control_id` and published UI-element ids share one namespace, and a
  published id wins. A widget published with the id `hub/door` therefore
  takes the `control_id` of widget `door` on screen `hub`. A fix needs a
  separate `control_id` selector, or a prefix that published ids cannot use;
  either is a contract change.
- Menu entries past the 400-control cap are classified by reading each
  remaining item's caption and action on the game thread, with no bound. A
  fix would inspect a bounded number and count the rest as unread.
- Coverage is decided from sampled probe points. Small overlays on the probes
  can mark a mostly visible control `covered`, which `renforge_hover_element`
  refuses (and, from PR 7, `renforge_click_element` and
  `renforge_select_choice`), and only one drawing of a shared control is
  probed. A fix would claim coverage only where it is proven and probe every
  visible drawing.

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
