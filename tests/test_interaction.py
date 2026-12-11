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


class _CountingText(str):
    """Text that counts the characters each search for ``}}`` scans."""

    scanned = 0

    def find(self, sub, start=0, *args):
        found = str.find(self, sub, start, *args)
        if sub == "}}":
            type(self).scanned += (found if found >= 0 else len(self)) - start
        return found


def test_stripping_tags_scans_for_escaped_braces_once_through_the_text():
    """Searching the whole rest of a long readout for ``}}`` at every tag made stripping quadratic."""
    text = _CountingText("{b}x" * 5000)
    _CountingText.scanned = 0
    assert strip_text_tags(text) == "x" * 5000
    assert _CountingText.scanned <= 2 * len(text)


def test_escaped_braces_around_and_after_tags_still_strip_alike():
    assert strip_text_tags("{b}a}}b{/b}}}c") == "a}b}c"
    assert strip_text_tags("}}{i}x{/i}}}") == "}x}"
    assert strip_text_tags("{b}}}") == "}"
    assert strip_text_tags("a{b") == "a{b"
