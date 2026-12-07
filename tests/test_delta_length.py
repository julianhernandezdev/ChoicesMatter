"""Delta strings in choice `sets` ("+1", "-3") are limited to 9 digits.

The engine turns a delta into a number with int(), and Python refuses to convert
a string of more than 4300 digits. Without a limit, a story with "+" and 5000
digits loaded fine, then crashed the game with a traceback the moment the player
picked that choice. The loader now rejects it, like any other malformed delta.
"""
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.engine import Engine
from src.save import SaveManager
from src.story import Story, StoryLoader, StoryValidationError


def _write_story(tmp_path: Path, story: dict, delta: str) -> Path:
    story["nodes"]["start"]["choices"][0]["sets"] = {"score": delta}
    path = tmp_path / "delta_story.json"
    path.write_text(json.dumps(story), encoding="utf-8")
    return path


def _play_first_choices(story: Story, saves_dir: Path) -> dict:
    """Play to the ending, always taking choice 1. Returns the flag state."""
    display = MagicMock()
    display.prompt_choice.return_value = 1
    display.prompt_play_again.return_value = False
    display.prompt_continue_or_new.return_value = False
    engine = Engine(story, SaveManager(saves_dir), display)
    engine.run()
    return engine._state


@pytest.mark.parametrize(
    "delta",
    ["+" + "9" * 5000, "-" + "9" * 5000, "+1234567890", "-1234567890"],
    ids=["plus_5000_digits", "minus_5000_digits", "plus_10_digits", "minus_10_digits"],
)
def test_delta_over_9_digits_is_rejected_at_load(tmp_path: Path, sample_story_dict: dict, delta: str) -> None:
    path = _write_story(tmp_path, sample_story_dict, delta)
    with pytest.raises(StoryValidationError, match="must be '\\+N' or '-N' with at most 9 digits"):
        StoryLoader.load(path)


def test_5000_digit_delta_never_reaches_the_engine(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path
) -> None:
    # Before the limit this story loaded, and picking the choice raised ValueError
    # from int() in Engine._apply_sets. Now it stops at load with a clear error.
    path = _write_story(tmp_path, sample_story_dict, "+" + "9" * 5000)
    with pytest.raises(StoryValidationError):
        _play_first_choices(StoryLoader.load(path), saves_dir)


@pytest.mark.parametrize(
    ("delta", "expected"), [("+999999999", 999999999), ("-1", -1)], ids=["plus_9_digits", "minus_1"]
)
def test_delta_of_9_digits_or_fewer_loads_and_applies(
    tmp_path: Path, sample_story_dict: dict, saves_dir: Path, delta: str, expected: int
) -> None:
    story = StoryLoader.load(_write_story(tmp_path, sample_story_dict, delta))
    assert story.nodes["start"].choices[0].sets == {"score": delta}
    assert _play_first_choices(story, saves_dir)["score"] == expected


def test_long_delta_is_quoted_short_in_the_error(tmp_path: Path, sample_story_dict: dict) -> None:
    # The error is shown in the story list, so 5,000 digits must not end up in it.
    path = _write_story(tmp_path, sample_story_dict, "+" + "9" * 5000)
    with pytest.raises(StoryValidationError) as excinfo:
        StoryLoader.load(path)
    message = str(excinfo.value)
    assert "delta string '+999999999... (5001 characters)' must be" in message
    assert len(message) < 300
