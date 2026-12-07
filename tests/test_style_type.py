"""Overlay and inset `style` must be text: anything else is a load error, not a crash mid-game."""
import json
import re
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from scripts.validate_story import validate_file
from src.display import Display
from src.story import Node, StoryLoader, StoryValidationError

_ABSENT = object()


def _story(where: str, item: dict) -> dict:
    return {
        "meta": {"id": "styled", "title": "Styled", "version": "1.0", "author": "Tester", "start_node": "start"},
        "nodes": {
            "start": {
                "text": "A long hall.",
                "choices": [{"label": "Keep walking", "next": "end"}],
                where: [item],
            },
            "end": {"text": "Outside.", "choices": [], "is_ending": True},
        },
    }


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "styled.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _show(node: Node) -> str:
    """Draw the node the way Engine.run does: story panel with insets, then overlays around the choices."""
    display = Display()
    display._cfg["typewriter"]["enabled"] = False
    display.console = Console(file=StringIO(), width=80, legacy_windows=False)
    display.show_node(
        "Styled",
        [node.text],
        [i for i in node.insets if i.position == "before"],
        [i for i in node.insets if i.position == "after"],
    )
    display.show_choices(
        node.choices,
        [o for o in node.overlays if o.position == "before"],
        [o for o in node.overlays if o.position == "after"],
    )
    return display.console.file.getvalue()


@pytest.mark.parametrize("where", ["overlays", "insets"])
@pytest.mark.parametrize(
    "bad", [["whisper"], {"color": "red"}, 5, True], ids=["list", "object", "number", "boolean"]
)
def test_style_that_is_not_text_is_a_load_error(tmp_path: Path, where: str, bad: object) -> None:
    path = _write(tmp_path, _story(where, {"text": "It follows you.", "style": bad}))
    message = f"'styled.json': node 'start' {where[:-1]} #1 field 'style' must be a string if provided"
    with pytest.raises(StoryValidationError, match=re.escape(message)):
        story = StoryLoader.load(path)
        # Only reached when the loader lets the style through. Showing the node is where
        # a list or an object style used to stop the game (TypeError: unhashable type).
        _show(story.nodes["start"])


def test_validator_reports_a_style_that_is_not_text(tmp_path: Path) -> None:
    path = _write(tmp_path, _story("overlays", {"text": "It follows you.", "style": ["whisper"]}))
    _, errors = validate_file(path)
    assert any("overlay #1 field 'style' must be a string if provided" in e for e in errors), errors


@pytest.mark.parametrize("where", ["overlays", "insets"])
@pytest.mark.parametrize(
    "style",
    [_ABSENT, None, "", "whisper", "echo", "warning", "memory", "system", "shout"],
    ids=["absent", "null", "empty", "whisper", "echo", "warning", "memory", "system", "made-up-name"],
)
def test_text_style_still_loads_and_renders(tmp_path: Path, where: str, style: object) -> None:
    item = {"text": "It follows you."}
    if style is not _ABSENT:
        item["style"] = style
    node = StoryLoader.load(_write(tmp_path, _story(where, item))).nodes["start"]
    loaded = (node.overlays if where == "overlays" else node.insets)[0]
    assert loaded.style == (None if style is _ABSENT else style)
    assert "It follows you." in _show(node)
