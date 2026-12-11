"""Unit tests for renforge.interaction (control ids and text cleanup)."""

from renforge.interaction import assign_control_ids, strip_text_tags


def test_a_repeat_never_takes_an_id_a_named_control_holds():
    controls = assign_control_ids([
        {"screen": "hud", "role": "button", "action": "GameAction"},
        {"screen": "hud", "role": "button", "action": "GameAction"},
        {"screen": "hud", "role": "button", "widget_id": "GameAction#2"},
        {"screen": "hud", "role": "button", "action": "GameAction"},
    ])
    ids = [control["id"] for control in controls]
    assert ids == ["hud/GameAction", "hud/GameAction#2", "hud/GameAction#2#2", "hud/GameAction#3"]
    assert len(set(ids)) == len(ids)


def test_a_named_control_keeps_its_id_and_a_later_repeat_skips_it():
    controls = assign_control_ids([
        {"screen": "hud", "role": "button", "widget_id": "GameAction#2"},
        {"screen": "hud", "role": "button", "action": "GameAction"},
        {"screen": "hud", "role": "button", "action": "GameAction"},
    ])
    assert [control["id"] for control in controls] == [
        "hud/GameAction#2", "hud/GameAction", "hud/GameAction#3"]


def test_private_use_characters_in_text_are_kept():
    assert strip_text_tags(" and ") == " and "
    assert strip_text_tags("{b}x{/b}") == "x"
    assert strip_text_tags("{{b}} and }}") == "{b} and }"
