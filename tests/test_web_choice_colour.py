"""Web player: a story colour can colour a choice number and do nothing else.

A choice `color` or a node `choice_number_color` goes through resolveColor in
web/app.js into the style attribute of the choice number (terminal and CRT
themes). web/app.js needs a browser, so these tests cut the real functions out
of the file and run them in Node with a pretend page.
"""
from __future__ import annotations

import functools
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

DEFAULT = "var(--cm-choice-num)"

# Values a story file can put in a colour field that are not colours.
# Each one must give the default colour, in the terminal theme and in CRT.
_NOT_COLOURS = [
    '#fff"><a href=https://example.invalid style=position:fixed;inset:0>',  # a quote, then a tag
    '#fff" onclick="alert(1)',  # a quote, then an attribute
    "#fff<b>x</b>",  # markup, no quote
    "#fff;position:fixed;inset:0",  # more CSS, no quote needed
    "#ffff",  # four digits
    "#fffff",  # five digits
    "constructor",  # names every JS object answers to
    "toString",
    "__proto__",
]

# Every colour value in the shipped stories (stories/**/*.json; web/stories.json
# and the Discord bot list some of those files), then hex values and no colour.
# What each gives as (terminal, CRT). The fix changes none of them.
_STORY_COLOURS = {
    "blue": ("var(--cm-story-blue)", "var(--cm-story-blue)"),
    "bright_cyan": ("var(--cm-story-bright-cyan)", "var(--cm-story-bright-cyan)"),
    "bright_red": ("var(--cm-story-bright-red)", "var(--cm-story-bright-red)"),
    "bright_white": ("var(--cm-story-bright-white)", "var(--cm-story-bright-white)"),
    "cyan": ("var(--cm-story-cyan)", "var(--cm-story-cyan)"),
    "green": ("var(--cm-story-green)", "var(--cm-story-green)"),
    "magenta": ("var(--cm-story-magenta)", "var(--cm-story-magenta)"),
    "white": ("var(--cm-story-white)", "var(--cm-story-white)"),
    "yellow": ("var(--cm-story-yellow)", "var(--cm-story-yellow)"),
    "bright_black": (DEFAULT, DEFAULT),  # no web colour for it
    "dim white": (DEFAULT, DEFAULT),  # a rich style, not a colour name
    "#1a2b3c": ("#1a2b3c", "var(--cm-color-fg-dim)"),
    "#ABC": ("#ABC", "var(--cm-color-fg)"),
    "#ffffff": ("#ffffff", "var(--cm-color-fg-strong)"),
    "": (DEFAULT, DEFAULT),
}


def _run(script: str) -> str:
    result = subprocess.run(
        ["node", "--input-type=module"],
        input=script.encode(),
        capture_output=True,
        cwd=ROOT,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()


def _block(source: str, begin: str, end: str) -> str:
    start = source.index(begin)
    return source[start:source.index(end, start) + len(end)]


def _function(source: str, name: str) -> str:
    return _block(source, f"function {name}(", "\n}\n")


def _colour_code(app: str) -> list[str]:
    """The real COLOR_MAP, _hexLuminance and resolveColor."""
    return [
        _block(app, "var COLOR_MAP = {", "\n};\n"),
        _function(app, "_hexLuminance"),
        _function(app, "resolveColor"),
    ]


@functools.cache
def _resolved() -> dict:
    """resolveColor(value) for every value above, as (terminal, CRT)."""
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    script = "\n".join([
        "var document = { documentElement: { dataset: {} } };",
        *_colour_code(app),
        "var values = " + json.dumps(_NOT_COLOURS + list(_STORY_COLOURS)) + ";",
        # Pairs, not an object: an object key named __proto__ would vanish.
        "console.log(JSON.stringify(values.map(function(value) {",
        "  return [value, ['terminal', 'crt'].map(function(theme) {",
        "    document.documentElement.dataset.theme = theme;",
        "    return String(resolveColor(value));",
        "  })];",
        "})));",
    ])
    return {value: tuple(pair) for value, pair in json.loads(_run(script))}


def _story(choices: list[dict], **node: str) -> dict:
    return {
        "meta": {"id": "colours", "title": "Colours", "start_node": "a"},
        "nodes": {
            "a": {"text": "Pick one.", "choices": choices, **node},
            "b": {"text": "Done.", "is_ending": True, "ending_type": "good"},
        },
    }


def _choice_list(story: dict, theme: str) -> str:
    """Draw the story's first node with the real renderGame; return what is inside .terminal-choices."""
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    script = "\n".join([
        "import { createRun, currentView } from './web/engine.js';",
        "import { ruleHtml } from './web/rule.js';",
        # A pretend page: just enough for the function to draw into.
        "var app = { innerHTML: '' };",
        "var document = { documentElement: { dataset: {} } };",
        "function useReaderTheme() { document.documentElement.dataset.theme = " + json.dumps(theme) + "; }",
        "function isAccessibleMode() { return false; }",
        "function loadTypewriterSettings() { return {}; }",
        "function _assembleHtml(text) { return escapeHtml(text); }",
        "function isTypewriterOn() { return false; }",
        "function setPageTitle() {}",
        "function updatePrompt() {}",
        "var pendingInput, currentScreen;",
        "var debugMode = false;",
        "var PANEL_RULE_WIDTH = 70;",
        _function(app, "escapeHtml"),
        _function(app, "storyTitle"),
        *_colour_code(app),
        _function(app, "renderGame"),
        "var currentRun = createRun({ path: 'stories/test.json', story: " + json.dumps(story) + " });",
        "renderGame();",
        "console.log(JSON.stringify(app.innerHTML));",
    ])
    html = json.loads(_run(script))
    inside = html.split('<div class="terminal-choices">', 1)[1]
    return inside.split('</div><div class="terminal-prompt-line">', 1)[0]


def _tags(html: str) -> list[str]:
    return re.findall(r"</?[a-z]+", html)


def _number_spans(html: str) -> list[str]:
    """The opening tag of each choice number."""
    return re.findall(r'<span class="choice-num"[^>]*>', html)


_ONE_CHOICE = ["<div", "<span", "</span", "<span", "</span", "</div"]


@pytest.mark.parametrize("value", _NOT_COLOURS)
def test_a_value_that_is_not_a_colour_gives_the_default(value):
    assert _resolved()[value] == (DEFAULT, DEFAULT)


@pytest.mark.parametrize("value", list(_STORY_COLOURS))
def test_story_colours_resolve_as_before(value):
    assert _resolved()[value] == _STORY_COLOURS[value]


def test_a_crafted_choice_colour_adds_nothing_to_the_choice_list():
    story = _story([{"label": "Open it", "next": "b", "color": _NOT_COLOURS[0]}])
    html = _choice_list(story, "terminal")
    assert _tags(html) == _ONE_CHOICE, html
    assert _number_spans(html) == ['<span class="choice-num" style="color:var(--cm-choice-num)">']


def test_a_crafted_node_colour_adds_nothing_to_the_choice_list():
    story = _story([{"label": "Open it", "next": "b"}], choice_number_color=_NOT_COLOURS[1])
    html = _choice_list(story, "terminal")
    assert _tags(html) == _ONE_CHOICE, html
    assert _number_spans(html) == ['<span class="choice-num" style="color:var(--cm-choice-num)">']


@pytest.mark.parametrize("theme, styles", [
    ("terminal", ["color:var(--cm-story-bright-red)", "color:#1a2b3c", "color:var(--cm-story-green)"]),
    ("crt", ["color:var(--cm-story-bright-red)", "color:var(--cm-color-fg-dim)", "color:var(--cm-story-green)"]),
])
def test_story_colours_still_colour_the_choice_numbers(theme, styles):
    story = _story([
        {"label": "Run", "next": "b", "color": "bright_red"},
        {"label": "Hide", "next": "b", "color": "#1a2b3c"},
        {"label": "Wait", "next": "b"},  # takes the node's colour
    ], choice_number_color="green")
    html = _choice_list(story, theme)
    assert _tags(html) == _ONE_CHOICE * 3, html
    assert _number_spans(html) == [f'<span class="choice-num" style="{style}">' for style in styles]
