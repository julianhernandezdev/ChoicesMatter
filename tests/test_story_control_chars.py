"""Story files must not be able to send control codes to the player's terminal.

The terminal game prints story text through rich, which drops only a handful of control
characters. An ESC written as \\u001b in a title or in node text reached the terminal as is,
so a story could retitle the window, clear the screen or plant a link whose text lies about
its target, before the player had even picked it. StoryLoader.load now refuses a story with
a control character in any string, keys included. Tab and newline are still fine.
"""
import json
import re
from pathlib import Path

import pytest

from main import _collect_chapter_infos, _load_story_info
from scripts.validate_story import validate_file
from src.story import StoryLoader, StoryValidationError

RAW_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
BAD = "Look away\x1b[8m"


def _write(tmp_path: Path, data: dict, name: str = "crafted.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _rejection(path: Path) -> str:
    """Load a story that must be refused. Returns the message, which must name the file
    and must not carry a raw control character itself."""
    with pytest.raises(StoryValidationError) as excinfo:
        StoryLoader.load(path)
    message = str(excinfo.value)
    assert not RAW_CONTROL.search(message), f"raw control character in {message!r}"
    assert path.name in message
    return message


def test_esc_sequence_in_node_text_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    # Clear the screen and put the cursor top left, from inside the story panel.
    sample_story_dict["nodes"]["start"]["text"] = "You begin here.\x1b[2J\x1b[H"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "node 'start' field 'text'" in message
    assert "\\u001b" in message


def test_osc8_hyperlink_in_choice_label_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    # The player sees "Go forward"; the link goes somewhere else.
    sample_story_dict["nodes"]["start"]["choices"][0]["label"] = (
        "\x1b]8;;https://example.invalid/\x1b\\Go forward\x1b]8;;\x1b\\"
    )
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "node 'start' choice #1 field 'label'" in message
    assert "\\u001b" in message


def test_c1_csi_in_est_time_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    # U+009B is ESC [ in one character, for terminals that read 8-bit controls.
    sample_story_dict["meta"]["est_time"] = "10 min\x9b2J"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "meta field 'est_time'" in message
    assert "\\u009b" in message


def test_bel_in_a_field_the_loader_does_not_read_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    sample_story_dict["meta"]["notes"] = "ding\x07"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "meta field 'notes'" in message
    assert "\\u0007" in message


def test_control_character_inside_a_key_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    # Keys count too: the validator prints unknown key names back to the author.
    sample_story_dict["nodes"]["start"]["note\x1b[8m"] = "x"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "node 'start' field 'note\\u001b[8m'" in message


def test_carriage_return_in_title_is_refused(tmp_path: Path, sample_story_dict: dict) -> None:
    # rich happens to drop this one, but a story has no use for it either.
    sample_story_dict["meta"]["title"] = "Test Story\rFake Title"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "meta field 'title'" in message
    assert "\\u000d" in message


@pytest.mark.parametrize(
    "where, plant",
    [
        ("meta field 'author'", lambda s: s["meta"].update(author=BAD)),
        ("meta field 'version'", lambda s: s["meta"].update(version=BAD)),
        ("meta field 'warnings[0]'", lambda s: s["meta"].update(warnings=[BAD])),
        ("meta field 'name_prompt'", lambda s: s["meta"].update(name_prompt=BAD)),
        ("meta field 'saga_title'", lambda s: s["meta"].update(saga_id="demo", saga_title=BAD)),
        ("node 'start' field 'scene'", lambda s: s["nodes"]["start"].update(scene=BAD)),
        ("node 'start' inset #1 field 'text'", lambda s: s["nodes"]["start"].update(insets=[{"text": BAD}])),
        ("node 'ending' overlay #1 field 'text'", lambda s: s["nodes"]["ending"].update(overlays=[{"text": BAD}])),
        (
            "node 'start' choice #1 field 'sets.mood'",
            lambda s: s["nodes"]["start"]["choices"][0].update(sets={"mood": BAD}),
        ),
        ("node 'middle\\u001b[8m'", lambda s: s["nodes"].update({"middle\x1b[8m": s["nodes"].pop("middle")})),
    ],
)
def test_every_string_in_the_file_is_checked(
    tmp_path: Path, sample_story_dict: dict, where: str, plant
) -> None:
    plant(sample_story_dict)
    assert where in _rejection(_write(tmp_path, sample_story_dict))


@pytest.mark.parametrize("char", ["\x00", "\x08", "\x0b", "\x0c", "\x0d", "\x1b", "\x1f", "\x7f", "\x80", "\x9b", "\x9f"])
def test_both_ends_of_each_refused_range_are_refused(tmp_path: Path, sample_story_dict: dict, char: str) -> None:
    sample_story_dict["nodes"]["start"]["text"] = f"before{char}after"
    assert f"\\u{ord(char):04x}" in _rejection(_write(tmp_path, sample_story_dict))


@pytest.mark.parametrize("char", ["\t", "\n", " ", "~", "\xa0", "\u2014", "\U0001f642"])
def test_neighbours_of_the_refused_ranges_still_load(tmp_path: Path, sample_story_dict: dict, char: str) -> None:
    text = f"before{char}after"
    sample_story_dict["nodes"]["start"]["text"] = text
    assert StoryLoader.load(_write(tmp_path, sample_story_dict)).nodes["start"].text == text


def test_ordinary_story_text_still_loads_exactly_as_written(tmp_path: Path, sample_story_dict: dict) -> None:
    title = "Café Noir — déjà vu 🙂"
    text = "First line.\n\tAn indented second line — naïve, 日本語, 👩‍💻 and [beta] in brackets."
    label = "Go → forward 🚪"
    sample_story_dict["meta"]["title"] = title
    sample_story_dict["nodes"]["start"]["text"] = text
    sample_story_dict["nodes"]["start"]["choices"][0]["label"] = label
    path = tmp_path / "ordinary.json"
    path.write_text(json.dumps(sample_story_dict, ensure_ascii=False), encoding="utf-8")
    story = StoryLoader.load(path)
    assert (story.title, story.nodes["start"].text, story.nodes["start"].choices[0].label) == (title, text, label)


def test_duplicate_key_with_a_control_character_is_quoted_escaped(tmp_path: Path) -> None:
    # The duplicate-key check runs inside the JSON reader, before the control character
    # check, and quotes the key back. It must not hand the character to the terminal either.
    path = tmp_path / "dup.json"
    path.write_text('{"meta": {"x\\u001b[8m": 1, "x\\u001b[8m": 2}, "nodes": {}}', encoding="utf-8")
    message = _rejection(path)
    assert "duplicate key 'x\\u001b[8m'" in message


def test_control_character_is_reported_before_any_other_problem(tmp_path: Path, sample_story_dict: dict) -> None:
    """Other load errors quote story values (a choice label, a node id). Checking first
    means none of them can ever quote one of these characters."""
    choice = sample_story_dict["nodes"]["start"]["choices"][0]
    choice["label"] = BAD
    choice["next"] = "nowhere"
    message = _rejection(_write(tmp_path, sample_story_dict))
    assert "nonexistent" not in message
    assert "node 'start' choice #1 field 'label'" in message


def test_picker_lists_the_file_name_instead_of_a_crafted_title(tmp_path: Path, sample_story_dict: dict) -> None:
    sample_story_dict["meta"]["title"] = "A Quiet Story\x1b]0;Not A Game\x1b\\"
    title, story_id, *_ = _load_story_info(_write(tmp_path, sample_story_dict, "quiet.json"))
    assert (title, story_id) == ("quiet", "")


def test_validator_reports_the_character_without_printing_it(tmp_path: Path, sample_story_dict: dict) -> None:
    sample_story_dict["meta"]["note\x1b[8m"] = "x"
    warnings, errors = validate_file(_write(tmp_path, sample_story_dict))
    assert warnings == []
    assert len(errors) == 1
    assert "\\u001b" in errors[0]
    assert not RAW_CONTROL.search(errors[0])


def test_saga_chapter_with_a_control_character_is_left_out(make_chapter) -> None:
    clean = make_chapter("ch1", {"e": {"next_story": "ch2"}}, saga_title="Demo Saga")
    crafted = make_chapter("ch2", {"e": {"saga_end": True}}, chapter_label="Two\x1b[8m")
    assert [info.story_id for info in _collect_chapter_infos([clean, crafted])] == ["ch1"]
