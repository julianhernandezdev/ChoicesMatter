"""A whole number too big for a float in a node's `corruption` field.

json.loads keeps whole numbers of any length, and float() gives up on one past about 1e308.
That has to be an ordinary out-of-range load error (StoryValidationError), so the file is one
broken story in the list, not the reason the whole game refuses to open.
"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import main as main_module
from scripts.validate_story import validate_file
from src.story import StoryLoader, StoryValidationError

HUGE = 10 ** 399  # a 1 and 399 zeros: 400 digits, far past the largest float (about 1.8e308)
RANGE_MESSAGE = "corruption intensity must be 0.0–1.0"


def _write(folder: Path, story: dict, name: str = "huge.json") -> Path:
    path = folder / name
    path.write_text(json.dumps(story), encoding="utf-8")
    return path


def _run_main(stories: Path, saves_dir: Path, picks: list) -> tuple[MagicMock, MagicMock]:
    display = MagicMock()
    display.get_page_size.return_value = 5
    display.prompt_story_select.side_effect = picks
    with patch.object(sys, "argv", ["main.py"]), \
         patch.object(main_module, "STORIES_DIR", stories), \
         patch.object(main_module, "SAVES_DIR", saves_dir), \
         patch("main.Display", return_value=display), \
         patch("main.load_settings", return_value={"player_name": "Felix"}), \
         patch("main.Engine") as engine_cls:
        main_module.main()
    return display, engine_cls


@pytest.mark.parametrize(
    "number, shown", [(HUGE, "got inf"), (-HUGE, "got -inf")], ids=["positive", "negative"]
)
def test_huge_whole_number_is_a_load_error(
    tmp_path: Path, sample_story_dict: dict, number: int, shown: str
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = number
    path = _write(tmp_path, sample_story_dict)
    with pytest.raises(StoryValidationError, match=RANGE_MESSAGE) as excinfo:
        StoryLoader.load(path)
    message = str(excinfo.value)
    assert message.startswith("'huge.json': node 'start'")
    # Reported the same way as a float literal that is too big (1e400 loads as inf).
    assert message.endswith(shown)


@pytest.mark.parametrize("number", [HUGE, -HUGE], ids=["positive", "negative"])
def test_huge_whole_number_in_the_dict_form_is_a_load_error(
    tmp_path: Path, sample_story_dict: dict, number: int
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = {"intensity": number, "mode": "random"}
    path = _write(tmp_path, sample_story_dict)
    with pytest.raises(StoryValidationError, match=RANGE_MESSAGE):
        StoryLoader.load(path)


def test_huge_number_in_a_corrupt_span_is_a_load_error(
    tmp_path: Path, sample_story_dict: dict
) -> None:
    """The other float() in story.py reads the {corrupt:N} tag. That is text, and float()
    turns a long run of digits into inf instead of failing, so the range check catches it."""
    sample_story_dict["nodes"]["start"]["text"] = f"{{corrupt:{HUGE}}}static{{/corrupt}}"
    path = _write(tmp_path, sample_story_dict)
    with pytest.raises(StoryValidationError, match=r"\{corrupt\} intensity must be 0\.0–1\.0"):
        StoryLoader.load(path)


@pytest.mark.parametrize("number", [0, 0.5, 1])
def test_ordinary_intensity_still_loads_as_a_float(
    tmp_path: Path, sample_story_dict: dict, number: float
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = number
    corruption = StoryLoader.load(_write(tmp_path, sample_story_dict)).nodes["start"].corruption
    assert corruption == number
    assert type(corruption) is float


@pytest.mark.parametrize("number", [0, 0.5, 1])
def test_ordinary_intensity_still_loads_in_the_dict_form(
    tmp_path: Path, sample_story_dict: dict, number: float
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = {"intensity": number}
    story = StoryLoader.load(_write(tmp_path, sample_story_dict))
    assert story.nodes["start"].corruption == {"intensity": number}


@pytest.mark.parametrize("number, shown", [(2, "got 2.0"), (-0.5, "got -0.5")])
def test_ordinary_out_of_range_number_keeps_its_message(
    tmp_path: Path, sample_story_dict: dict, number: float, shown: str
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = number
    with pytest.raises(StoryValidationError, match=RANGE_MESSAGE) as excinfo:
        StoryLoader.load(_write(tmp_path, sample_story_dict))
    assert str(excinfo.value).endswith(shown)


def test_game_opens_with_the_file_in_stories(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path
) -> None:
    """The whole point: the picker opens, and the bad file is an error row with the reason."""
    stories = tmp_path / "stories"
    stories.mkdir()
    sample_story_dict["nodes"]["start"]["corruption"] = HUGE
    _write(stories, sample_story_dict)

    display, engine_cls = _run_main(stories, saves_dir, [1, None])

    engine_cls.assert_not_called()
    name, message = display.show_picker_error.call_args.args
    assert name == "huge.json"
    assert RANGE_MESSAGE in message


def test_game_opens_with_the_file_in_a_folder(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path
) -> None:
    stories = tmp_path / "stories"
    (stories / "shared").mkdir(parents=True)
    sample_story_dict["nodes"]["start"]["corruption"] = HUGE
    _write(stories / "shared", sample_story_dict)

    display, _ = _run_main(stories, saves_dir, [None])

    display.show_story_picker.assert_called()


def test_validator_reports_the_number_instead_of_crashing(
    tmp_path: Path, sample_story_dict: dict
) -> None:
    sample_story_dict["nodes"]["start"]["corruption"] = HUGE
    warnings, errors = validate_file(_write(tmp_path, sample_story_dict))
    assert len(errors) == 1
    assert RANGE_MESSAGE in errors[0]
