"""Web player theming: story colours per theme, corrupted-span markup, the Theme setting and P key.

web/app.js needs a browser, so these tests cut the real functions out of the file and
run them in Node with a pretend page, the same way tests/test_web_reader_time_estimate.py does.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from scripts import build_tokens as bt

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "web" / "app.js").read_text(encoding="utf-8")


def _run(script: str):
    result = subprocess.run(
        ["node", "--input-type=module"], input=script.encode(),
        capture_output=True, cwd=ROOT, timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout.decode().strip())


def _between(start: str, end: str) -> str:
    begin = APP.index(start)
    return APP[begin:APP.index(end, begin) + len(end)]


def _function(name: str) -> str:
    return _between(f"function {name}(", "\n}\n")


# --- Every CSS var app.js writes inline must exist in every theme -------------------

def test_app_js_uses_only_cm_vars_every_theme_defines() -> None:
    tokens = bt.load()
    used = set(re.findall(r"var\((--[a-z0-9-]+)", APP))
    assert all(v.startswith("--cm-") for v in used), sorted(v for v in used if not v.startswith("--cm-"))
    for theme in tokens["themes"]:
        missing = used - set(bt.css_var_names(tokens, theme))
        assert not missing, f"{theme}.css does not define {sorted(missing)}"


# --- Story colours ------------------------------------------------------------------

def _resolve(theme: str, names: list) -> list:
    return _run("\n".join([
        f"var document = {{ documentElement: {{ dataset: {{ theme: {json.dumps(theme)} }} }} }};",
        _between("var COLOR_MAP = {", "\n};"),
        _function("_hexLuminance"),
        _function("resolveColor"),
        f"console.log(JSON.stringify({json.dumps(names)}.map(resolveColor)));",
    ]))


def test_story_colour_names_map_to_story_tokens() -> None:
    assert _resolve("terminal", ["cyan", "bright_red", "dim", None, "nonsense"]) == [
        "var(--cm-story-cyan)", "var(--cm-story-bright-red)", "var(--cm-story-dim)",
        "var(--cm-choice-num)", "var(--cm-choice-num)",
    ]


def test_hex_story_colour_passes_through_outside_crt() -> None:
    assert _resolve("terminal", ["#ffaa00"]) == ["#ffaa00"]


def test_hex_story_colour_is_quantized_to_phosphor_levels_in_crt() -> None:
    assert _resolve("crt", ["#ffffff", "#000080", "#808080", "#fa0", "not-hex"]) == [
        # #fa0 has luminance 0.50, so it lands on normal, not hot.
        "var(--cm-color-fg-strong)", "var(--cm-color-fg-dim)", "var(--cm-color-fg)",
        "var(--cm-color-fg)", "var(--cm-choice-num)",
    ]


def test_crt_story_tokens_quantize_hues_to_normal_and_bright_to_hot() -> None:
    comp = bt.load()["themes"]["crt"]["component"]
    for hue in ("cyan", "green", "red", "yellow", "magenta", "blue"):
        assert comp[f"story-{hue}"] == "{color.fg}", hue
        assert comp[f"story-bright-{hue}"] == "{color.fg-strong}", hue
    assert comp["story-white"] == comp["story-bright-white"] == "{color.fg-strong}"
    assert comp["story-dim"] == "{color.fg-dim}"
    assert comp["inset-glyph-display"] == "none"


# --- Corrupted spans ----------------------------------------------------------------

def _assemble(segments: list, enabled: bool = True) -> str:
    return _run("\n".join([
        "import { corruptionCount } from './web/engine.js';",
        _function("escapeHtml"),
        _between("var _CHARSET_MAP = {", "\n};"),
        _between("var _PUNCT = ", ";\n"),
        _function("_lcgSelect"), _function("_effectiveMode"), _function("_effectiveIntensity"),
        _function("_corruptString"), _function("_assembleHtml"),
        f"var cfg = {{ corruption: {{ enabled: {json.dumps(enabled)}, charset: 'blocks', intensity: 1.0, mode: 'consistent' }} }};",
        f"console.log(JSON.stringify(_assembleHtml({json.dumps(segments)}, cfg)));",
    ]))


def test_corrupted_span_is_wrapped_and_text_escaped() -> None:
    html = _assemble(["<b>a</b> ", {"text": "secret", "seed": 3}, "{pause}!"])
    assert html.startswith("&lt;b&gt;a&lt;/b&gt; <span class=\"cm-corrupt\">")
    assert html.endswith("</span>!")
    inner = re.search(r'<span class="cm-corrupt">(.*?)</span>', html).group(1)
    assert len(inner) == len("secret") and inner != "secret"


def test_resolving_or_disabled_spans_are_not_wrapped() -> None:
    assert _assemble([{"text": "x<y", "seed": 1, "resolve_style": "decay"}]) == "x&lt;y"
    assert _assemble([{"text": "plain", "seed": 1}], enabled=False) == "plain"


_FAKE_DOM = """
function el(tag) {
  return { tag: tag, className: '', children: [],
    set textContent(v) { this.children = v ? [{ text: v }] : []; this._t = v; },
    get textContent() { return this.children.map(function(c) { return c.text != null ? c.text : c.textContent; }).join(''); },
    appendChild(c) { this.children.push(c); } };
}
globalThis.document = { createTextNode: function(t) { return { text: t }; }, createElement: el };
function shape(e) { return e.children.map(function(c) { return c.className ? ['span', c.className, c.textContent] : ['text', c.text]; }); }
"""


@pytest.mark.parametrize("ranges, expected", [
    ([], [["text", "abcdef"]]),
    ([{"start": 2, "len": 2}], [["text", "ab"], ["span", "cm-corrupt", "cd"], ["text", "ef"]]),
    ([{"start": 0, "len": 1}, {"start": 4, "len": 9}], [["span", "cm-corrupt", "a"], ["text", "bcd"], ["span", "cm-corrupt", "ef"]]),
    ([{"start": 9, "len": 3}], [["text", "abcdef"]]),
])
def test_paint_corrupt_wraps_ranges_with_dom_nodes(ranges: list, expected: list) -> None:
    out = _run("\n".join([
        "import { paintCorrupt } from './web/typewriter.js';",
        _FAKE_DOM,
        "var e = el('div');",
        f"paintCorrupt(e, 'abcdef', {json.dumps(ranges)});",
        "console.log(JSON.stringify(shape(e)));",
    ]))
    assert out == expected


def test_typewriter_writes_prose_only_through_paint_corrupt() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    # Only the two "start empty" resets may touch textContent directly.
    assert len(re.findall(r"element\.textContent\s*=(?!=)", tw)) == 2
    assert not re.search(r"\.innerHTML\b", tw)


# --- Theme setting and P key --------------------------------------------------------

def _theme_calls(script: str, saved: str = "auto"):
    return _run("\n".join([
        "var calls = [];",
        "function applyTheme(t, p) { calls.push(p ? t + ':' + p : t); }",
        f"function loadTypewriterSettings() {{ return {{ theme: {json.dumps(saved)} }}; }}",
        "var currentScreen = 'library', currentFolder = null;",
        "function renderPicker() {} function renderFolder() {}",
        _between("var sessionTheme = null;", "\n"),
        _between("var P_CYCLE = ", ";\n"),
        _function("baseTheme"), _function("useReaderTheme"),
        _function("cycleSessionTheme"), _function("themeLabel"),
        script,
    ]))


def test_auto_theme_is_crt_amber_and_reader_wins_when_on() -> None:
    assert _theme_calls("useReaderTheme(false); useReaderTheme(true); console.log(JSON.stringify(calls));") == [
        "crt:amber", "reader",
    ]


def test_saved_terminal_theme_is_used() -> None:
    assert _theme_calls("useReaderTheme(false); console.log(JSON.stringify(calls));", saved="terminal") == ["terminal"]


def test_p_key_cycles_amber_green_white_terminal_for_the_session() -> None:
    out = _theme_calls(
        "var seen = []; for (var i = 0; i < 5; i++) { cycleSessionTheme(); seen.push(themeLabel()); }"
        "console.log(JSON.stringify(seen));"
    )
    assert out == ["GREEN", "WHITE", "OFF", "AMBER", "GREEN"]


def test_unknown_saved_theme_falls_back_to_auto() -> None:
    out = _run("\n".join([
        "globalThis.localStorage = { getItem: function() { return JSON.stringify({ theme: 'neon' }); } };",
        "const { loadTypewriterSettings, THEME_SETTINGS } = await import('./web/typewriter.js');",
        "console.log(JSON.stringify([loadTypewriterSettings().theme, THEME_SETTINGS]));",
    ]))
    assert out == ["auto", ["auto", "terminal", "crt-amber", "crt-green", "crt-white"]]


def test_library_p_key_and_footer_hint_are_wired() -> None:
    assert "if (input === 'p') { cycleSessionTheme(); return; }" in APP
    assert "P · Phosphor" in APP


def test_every_saga_home_state_has_a_marker_colour_rule() -> None:
    states = re.findall(r"(\w+|'new'):", _between("var HOME_MARKERS = {", "};"))
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    for state in (s.strip("'") for s in states):
        assert re.search(rf"\.saga-marker-{state}\s*\{{\s*color: var\(--cm-saga-marker-", css), state


def test_terminal_text_with_corruption_goes_through_assemble_html() -> None:
    # Escaping _assembleText output drops the cm-corrupt wrapper, so CRT cannot draw its bar.
    # Only reader paths, which strip corruption on purpose, may do that.
    for line in APP.splitlines():
        if "escapeHtml(_assembleText(" in line:
            assert "clean" in line or "enabled: false" in line, line.strip()
    assert "{ html: _assembleHtml(it.text, cfg) }" in _function("renderTerminalLines")
