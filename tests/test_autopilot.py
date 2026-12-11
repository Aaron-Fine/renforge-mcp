from pathlib import Path

from renforge.autopilot import _menu_listing, _story_labels

_DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo_game"


def test_story_labels_excludes_internal_labels() -> None:
    labels = _story_labels(_DEMO)
    assert {"start", "village_gate", "crossroads", "ending_light", "main_menu"} <= labels
    assert not any(name.startswith("_") for name in labels)


class _ChoiceClient:
    def __init__(self, menu_choices: list[dict]) -> None:
        self.menu_choices = menu_choices

    def list_menu_choices_info(self) -> dict:
        return {"choices": self.menu_choices, "observation_id": "frame"}

    def list_choices(self) -> list[dict]:
        raise AssertionError("Autopilot must not depend on the broad list_choices schema")


def test_menu_choices_accepts_one_proven_menu_item() -> None:
    menu_choice = {
        "index": 2,
        "text": "Continue",
        "screen": "kinetic_continue",
    }

    assert _menu_listing(_ChoiceClient([menu_choice])) == ([menu_choice], "frame")


def test_menu_choices_returns_only_bridge_proven_menu_items() -> None:
    menu_choices = [
        {"index": 1, "text": "Take the ridge", "screen": "story_menu"},
        {"index": 2, "text": "Stay home", "screen": "story_menu"},
    ]

    assert _menu_listing(_ChoiceClient(menu_choices)) == (menu_choices, "frame")


def test_menu_choices_does_not_infer_custom_choices_from_control_count() -> None:
    assert _menu_listing(_ChoiceClient([])) == ([], "frame")


def test_autopilot_launches_are_isolated_whatever_the_server_default(tmp_path, monkeypatch) -> None:
    """renforge_autopilot has no authorize; RENFORGE_ISOLATION=existing must not hand it the player's saves."""
    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_ISOLATION", "existing")
    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    seen = {}

    def fake_launch(sdk, project, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop after the first launch")

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", fake_launch)
    try:
        autopilot_module.autopilot(object(), RenpyProject(_DEMO), max_runs=1)
    except RuntimeError:
        pass
    assert seen.get("savedir") == "temporary"
    assert seen.get("home") == "temporary"


def test_a_refused_choice_ends_the_run_and_is_reported(tmp_path, monkeypatch) -> None:
    """A refused selection must not count as explored or keep re-queuing the menu."""
    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))

    class _RefusingClient:
        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            return {"choices": [{"index": 0, "text": "Left"}, {"index": 1, "text": "Right"}]}

        def select_choice(self, **_kwargs):
            return {"ok": False, "error": "ambiguous choice"}

        def advance(self):
            raise AssertionError("a refused choice must end the run")

    class _Session:
        client = _RefusingClient()

        def close(self):
            pass

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", lambda *_a, **_k: _Session())
    report = autopilot_module.autopilot(object(), RenpyProject(_DEMO), max_runs=2, max_steps=10, settle=0)
    assert report["runs"] == 2
    assert report["runs_pending"] == 0
    assert report["choices_explored"] == 0
    assert [item["choice"] for item in report["choice_errors"]] == ["Left", "Right"]
    assert report["choice_errors"][0]["error"] == "ambiguous choice"


def test_autopilot_does_not_follow_a_linked_state_folder(tmp_path, monkeypatch) -> None:
    """The progress file goes where captures go: never through a link in the state tree."""
    import os

    import pytest

    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject
    from renforge.state import project_state_dir
    from renforge.util.files import PrivatePathError

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    project = RenpyProject(_DEMO)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    state = project_state_dir(project.root)
    state.parent.mkdir(parents=True)
    try:
        os.symlink(elsewhere, state, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")
    monkeypatch.setattr(autopilot_module, "launch_with_bridge",
                        lambda *_a, **_k: pytest.fail("must not launch"))

    with pytest.raises(PrivatePathError):
        autopilot_module.autopilot(object(), project, max_runs=1)
    assert list(elsewhere.iterdir()) == []


def test_autopilot_progress_does_not_follow_a_link_at_the_leaf(tmp_path, monkeypatch) -> None:
    """A link planted at autopilot.json is refused, never written through."""
    import os

    import pytest

    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject
    from renforge.state import ensure_project_state_dir

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    project = RenpyProject(_DEMO)
    outside = tmp_path / "outside.json"
    outside.write_text("keep", encoding="utf-8")
    leaf = ensure_project_state_dir(project.root) / "autopilot.json"
    try:
        os.symlink(outside, leaf)
    except OSError:
        pytest.skip("symlinks are not available")

    class _EmptyClient:
        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            return {"choices": []}

        def advance(self):
            return None

    class _Session:
        client = _EmptyClient()

        def close(self):
            pass

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", lambda *_a, **_k: _Session())
    report = autopilot_module.autopilot(object(), project, max_runs=1, max_steps=2, settle=0)
    assert report["runs"] == 1
    assert outside.read_text(encoding="utf-8") == "keep"


def test_two_choices_with_the_same_caption_are_both_explored(tmp_path, monkeypatch) -> None:
    """Autopilot picks by the listed index, so a repeated caption is not refused as ambiguous."""
    import shutil

    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject

    project_root = tmp_path / "demo"
    shutil.copytree(_DEMO / "game", project_root / "game")
    picked = []

    class _RepeatingCaptionClient:
        def __init__(self):
            self.chosen = False

        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            if self.chosen:
                return {"choices": []}
            return {"choices": [{"index": 3, "text": "Repeat"}, {"index": 4, "text": "Repeat"}]}

        def select_choice(self, text=None, index=None):
            if index is None:
                return {"ok": False, "error": "ambiguous choice; provide its listed index"}
            picked.append(index)
            self.chosen = True
            return {"ok": True}

        def advance(self):
            return {"ok": True}

    class _Session:
        def __init__(self):
            self.client = _RepeatingCaptionClient()

        def close(self):
            pass

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", lambda *_a, **_k: _Session())
    report = autopilot_module.autopilot(object(), RenpyProject(project_root), max_runs=2, max_steps=3, settle=0)
    assert report["choice_errors"] == []
    assert report["choices_explored"] == 2
    assert sorted(picked) == [3, 4]


def _scripted_session(monkeypatch, client):
    import renforge.autopilot as autopilot_module

    class _Session:
        def __init__(self):
            self.client = client

        def close(self):
            pass

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", lambda *_a, **_k: _Session())
    return autopilot_module


def test_a_repeated_caption_carries_the_listing_frame_and_a_stale_one_is_listed_again(tmp_path, monkeypatch) -> None:
    """A HUD control that goes away between listing and selection shifts the listed indexes.

    With a repeated caption the index picks, so the selection carries the
    listing's observation_id; the bridge refuses the old index as stale and
    autopilot lists again and selects by the new one.
    """
    import shutil

    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    project_root = tmp_path / "demo"
    shutil.copytree(_DEMO / "game", project_root / "game")
    sent = []

    class _ShiftingClient:
        def __init__(self):
            self.listings = 0
            self.chosen = False

        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            if self.chosen:
                return {"choices": [], "observation_id": "after"}
            self.listings += 1
            if self.listings <= 2:
                # Listed while a HUD control (index 0) is still up.
                return {"choices": [{"index": 1, "text": "Repeat"}, {"index": 2, "text": "repeat"}],
                        "observation_id": "with-hud"}
            return {"choices": [{"index": 0, "text": "Repeat"}, {"index": 1, "text": "repeat"}],
                    "observation_id": "without-hud"}

        def select_choice(self, text=None, index=None, *, observation_id=None, **_kwargs):
            sent.append((text, index, observation_id))
            if observation_id != "without-hud":
                return {"ok": False, "error": "stale"}
            self.chosen = True
            return {"ok": True}

        def advance(self):
            return {"ok": True}

    autopilot_module = _scripted_session(monkeypatch, _ShiftingClient())
    report = autopilot_module.autopilot(object(), RenpyProject(project_root), max_runs=1, max_steps=3, settle=0)

    assert report["choice_errors"] == []
    assert report["choices_explored"] == 1
    assert sent == [("Repeat", 1, "with-hud"), ("Repeat", 0, "without-hud")]


def test_a_repeated_caption_that_stays_stale_ends_the_run_unexplored(tmp_path, monkeypatch) -> None:
    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    sent = []

    class _AlwaysStaleClient:
        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            return {"choices": [{"index": 0, "text": "Left"}, {"index": 1, "text": "Left"}],
                    "observation_id": "frame-%d" % len(sent)}

        def select_choice(self, **kwargs):
            sent.append(kwargs)
            return {"ok": False, "error": "stale"}

        def advance(self):
            raise AssertionError("a stale choice must end the run")

    autopilot_module = _scripted_session(monkeypatch, _AlwaysStaleClient())
    report = autopilot_module.autopilot(object(), RenpyProject(_DEMO), max_runs=1, max_steps=5, settle=0)

    assert report["choices_explored"] == 0
    assert report["choice_errors"] == [{"choice": "Left", "error": "stale"}]
    assert len(sent) == 3  # _SELECT_ATTEMPTS in all
    assert all(item.get("observation_id") for item in sent)


def test_a_menu_that_changes_while_stale_ends_the_run(tmp_path, monkeypatch) -> None:
    """Listed again after a stale refusal, a different menu is not this replay's branch point."""
    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    sent = []
    menus = iter([
        [{"index": 0, "text": "Left"}, {"index": 1, "text": "Left"}],
        [{"index": 0, "text": "Left"}, {"index": 1, "text": "Left"}],
        [{"index": 0, "text": "Up"}, {"index": 1, "text": "Down"}],
    ])

    class _ChangingClient:
        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            return {"choices": next(menus), "observation_id": "frame"}

        def select_choice(self, **kwargs):
            sent.append(kwargs)
            return {"ok": False, "error": "stale"}

        def advance(self):
            raise AssertionError("a changed menu must end the run")

    autopilot_module = _scripted_session(monkeypatch, _ChangingClient())
    report = autopilot_module.autopilot(object(), RenpyProject(_DEMO), max_runs=1, max_steps=5, settle=0)

    assert len(sent) == 1
    assert report["choices_explored"] == 0
    assert report["choice_errors"] == [{"choice": "Left", "error": "stale"}]


def test_a_unique_caption_is_selected_on_a_frame_that_changes_every_read(tmp_path, monkeypatch) -> None:
    """A timed choice's repeating timer (or a looping animation) changes the frame on every read.

    A caption no other entry shares finds its entry by itself, so no frame
    guard goes with it and the menu is explored at the first attempt.
    """
    import shutil

    from renforge.project import RenpyProject

    monkeypatch.setenv("RENFORGE_STATE_DIR", str(tmp_path / "state"))
    project_root = tmp_path / "demo"
    shutil.copytree(_DEMO / "game", project_root / "game")
    sent = []

    class _TickingClient:
        def __init__(self):
            self.reads = 0
            self.chosen = False

        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices_info(self):
            self.reads += 1
            if self.chosen:
                return {"choices": [], "observation_id": "tick-%d" % self.reads}
            return {"choices": [{"index": 0, "text": "Left"}, {"index": 1, "text": "Right"}],
                    "observation_id": "tick-%d" % self.reads}

        def select_choice(self, **kwargs):
            sent.append(kwargs)
            if "observation_id" in kwargs:
                # The frame has ticked since it was listed: a guarded select is always stale.
                return {"ok": False, "error": "stale"}
            self.chosen = True
            return {"ok": True}

        def advance(self):
            return {"ok": True}

    autopilot_module = _scripted_session(monkeypatch, _TickingClient())
    report = autopilot_module.autopilot(object(), RenpyProject(project_root), max_runs=1, max_steps=3, settle=0)

    assert report["choice_errors"] == []
    assert report["choices_explored"] == 1
    assert sent == [{"text": "Left", "index": 0}]
