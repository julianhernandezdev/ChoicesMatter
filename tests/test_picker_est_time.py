"""A story's est_time is shown on the story picker as plain text, never read as Rich markup.

The picker escaped every story value on the page except the time estimate. An est_time with
a closing tag that has nothing to close ("[/]", "[/bold]") raised MarkupError while the page
was drawn. Nothing caught it, so the game quit before the first prompt, on every launch while
the file sat on the first page. Tags that did match were obeyed instead: they restyled the
line, ate words, or hid a link in it.
"""
import json
import re
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from rich.console import Console

import main as main_module
from src.display import Display


def _picker_row(est_time: str, **console_args) -> str:
    """Draw one ordinary story row on a real Display and return everything it printed."""
    d = Display()
    buf = StringIO()
    d.console = Console(file=buf, width=100, **console_args)
    d.show_story_picker([{
        "index": 1, "type": "story", "label": "Night Shift", "error": False,
        "author": "Tester", "version": "1.0", "node_count": 3, "ending_count": 2,
        "endings_found": 0, "est_time": est_time,
    }])
    return buf.getvalue()


def _launch(tmp_path: Path, est_time: str | None) -> tuple[str, int]:
    """Start the real game on a stories folder holding one story, and quit at the first prompt.

    Returns what was printed and how many times the game asked the player for something.
    """
    stories = tmp_path / "stories"
    saves = tmp_path / "saves"
    stories.mkdir()
    saves.mkdir()
    meta = {"id": "night_shift", "title": "Night Shift", "version": "1.0", "author": "Tester", "start_node": "start"}
    if est_time is not None:
        meta["est_time"] = est_time
    nodes = {
        "start": {"text": "The phone rings.", "choices": [{"label": "Answer it", "next": "end"}]},
        "end": {"text": "Wrong number.", "choices": [], "is_ending": True},
    }
    (stories / "0.json").write_text(json.dumps({"meta": meta, "nodes": nodes}), encoding="utf-8")

    d = Display()
    buf = StringIO()
    d.console = Console(file=buf, width=100, force_terminal=False)
    with patch.object(sys, "argv", ["main.py"]), \
         patch.object(main_module, "STORIES_DIR", stories), \
         patch.object(main_module, "SAVES_DIR", saves), \
         patch("main.Display", return_value=d), \
         patch("builtins.input", return_value="q") as typed:
        main_module.main()
    return buf.getvalue(), typed.call_count


# A closing tag with nothing to close used to raise MarkupError and take the whole game down.

@pytest.mark.parametrize("est_time", ["[/]", "[/bold]", "20 min[/i]"])
def test_stray_closing_tag_no_longer_crashes_the_picker(est_time):
    out = _picker_row(est_time, force_terminal=False)
    assert f"      3 nodes · 0/2 endings · {est_time}" in out.splitlines()


@pytest.mark.parametrize("est_time", ["[/]", "20 min[/i]"])
def test_game_reaches_the_first_prompt_with_a_stray_closing_tag(tmp_path, est_time):
    out, prompts = _launch(tmp_path, est_time)
    assert prompts == 1  # the picker was drawn and asked what to play; "q" then quit
    assert f"      2 nodes · 0/? endings · {est_time}" in out.splitlines()


# Tags that did parse used to be obeyed: a hidden link, a restyled line, words that vanished.
# A trailing backslash used to swallow the closing [/dim] and print it instead.

@pytest.mark.parametrize("est_time", ["[link=https://example.com]x", "[bold red]10 min", "10 min [approx]", "20 min\\"])
def test_est_time_shows_exactly_as_written(est_time):
    out = _picker_row(est_time, force_terminal=False)
    assert f"      3 nodes · 0/2 endings · {est_time}" in out.splitlines()


def test_link_in_est_time_does_not_become_a_real_link():
    # On a real terminal Rich writes a link as an OSC 8 escape: clickable, address hidden.
    out = _picker_row(
        "[link=https://example.com]x", force_terminal=True, color_system="standard", legacy_windows=False
    )
    assert out.count("\x1b]8;") == 0  # counted, so a failure does not dump raw escapes


# Ordinary estimates, the author's own and the computed one, must look exactly as before.

@pytest.mark.parametrize("est_time", ["~10 min", "15–25 min", "About an hour"])
def test_ordinary_est_time_is_unchanged(est_time):
    out = _picker_row(est_time, force_terminal=False)
    assert f"      3 nodes · 0/2 endings · {est_time}" in out.splitlines()
    assert "\\" not in out  # escaping must be invisible when there is nothing to escape


def test_computed_est_time_is_unchanged(tmp_path):
    out, prompts = _launch(tmp_path, None)
    assert prompts == 1
    assert re.search(r"^      2 nodes · 0/\? endings · ~\d+ min$", out, re.MULTILINE)
    assert "\\" not in out
