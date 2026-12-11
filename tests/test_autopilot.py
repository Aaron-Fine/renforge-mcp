from pathlib import Path

from renforge.autopilot import _menu_choices, _story_labels

_DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo_game"


def test_story_labels_excludes_internal_labels() -> None:
    labels = _story_labels(_DEMO)
    assert {"start", "village_gate", "crossroads", "ending_light", "main_menu"} <= labels
    assert not any(name.startswith("_") for name in labels)


class _ChoiceClient:
    def __init__(self, menu_choices: list[dict]) -> None:
        self.menu_choices = menu_choices

    def list_menu_choices(self) -> list[dict]:
        return self.menu_choices

    def list_choices(self) -> list[dict]:
        raise AssertionError("Autopilot must not depend on the broad list_choices schema")


def test_menu_choices_accepts_one_proven_menu_item() -> None:
    menu_choice = {
        "index": 2,
        "text": "Continue",
        "screen": "kinetic_continue",
    }

    assert _menu_choices(_ChoiceClient([menu_choice])) == [menu_choice]


def test_menu_choices_returns_only_bridge_proven_menu_items() -> None:
    menu_choices = [
        {"index": 1, "text": "Take the ridge", "screen": "story_menu"},
        {"index": 2, "text": "Stay home", "screen": "story_menu"},
    ]

    assert _menu_choices(_ChoiceClient(menu_choices)) == menu_choices


def test_menu_choices_does_not_infer_custom_choices_from_control_count() -> None:
    assert _menu_choices(_ChoiceClient([])) == []


def test_a_refused_choice_ends_the_run_and_is_reported(tmp_path, monkeypatch) -> None:
    """A refused selection must not count as explored or keep re-queuing the menu."""
    import shutil

    import renforge.autopilot as autopilot_module
    from renforge.project import RenpyProject

    project_root = tmp_path / "demo"
    shutil.copytree(_DEMO / "game", project_root / "game")

    class _RefusingClient:
        def poll_events(self, since=0):
            return {"events": [], "cursor": since}

        def list_menu_choices(self):
            return [{"index": 0, "text": "Left"}, {"index": 1, "text": "Right"}]

        def select_choice(self, **_kwargs):
            return {"ok": False, "error": "ambiguous choice"}

        def advance(self):
            raise AssertionError("a refused choice must end the run")

    class _Session:
        client = _RefusingClient()

        def close(self):
            pass

    monkeypatch.setattr(autopilot_module, "launch_with_bridge", lambda *_a, **_k: _Session())
    report = autopilot_module.autopilot(object(), RenpyProject(project_root), max_runs=2, max_steps=10, settle=0)
    assert report["runs"] == 2
    assert report["runs_pending"] == 0
    assert report["choices_explored"] == 0
    assert [item["choice"] for item in report["choice_errors"]] == ["Left", "Right"]
    assert report["choice_errors"][0]["error"] == "ambiguous choice"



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

        def list_menu_choices(self):
            if self.chosen:
                return []
            return [{"index": 3, "text": "Repeat"}, {"index": 4, "text": "Repeat"}]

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
