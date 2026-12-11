"""Project scans never walk into a linked folder that leads out, Windows junctions included.

A Windows junction is not a symlink, and os.walk may enter one. These tests
mark a real folder as a link leading out through util.files.is_link and
resolves_inside, the checks walk_project makes, so they run on every
platform. walk_nofollow, which renforge_mod's own folders still use, never
enters any linked folder.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from renforge.assets import analyze_assets
from renforge.scanner import scan_project
from renforge.symbols import find_references
from renforge.translation import list_translation_strings
from renforge.util import files
from renforge.util.files import PrivatePathError

SECRET = "elsewhere_token"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    game = root / "game"
    game.mkdir(parents=True)
    (game / "script.rpy").write_text("label start:\n    $ visible = 1\n    return\n", encoding="utf-8")
    junction = game / "junction"
    junction.mkdir()
    (junction / "other.rpy").write_text(
        f'label leaked:\n    $ {SECRET} = 1\n    show {SECRET}\n', encoding="utf-8"
    )
    (junction / "picture.png").write_bytes(b"")
    tl_junction = game / "tl" / "french" / "junction"
    tl_junction.mkdir(parents=True)
    (tl_junction / "strings.rpy").write_text(
        f'translate french strings:\n    old "{SECRET}"\n    new "{SECRET}"\n', encoding="utf-8"
    )
    # The scans now walk a link that stays inside game/ (as Ren'Py does), so
    # the stand-in junction also reports that it leads out of the project.
    real, real_inside = files.is_link, files.resolves_inside
    monkeypatch.setattr(files, "is_link", lambda path: Path(path).name == "junction" or real(path))
    monkeypatch.setattr(
        files, "resolves_inside", lambda path, root: Path(path).name != "junction" and real_inside(path, root)
    )
    return root


def test_walk_nofollow_prunes_linked_folders(project: Path) -> None:
    seen = [Path(root).name for root, _dirs, _files in files.walk_nofollow(project / "game")]
    assert "junction" not in seen and "french" in seen


def test_walk_nofollow_prunes_a_folder_whose_attributes_cannot_be_read(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "unreadable").mkdir()

    real = files.is_link

    def refuse(path):
        if Path(path).name == "unreadable":
            raise PrivatePathError("PATH_UNVERIFIABLE", "cannot read attributes")
        return real(path)

    monkeypatch.setattr(files, "is_link", refuse)
    assert [dirs for _root, dirs, _files in files.walk_nofollow(tmp_path)] == [[]]


@pytest.mark.skipif(not hasattr(__import__("os"), "geteuid") or __import__("os").geteuid() == 0,
                    reason="needs POSIX permissions that root bypasses")
def test_walk_nofollow_prunes_a_folder_it_may_list_but_not_search(tmp_path: Path) -> None:
    """Read without search permission: the child's name is listed but lstat fails; the scan goes on."""
    (tmp_path / "a_readable").mkdir()
    (tmp_path / "a_readable" / "kept.rpy").write_text("", encoding="utf-8")
    listed_only = tmp_path / "listed_only"
    (listed_only / "child").mkdir(parents=True)
    listed_only.chmod(0o600)
    try:
        walked = {Path(root).name: sorted(names) for root, _dirs, names in files.walk_nofollow(tmp_path)}
    finally:
        listed_only.chmod(0o700)
    assert walked["a_readable"] == ["kept.rpy"]
    assert "child" not in walked


def _linked_game(tmp_path: Path, target: Path) -> Path:
    """A project whose game/ is a link to *target*, which holds script.rpy."""
    target.mkdir(parents=True)
    (target / "script.rpy").write_text("label start:\n    return\n", encoding="utf-8")
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    try:
        (root / "game").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")
    return root


def test_a_game_folder_linked_inside_the_project_scans_normally(tmp_path: Path) -> None:
    """resolves_inside lets a game/ link that stays in the project through; every scan must agree."""
    from renforge.ui.graph import _story_map_signature
    from renforge.ui.server import _list_script_files

    root = _linked_game(tmp_path, tmp_path / "project" / "src_game")

    assert [item["file"] for item in scan_project(str(root))["files"]] == ["game/script.rpy"]
    assert len(find_references(root, "start")["occurrences"]) == 1
    assert _list_script_files(root)["files"] == ["game/script.rpy"]
    assert [Path(entry[0]).as_posix() for entry in _story_map_signature(root)[0]] == ["game/script.rpy"]


def test_a_game_folder_linked_outside_the_project_is_refused_by_every_scan(tmp_path: Path) -> None:
    from renforge.ui.graph import _story_map_signature
    from renforge.ui.server import _list_script_files

    root = _linked_game(tmp_path, tmp_path / "outside")

    assert scan_project(str(root))["files"] == []
    assert find_references(root, "start")["occurrences"] == []
    assert _list_script_files(root)["files"] == []
    assert _story_map_signature(root)[0] == ()


def test_scan_does_not_walk_into_a_junction(project: Path) -> None:
    result = scan_project(str(project))
    assert SECRET not in json.dumps(result) and "leaked" not in json.dumps(result)
    assert [item["file"] for item in result["files"]] == ["game/script.rpy"]


def test_assets_do_not_walk_into_a_junction(project: Path) -> None:
    result = analyze_assets(project)
    assert SECRET not in json.dumps(result)
    assert not any("junction" in name for name in result["asset_files"])


def test_find_references_does_not_walk_into_a_junction(project: Path) -> None:
    assert find_references(project, SECRET)["occurrences"] == []
    assert find_references(project, "visible")["pagination"]["returned"] == 1


def test_translation_strings_do_not_walk_into_a_junction(project: Path) -> None:
    assert SECRET not in json.dumps(list_translation_strings(project, "french"))


def test_dashboard_script_list_and_story_map_do_not_walk_into_a_junction(project: Path) -> None:
    from renforge.ui.graph import _story_map_signature
    from renforge.ui.server import _list_script_files

    assert _list_script_files(project)["files"] == ["game/script.rpy"]
    entries = _story_map_signature(project)[0]
    assert not any("junction" in str(entry) for entry in entries)
