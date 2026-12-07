"""A story's choice colour is a colour. It is never read as Rich markup or as a style.

`color` on a choice and `choice_number_color` on a node used to be pasted into the markup
around the choice number. A stray closing tag in the value crashed the game at that node,
and `link` (with brackets or without) put a hidden terminal hyperlink on the choice line.
"""
import json
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from src.display import Display
from src.story import Choice, StoryLoader, StoryValidationError

ROOT = Path(__file__).resolve().parents[1]

# One of each kind of trouble: tags, a closing tag with nothing open, a link without
# brackets, style words, a second colour, spaces inside rgb(), short hex, "=", a bare URL.
_REJECTED = [
    "red]x[link=https://example.com",
    "red][/",
    "red link https://example.invalid",
    "bold red",
    "italic red",
    "red on blue",
    "dim bold red",
    "rgb(255, 0, 0)",
    "#fa0",
    "red=1",
    "https://example.com",
]

# Still fine: a name in any case, "default", #rrggbb, color(N) and rgb(R,G,B), each one
# optionally after "dim". Names Rich does not know still load, the same as before.
_EXTRA_ACCEPTED = [
    "#ffaa00",
    "#FFAA00",
    "Bright_Red",
    "default",
    "color(9)",
    "rgb(255,170,0)",
    "DIM White",
    "dim #ffaa00",
    "notacolor",
    "color(300)",
]


def _shipped_colors() -> list[str]:
    """Every choice `color` and node `choice_number_color` in the stories we ship."""
    found = set()
    for path in sorted((ROOT / "stories").rglob("*.json")) + [ROOT / "examplestory.json"]:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        for node in data["nodes"].values():
            if "choice_number_color" in node:
                found.add(node["choice_number_color"])
            for choice in node["choices"]:
                if "color" in choice:
                    found.add(choice["color"])
    return sorted(found)


def _load(tmp_path: Path, story: dict):
    path = tmp_path / "colour_story.json"
    path.write_text(json.dumps(story), encoding="utf-8")
    return StoryLoader.load(path)


def _console() -> Console:
    return Console(file=StringIO(), width=100, force_terminal=True, color_system="truecolor", legacy_windows=False)


def _shown(choice_color: str | None = None, node_color: str | None = None) -> str:
    """What show_choices prints for one choice, escape codes and all."""
    d = Display()
    d._cfg.setdefault("typewriter", {})["enabled"] = False
    d.console = _console()
    d.show_choices([Choice(label="Wait 5 minutes", next="x", color=choice_color)], choice_number_color=node_color)
    return d.console.file.getvalue()


def _as_main_printed_it(color: str) -> str:
    """The same choice, built the way main built it: colour inside the markup.

    Only safe for real colours, which is the point of the whole file.
    """
    con = _console()
    con.print()
    con.print(f"  [bold {color}]1.[/bold {color}] Wait 5 minutes")
    con.print()
    return con.file.getvalue()


@pytest.mark.parametrize("where", ["choice", "node"])
@pytest.mark.parametrize("value", _REJECTED)
def test_a_color_that_is_not_one_color_is_rejected_at_load(tmp_path, sample_story_dict, value, where):
    if where == "choice":
        sample_story_dict["nodes"]["start"]["choices"][0]["color"] = value
        field = "color"
    else:
        sample_story_dict["nodes"]["start"]["choice_number_color"] = value
        field = "choice_number_color"
    with pytest.raises(StoryValidationError, match=f"field '{field}' must be one color"):
        _load(tmp_path, sample_story_dict)


@pytest.mark.parametrize("value", _shipped_colors() + _EXTRA_ACCEPTED)
def test_one_color_loads_and_prints_exactly_as_before(tmp_path, sample_story_dict, value):
    """Every colour a shipped story uses, plus the other forms, byte for byte as on main."""
    sample_story_dict["nodes"]["start"]["choice_number_color"] = value
    sample_story_dict["nodes"]["start"]["choices"][0]["color"] = value
    node = _load(tmp_path, sample_story_dict).get_node("start")
    assert node.choice_number_color == value
    assert node.choices[0].color == value
    assert _shown(choice_color=value) == _as_main_printed_it(value)
    assert _shown(node_color=value) == _as_main_printed_it(value)


@pytest.mark.parametrize("where", ["choice", "node"])
@pytest.mark.parametrize(
    "value", ["red][/", "red]x[link=https://example.com", "red link https://example.invalid", "conceal"]
)
def test_show_choices_never_reads_a_color_as_markup_or_style(value, where):
    """Straight to the screen code, past the loader. The number goes out without a colour,
    exactly like it always did for a colour name Rich does not know."""
    shown = _shown(**{f"{where}_color": value})
    assert "\x1b]8;" not in shown  # no terminal hyperlink anywhere
    assert shown == _shown(**{f"{where}_color": "notacolor"})
