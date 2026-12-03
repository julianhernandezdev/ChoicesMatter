"""Strict checks: duplicate keys, wrong-typed enum fields, unknown keys, unprovided flags."""
import copy
import json
from pathlib import Path

import pytest

from scripts.validate_story import main, validate_file
from src.story import StoryLoader, StoryValidationError


def _story() -> dict:
    return {
        "meta": {"id": "strict", "title": "T", "version": "1", "author": "A", "start_node": "a"},
        "nodes": {
            "a": {"text": "A", "choices": [{"label": "go", "next": "end"}]},
            "end": {"text": "E", "choices": [], "is_ending": True},
        },
    }


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "strict.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "find, replace, key",
    [
        ('"nodes": {', '"nodes": {"end": {"text": "x", "choices": []}, ', "end"),
        ('"title": "T"', '"title": "T", "title": "U"', "title"),
        ('"label": "go"', '"label": "go", "label": "stop"', "label"),
    ],
)
def test_duplicate_key_is_rejected(tmp_path: Path, find: str, replace: str, key: str) -> None:
    path = tmp_path / "dup.json"
    path.write_text(json.dumps(_story()).replace(find, replace, 1), encoding="utf-8")
    with pytest.raises(StoryValidationError, match=f"duplicate key '{key}'"):
        StoryLoader.load(path)


@pytest.mark.parametrize("bad", [["good"], {"a": 1}])
@pytest.mark.parametrize("where", ["ending_type", "overlay", "inset", "mode", "resolve_style"])
def test_wrong_typed_enum_is_a_validation_error(tmp_path: Path, where: str, bad: object) -> None:
    data = _story()
    node = data["nodes"]["end"]
    if where == "ending_type":
        node["ending_type"] = bad
    elif where in ("overlay", "inset"):
        node[where + "s"] = [{"text": "t", "position": bad}]
    else:
        node["corruption"] = {where: bad}
    with pytest.raises(StoryValidationError):
        StoryLoader.load(_write(tmp_path, data))


@pytest.mark.parametrize(
    "path_to_object, key, suggestion",
    [
        ((), "node", "nodes"),
        (("meta",), "name_promt", "name_prompt"),
        (("nodes", "a"), "scen", "scene"),
        (("nodes", "a", "choices", 0), "require", "requires"),
        (("nodes", "a", "insets", 0), "styel", "style"),
        (("nodes", "a", "overlays", 0), "postion", "position"),
    ],
)
def test_unknown_key_warns_with_suggestion(
    tmp_path: Path, path_to_object: tuple, key: str, suggestion: str
) -> None:
    data = _story()
    data["nodes"]["a"]["insets"] = [{"text": "i"}]
    data["nodes"]["a"]["overlays"] = [{"text": "o"}]
    target = data
    for step in path_to_object:
        target = target[step]
    target[key] = "x"
    warnings, errors = validate_file(_write(tmp_path, data))
    assert errors == []
    assert len(warnings) == 1
    assert f"unknown key '{key}'" in warnings[0]
    assert f"did you mean '{suggestion}'?" in warnings[0]


def test_unknown_key_without_a_near_match_has_no_suggestion(tmp_path: Path) -> None:
    data = _story()
    data["meta"]["zzzzzz"] = 1
    warnings, _ = validate_file(_write(tmp_path, data))
    assert len(warnings) == 1
    assert "did you mean" not in warnings[0]


def test_unknown_key_warning_does_not_fail_the_run(tmp_path: Path) -> None:
    data = _story()
    data["meta"]["zzzzzz"] = 1
    assert main([str(_write(tmp_path, data))]) == 0


@pytest.mark.parametrize("use", ["requires", "inline"])
def test_flag_nothing_sets_is_warned(tmp_path: Path, use: str) -> None:
    data = _story()
    data["nodes"]["a"]["choices"][0]["sets"] = {"has_key": True}
    if use == "requires":
        data["nodes"]["a"]["choices"].append({"label": "door", "next": "end", "requires": {"has_kye": True}})
    else:
        data["nodes"]["end"]["text"] = "{has_kye?open|shut}"
    warnings, errors = validate_file(_write(tmp_path, data))
    assert errors == []
    assert len(warnings) == 1
    assert "'has_kye'" in warnings[0]
    assert "nothing sets it" in warnings[0]


@pytest.mark.parametrize(
    "requires",
    [{"has_key": True}, {"player_name": "Ada"}, {"visited_end": True}, {"ghost": False}, {"ghost": 0}],
)
def test_satisfiable_flags_are_not_warned(tmp_path: Path, requires: dict) -> None:
    data = _story()
    data["nodes"]["a"]["choices"][0]["sets"] = {"has_key": True}
    data["nodes"]["a"]["choices"].append({"label": "door", "next": "end", "requires": requires})
    assert validate_file(_write(tmp_path, data)) == ([], [])


@pytest.mark.parametrize("auto", [True, False])
def test_visited_flag_naming_no_node_is_warned(tmp_path: Path, auto: bool) -> None:
    data = _story()
    data["meta"]["auto_visited_flags"] = auto
    data["nodes"]["a"]["choices"][0]["requires"] = {"visited_ned": True}
    warnings, _ = validate_file(_write(tmp_path, data))
    assert len(warnings) == 1
    assert "'visited_ned'" in warnings[0]


def test_saga_chapter_flags_are_left_to_saga_checks(tmp_path: Path) -> None:
    data = copy.deepcopy(_story())
    data["meta"]["saga_id"] = "s"
    data["nodes"]["a"]["choices"][0]["requires"] = {"from_parent": True}
    assert validate_file(_write(tmp_path, data)) == ([], [])


@pytest.mark.parametrize(
    "path", sorted((Path(__file__).parent.parent / "stories").rglob("*.json")), ids=lambda p: p.stem
)
def test_shipped_stories_have_no_warnings_or_errors(path: Path) -> None:
    assert validate_file(path) == ([], [])
