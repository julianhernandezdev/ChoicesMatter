"""Corrupt tags parse in linear time in both engines and in the load-time check.

`{corrupt:` followed by a long run of digits, or many `{corrupt}` tags that never
close, made the tag parsers in src/corruption.py and web/engine.js retry the same
text over and over. The game, a browser tab or the Discord bot froze on that node,
and a story variable could carry the same text past load-time validation. Many
`{corrupt:` with no `}` anywhere did the same to the span check in src/story.py,
so loading the story file froze. Well-formed tags must parse, and bad ones must be
rejected, exactly as before.

The slow cases run in a child process, so a parser that hangs fails its test
instead of stalling the whole run.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.corruption import resolve_corruption
from src.engine import Engine
from src.save import SaveManager
from src.story import StoryLoader, StoryValidationError

ROOT = Path(__file__).resolve().parents[1]

# The fixed parsers take milliseconds on each case below; the old ones took from
# seconds to minutes. Generous on purpose, so a slow CI machine does not flake.
TIME_LIMIT = 3.0
# A child still running after this many seconds counts as frozen.
HANG_GUARD = 30

DIGIT_RUN = "{corrupt:" + "1234567890" * 10_000  # 100,000 digits, no closing brace
DIGIT_RUN_PY = '"{corrupt:" + "1234567890" * 10_000'
DIGIT_RUN_JS = '"{corrupt:" + "1234567890".repeat(10000)'
UNCLOSED_PY = '"{corrupt}" * 20_000'
UNCLOSED_JS = '"{corrupt}".repeat(100000)'  # V8 copes better than Python, so more tags


def _child(command: list[str], script: str | None = None) -> dict | list:
    """Run a child process and return the JSON it prints last."""
    try:
        result = subprocess.run(
            command,
            input=script.encode() if script is not None else None,
            capture_output=True,
            cwd=ROOT,
            timeout=HANG_GUARD,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"still parsing after {HANG_GUARD} s")
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout.decode().strip().splitlines()[-1])


def _node(script: str) -> dict | list:
    return _child(["node", "--input-type=module"], script)


def _span(text: str, intensity: float | None = None, mode: str | None = None,
          resolve_style: str | None = None) -> dict:
    return {"text": text, "intensity": intensity, "mode": mode, "resolve_style": resolve_style}


# Text -> what both parsers have always made of it. A dict is a corrupted span.
WELL_FORMED = [
    ("{corrupt:0.5}x{/corrupt}", [_span("x", 0.5)]),
    ("{corrupt:.5:random:decay}x{/corrupt}", [_span("x", 0.5, "random", "decay")]),
    ("a {corrupt:1:cascade}b{/corrupt} c", ["a ", _span("b", 1.0, None, "cascade"), " c"]),
    ("{corrupt}one\ntwo{/corrupt}", [_span("one\ntwo")]),
    ("{corrupt}a {corrupt}b{/corrupt} {corrupt}never closed", [_span("a {corrupt}b"), " {corrupt}never closed"]),
    ("{corrupt:5.}x{/corrupt} {corrupt:1.2.3}y{/corrupt}", ["{corrupt:5.}x{/corrupt} {corrupt:1.2.3}y{/corrupt}"]),
]


def _story_with_variable(path: Path, value: str) -> Path:
    """A choice stores `value` in a variable and the next node prints it."""
    story = {
        "meta": {"id": "var_story", "title": "Var Story", "version": "1.0", "author": "Tester", "start_node": "start"},
        "nodes": {
            "start": {"text": "A note.", "choices": [{"label": "Read it", "next": "show", "sets": {"p": value}}]},
            "show": {"text": "It says {p}.", "choices": [{"label": "Leave", "next": "end"}]},
            "end": {"text": "Done.", "choices": [], "is_ending": True, "ending_type": "good"},
        },
    }
    path.write_text(json.dumps(story), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Python engine (src/corruption.py)
# ---------------------------------------------------------------------------

_PY_PARSE = """
import json, time
from src.corruption import resolve_corruption
text = {expr}
start = time.perf_counter()
segments = resolve_corruption(text, None)
print(json.dumps({{"seconds": time.perf_counter() - start, "plain": segments == [text]}}))
"""

# Takes the choice that fills the variable, then quits on the node that prints it.
_PY_ENGINE = """
import json, sys, time
from pathlib import Path
from unittest.mock import MagicMock
from src.engine import Engine
from src.save import SaveManager
from src.story import StoryLoader

story = StoryLoader.load(Path(sys.argv[1]))
display = MagicMock()
display.prompt_choice.side_effect = [1, None]
start = time.perf_counter()
Engine(story, SaveManager(Path(sys.argv[2])), display).run()
seconds = time.perf_counter() - start
shown = display.show_node.call_args_list[-1][0][1]
print(json.dumps({"seconds": seconds, "shown": [s if isinstance(s, str) else {"span": s.text} for s in shown]}))
"""


@pytest.mark.parametrize("expr", [DIGIT_RUN_PY, UNCLOSED_PY], ids=["digit_run", "unclosed_tags"])
def test_python_unclosed_tag_text_parses_quickly_as_plain_text(expr: str) -> None:
    result = _child([sys.executable, "-c", _PY_PARSE.format(expr=expr)])
    assert result["plain"]
    assert result["seconds"] < TIME_LIMIT


def test_python_unclosed_tags_in_a_story_variable_render_quickly(tmp_path: Path, saves_dir: Path) -> None:
    """Load-time validation never sees a variable's value, only the text that prints it."""
    story = _story_with_variable(tmp_path / "var_story.json", "{corrupt}" * 20_000)
    result = _child([sys.executable, "-c", _PY_ENGINE, str(story), str(saves_dir)])
    assert result["shown"] == ["It says " + "{corrupt}" * 20_000 + "."]
    assert result["seconds"] < TIME_LIMIT


@pytest.mark.parametrize("text, expected", WELL_FORMED)
def test_python_well_formed_tags_parse_as_before(text: str, expected: list) -> None:
    segments = resolve_corruption(text, None)
    assert [s if isinstance(s, str) else _span(s.text, s.intensity, s.mode, s.resolve_style) for s in segments] == expected


def test_python_story_variable_with_a_closed_tag_still_corrupts(tmp_path: Path, saves_dir: Path) -> None:
    """Variables are still filled in before tags are parsed, as they always were."""
    story = StoryLoader.load(_story_with_variable(tmp_path / "var_story.json", "{corrupt:0.5}ghost{/corrupt}"))
    display = MagicMock()
    display.prompt_choice.side_effect = [1, None]
    Engine(story, SaveManager(saves_dir), display).run()
    shown = display.show_node.call_args_list[-1][0][1]
    assert shown[0] == "It says "
    assert (shown[1].text, shown[1].intensity) == ("ghost", 0.5)
    assert shown[2] == "."


# ---------------------------------------------------------------------------
# Load-time span check (src/story.py)
# ---------------------------------------------------------------------------

_PY_LOAD = """
import json, sys, time
from pathlib import Path
from src.story import StoryLoader

start = time.perf_counter()
story = StoryLoader.load(Path(sys.argv[1]))
seconds = time.perf_counter() - start
print(json.dumps({"seconds": seconds, "length": len(story.nodes["start"].text)}))
"""

# Text -> the error the span check raises for it on main. Each text ends with a
# "{corrupt:" after its last "}", which is the part the search now skips.
REJECTED = [
    ("{corrupt}a{corrupt}b {corrupt:", "nested {corrupt} spans are not allowed"),
    ("Hello {corrupt}world {corrupt:", "unclosed {corrupt} span"),
    ("Hello {corrupt:semi} {corrupt:",
     "unknown {corrupt} param 'semi' — use a float 0.0–1.0, 'consistent'/'random', or 'decay'/'cascade'"),
]


def test_python_story_file_with_unfinished_tags_loads_quickly(tmp_path: Path, sample_story_dict: dict) -> None:
    """The span check searched to the end of the text once per "{corrupt:" with no "}" after it."""
    text = "{corrupt:" * 20_000
    sample_story_dict["nodes"]["start"]["text"] = text
    path = tmp_path / "s.json"
    path.write_text(json.dumps(sample_story_dict), encoding="utf-8")
    result = _child([sys.executable, "-c", _PY_LOAD, str(path)])
    assert result["length"] == len(text)
    assert result["seconds"] < TIME_LIMIT


@pytest.mark.parametrize("text, message", REJECTED, ids=["nested", "unclosed", "bad_param"])
def test_python_bad_spans_are_still_rejected_with_the_same_message(text: str, message: str) -> None:
    with pytest.raises(StoryValidationError) as excinfo:
        StoryLoader._validate_corruption_spans(text, "node 'n' text", "test.json")
    assert str(excinfo.value) == f"'test.json': node 'n' text: {message}"


# ---------------------------------------------------------------------------
# JS engine (web/engine.js, also used by the Discord bot)
# ---------------------------------------------------------------------------

_JS_PARSE = """
import {{ resolveCorruption }} from './web/engine.js';
const text = {expr};
const start = performance.now();
const segments = resolveCorruption(text, null);
const seconds = (performance.now() - start) / 1000;
console.log(JSON.stringify({{ seconds, plain: segments.length === 1 && segments[0] === text }}));
"""

# The web player can seed player_name from a debug link on a cold saga-chapter start.
_JS_VIEW = """
import {{ createRun, currentView }} from './web/engine.js';
const story = {{ meta: {{ id: "s", start_node: "n" }}, nodes: {{ n: {{ text: "Welcome, {{player_name}}.", choices: [] }} }} }};
const run = createRun({{ story }}, null, {{ player_name: {expr} }});
const start = performance.now();
const text = currentView(run).node.text;
const seconds = (performance.now() - start) / 1000;
console.log(JSON.stringify({{ seconds, shown: text.map((s) => (typeof s === "string" ? s : {{ span: s.text }})) }}));
"""


@pytest.mark.parametrize("expr", [DIGIT_RUN_JS, UNCLOSED_JS], ids=["digit_run", "unclosed_tags"])
def test_js_unclosed_tag_text_parses_quickly_as_plain_text(expr: str) -> None:
    result = _node(_JS_PARSE.format(expr=expr))
    assert result["plain"]
    assert result["seconds"] < TIME_LIMIT


def test_js_player_name_with_a_long_digit_run_renders_quickly() -> None:
    result = _node(_JS_VIEW.format(expr=DIGIT_RUN_JS))
    assert result["shown"] == ["Welcome, " + DIGIT_RUN + "."]
    assert result["seconds"] < TIME_LIMIT


@pytest.mark.parametrize("text, expected", WELL_FORMED)
def test_js_well_formed_tags_parse_as_before(text: str, expected: list) -> None:
    script = f"""
import {{ resolveCorruption }} from './web/engine.js';
const segments = resolveCorruption({json.dumps(text)}, null).map((s) => (typeof s === "string" ? s
  : {{ text: s.text, intensity: s.intensity, mode: s.mode, resolve_style: s.resolve_style }}));
console.log(JSON.stringify(segments));
"""
    assert _node(script) == expected


def test_js_player_name_with_a_closed_tag_still_corrupts() -> None:
    result = _node(_JS_VIEW.format(expr=json.dumps("{corrupt:0.5}ghost{/corrupt}")))
    assert result["shown"] == ["Welcome, ", {"span": "ghost"}, "."]
