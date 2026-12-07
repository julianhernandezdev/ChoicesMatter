"""Story files that Python itself refuses to read.

Each of these used to stop the game before the story list appeared, on every launch,
until somebody found the file and deleted it:

- JSON nested 100,000 levels deep (json gives up with RecursionError),
- a number with 5,000 digits (Python will not turn more than 4,300 digits into an int,
  so json raises a plain ValueError),
- a folder named like a story file (opening it raises OSError).

Like a file with a typo in it, each should be one broken story in the list, and the
rest of the library should still play.
"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import main as main_module
from main import _launch_story, _load_story_info
from src.story import StoryLoader, StoryValidationError

DEPTH = 100_000
DIGITS = 5_000


def _deep_list(path: Path, story: dict) -> None:
    path.write_text("[" * DEPTH + "]" * DEPTH, encoding="utf-8")


def _deep_object(path: Path, story: dict) -> None:
    path.write_text('{"a": ' * DEPTH + "1" + "}" * DEPTH, encoding="utf-8")


def _long_number(path: Path, story: dict) -> None:
    # A good story in every other way, with one number nobody can read.
    story["nodes"]["start"]["choices"][0]["sets"] = {"coins": 0}
    path.write_text(json.dumps(story).replace('"coins": 0', '"coins": ' + "9" * DIGITS), encoding="utf-8")


def _folder(path: Path, story: dict) -> None:
    path.mkdir()


FILES = {"deep_list": _deep_list, "deep_object": _deep_object, "long_number": _long_number}
EVERYTHING = {**FILES, "folder": _folder}


def _write_good(path: Path, story: dict) -> None:
    path.write_text(json.dumps(story), encoding="utf-8")


def _play(stories: Path, saves_dir: Path, selections: list) -> tuple[MagicMock, MagicMock]:
    """Run the real main() with scripted picker answers. Returns (display, Engine class)."""
    display = MagicMock()
    display.get_page_size.return_value = 5
    display.prompt_story_select.side_effect = selections
    with patch.object(sys, "argv", ["main.py"]), \
         patch.object(main_module, "STORIES_DIR", stories), \
         patch.object(main_module, "SAVES_DIR", saves_dir), \
         patch("main.Display", return_value=display), \
         patch("main.load_settings", return_value={"player_name": "Felix"}), \
         patch("main.Engine") as engine_cls:
        engine_cls.return_value.run.return_value = None
        main_module.main()
    return display, engine_cls


def _launched(engine_cls: MagicMock) -> list[str]:
    return [c.args[0].id for c in engine_cls.call_args_list]


@pytest.mark.parametrize("make", list(EVERYTHING.values()), ids=list(EVERYTHING))
def test_loader_names_the_file_instead_of_crashing(tmp_path: Path, sample_story_dict: dict, make) -> None:
    path = tmp_path / "bad.json"
    make(path, sample_story_dict)
    with pytest.raises(StoryValidationError) as excinfo:
        StoryLoader.load(path)
    assert "bad.json" in str(excinfo.value)


@pytest.mark.parametrize("make", list(EVERYTHING.values()), ids=list(EVERYTHING))
def test_story_info_falls_back_like_any_broken_story(tmp_path: Path, sample_story_dict: dict, make) -> None:
    path = tmp_path / "bad.json"
    make(path, sample_story_dict)
    title, story_id, node_count, *_ = _load_story_info(path)
    assert (title, story_id, node_count) == ("bad", "", 0)


@pytest.mark.parametrize("make", list(EVERYTHING.values()), ids=list(EVERYTHING))
def test_launching_it_shows_the_error_and_plays_nothing(tmp_path: Path, sample_story_dict: dict, make) -> None:
    path = tmp_path / "bad.json"
    make(path, sample_story_dict)
    errors: dict[Path, str] = {}
    display = MagicMock()
    with patch("main.Engine") as engine_cls:
        assert _launch_story(path, errors, MagicMock(), MagicMock(), display) is None
    engine_cls.assert_not_called()
    name, message = display.show_picker_error.call_args.args
    assert name == "bad.json"
    assert "bad.json" in message
    assert errors[path] == message


def test_discovery_skips_folders_named_like_stories(tmp_path: Path, sample_story_dict: dict) -> None:
    stories = tmp_path / "stories"
    (stories / "horror").mkdir(parents=True)
    for d in (stories, stories / "horror"):
        _write_good(d / "good.json", sample_story_dict)
        (d / "bad.json").mkdir()
    root, folders = StoryLoader.discover_with_folders(stories)
    assert root == [stories / "good.json"]
    assert folders == {"horror": [stories / "horror" / "good.json"]}


@pytest.mark.parametrize("make", list(FILES.values()), ids=list(FILES))
def test_game_starts_and_still_plays_with_a_bad_file_in_stories(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path, make
) -> None:
    stories = tmp_path / "stories"
    stories.mkdir()
    _write_good(stories / "good.json", sample_story_dict)
    make(stories / "bad.json", sample_story_dict)
    # Pick the bad file (1), then the good story (2), then quit.
    display, engine_cls = _play(stories, saves_dir, [1, 2, None])
    assert display.show_picker_error.call_args.args[0] == "bad.json"
    rows = display.show_story_picker.call_args.args[0]
    assert [(r["label"], r["error"]) for r in rows] == [("bad", True), ("Test Story", False)]
    assert _launched(engine_cls) == ["test_story"]


def test_game_starts_with_a_folder_named_like_a_story(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path
) -> None:
    stories = tmp_path / "stories"
    stories.mkdir()
    (stories / "bad.json").mkdir()
    _write_good(stories / "good.json", sample_story_dict)
    display, engine_cls = _play(stories, saves_dir, [1, None])
    rows = display.show_story_picker.call_args_list[0].args[0]
    assert [r["label"] for r in rows] == ["Test Story"]
    assert _launched(engine_cls) == ["test_story"]


@pytest.mark.parametrize("make", list(FILES.values()), ids=list(FILES))
def test_opening_a_folder_with_a_bad_file_in_it(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path, make
) -> None:
    horror = tmp_path / "stories" / "horror"
    horror.mkdir(parents=True)
    _write_good(horror / "good.json", sample_story_dict)
    make(horror / "bad.json", sample_story_dict)
    # Open the folder (1) and pick the bad file (1). Open it again, play the good story (2). Quit.
    display, engine_cls = _play(tmp_path / "stories", saves_dir, [1, 1, 1, 2, None])
    assert display.show_picker_error.call_args.args[0] == "bad.json"
    folder_views = [
        c.args[0] for c in display.show_story_picker.call_args_list if "horror" in c.kwargs.get("title", "")
    ]
    assert [(r["label"], r["error"]) for r in folder_views[-1]] == [("bad", True), ("Test Story", False)]
    assert _launched(engine_cls) == ["test_story"]


def test_ordinary_library_is_found_and_loaded_as_before(tmp_path: Path, sample_story_dict: dict) -> None:
    stories = tmp_path / "stories"
    (stories / "horror").mkdir(parents=True)
    _write_good(stories / "a.json", sample_story_dict)
    _write_good(stories / "horror" / "b.json", sample_story_dict)
    (stories / "notes.txt").write_text("not a story", encoding="utf-8")
    root, folders = StoryLoader.discover_with_folders(stories)
    assert root == [stories / "a.json"]
    assert folders == {"horror": [stories / "horror" / "b.json"]}
    assert StoryLoader.load(root[0]).title == "Test Story"


def test_a_json_typo_keeps_its_old_message(tmp_path: Path) -> None:
    path = tmp_path / "typo.json"
    path.write_text('{"meta": ', encoding="utf-8")
    with pytest.raises(StoryValidationError, match=r"^Invalid JSON in 'typo\.json': Expecting value"):
        StoryLoader.load(path)
