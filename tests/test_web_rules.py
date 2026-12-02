"""
Rule lines in the terminal DOM (web/rule.js + web/style.css).

Guards the phone-width overflow fix: rules are built as three spans (left dashes, label,
right dashes) inside a clipping flex row, so they shrink to the #app column on narrow
screens while keeping the label centred and rendering identically to the plain string when
they fit. The markup is tested through Node; the CSS contract and the app.js wiring are
checked statically.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
RULE_SELECTORS = (".terminal-rule", ".terminal-panel-title", ".terminal-separator", ".terminal-ending-label")


def _run(script: str) -> str:
    """Execute an ES-module snippet via Node stdin and return stdout."""
    result = subprocess.run(
        ["node", "--input-type=module"],
        input=script.encode(),
        capture_output=True,
        cwd=ROOT,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()


def _rule(text: str, width: int) -> dict:
    """Return makeRule's string and ruleHtml's markup for (text, width)."""
    script = f"""
import {{ makeRule, ruleHtml }} from './web/rule.js';
console.log(JSON.stringify({{ plain: makeRule({json.dumps(text)}, {width}), html: ruleHtml({json.dumps(text)}, {width}) }}));
"""
    return json.loads(_run(script))


def _spans(html: str) -> list[tuple[str, str]]:
    """(class, text) for each top-level span, with HTML entities decoded."""
    out = re.findall(r'<span class="([^"]+)">([^<]*)</span>', html)
    decode = lambda s: (s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
                        .replace("&#039;", "'").replace("&amp;", "&"))
    assert "".join(f'<span class="{c}">{t}</span>' for c, t in out) == html, "unexpected markup shape"
    return [(c, decode(t)) for c, t in out]


# ---------------------------------------------------------------------------
# ruleHtml markup
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,width", [
    ("Settings", 74), ("Select a Story", 74), ("A", 70), ("odd", 71), ("", 74), ("", 70),
    ("Settings – Typewriter Speed", 74), ("x" * 68, 70), ("x" * 69, 70), ("x" * 90, 70),
])
def test_rule_html_text_matches_plain_rule(text: str, width: int) -> None:
    """Concatenated span text is exactly makeRule's string, so a fitting rule renders unchanged."""
    r = _rule(text, width)
    assert "".join(t for _, t in _spans(r["html"])) == r["plain"]


def test_labelled_rule_is_dash_label_dash() -> None:
    spans = _spans(_rule("Settings", 74)["html"])
    assert [c for c, _ in spans] == ["rule-dash rule-dash-l", "rule-label", "rule-dash rule-dash-r"]
    left, right = len(spans[0][1]), len(spans[2][1])
    assert set(spans[0][1]) == set(spans[2][1]) == {"─"}
    # Centred: the sides differ by at most one dash, so proportional shrink keeps the label centred.
    assert right - left in (0, 1)
    assert spans[1][1] == " Settings "


def test_empty_rule_is_one_clipping_dash_span() -> None:
    spans = _spans(_rule("", 70)["html"])
    assert spans == [("rule-dash rule-dash-r", "─" * 70)]


def test_label_wider_than_rule_has_no_dashes() -> None:
    spans = _spans(_rule("x" * 90, 70)["html"])
    assert [c for c, _ in spans] == ["rule-label"]


def test_rule_label_is_escaped() -> None:
    html = _rule('<b>"Tom & Jerry\'s"</b>', 74)["html"]
    assert "<b>" not in html
    assert "&lt;b&gt;&quot;Tom &amp; Jerry&#039;s&quot;&lt;/b&gt;" in html


# ---------------------------------------------------------------------------
# CSS contract
# ---------------------------------------------------------------------------

def _css() -> str:
    return (WEB / "style.css").read_text(encoding="utf-8")


def _block(css: str, selector: str) -> str:
    """Declarations of the first rule whose selector list is exactly `selector` (single-line form ok)."""
    m = re.search(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, f"no CSS rule for {selector!r}"
    return m.group(1)


def test_rule_elements_are_clipping_flex_rows() -> None:
    css = _css()
    m = re.search(r"(?m)^" + r",\s*".join(re.escape(s) for s in RULE_SELECTORS) + r"\s*\{([^}]*)\}", css)
    assert m, "the four rule classes must share one rule block"
    body = m.group(1)
    assert "display: flex" in body
    assert "white-space: pre" in body
    assert "overflow-x: clip" in body


def test_no_later_rule_resets_rule_display_or_whitespace() -> None:
    """A later `display: block` or `white-space` on a rule class would undo the flex row."""
    shared = re.compile(r",\s*".join(re.escape(s) for s in RULE_SELECTORS) + r"\s*\{[^}]*\}")
    css = shared.sub("", _css(), count=1)
    for sel in RULE_SELECTORS:
        for m in re.finditer(r"(?m)^" + re.escape(sel) + r"(?:\.[\w-]+)?\s*\{([^}]*)\}", css):
            assert "display:" not in m.group(1), f"{sel} redeclares display"
            assert "white-space:" not in m.group(1), f"{sel} redeclares white-space"


def test_dash_and_label_shrink_rules() -> None:
    css = _css()
    dash = _block(css, ".rule-dash")
    assert "flex: 0 1 auto" in dash and "min-width: 0" in dash and "overflow-x: clip" in dash
    assert "direction: rtl" in _block(css, ".rule-dash-l")
    label = _block(css, ".rule-label")
    assert "flex: 0 0 auto" in label and "max-width: 100%" in label


# ---------------------------------------------------------------------------
# app.js wiring
# ---------------------------------------------------------------------------

def test_app_builds_rules_only_through_rule_html() -> None:
    app = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'import { ruleHtml } from "./rule.js";' in app
    assert "makeRule(" not in app, "use ruleHtml so the rule can shrink"
    assert not re.search(r"['\"](?:─|\\u2500)['\"]\.repeat\(", app), "raw dash strings bypass the clipping markup"
    for cls in ("terminal-rule", "terminal-panel-title", "terminal-separator", "terminal-ending-label"):
        for m in re.finditer(r'class="' + cls + r'[^"]*">\'\s*\+\s*([^\n]*)', app):
            assert "ruleHtml(" in m.group(1), f"{cls} content not built by ruleHtml: {m.group(0)[:100]}"
