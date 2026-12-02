from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


_CLI_ONLY_STORY_DIRS: set[str] = set()

def _story_paths() -> list[str]:
    return sorted(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "stories").glob("**/*.json")
        if path.parent.parent.name not in _CLI_ONLY_STORY_DIRS
        and path.parent.name not in _CLI_ONLY_STORY_DIRS
    )


def test_web_manifest_lists_all_bundled_stories() -> None:
    manifest_path = ROOT / "web" / "stories.json"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert sorted(item["path"] for item in manifest["stories"]) == _story_paths()


def test_web_manifest_includes_saga_chapters() -> None:
    manifest = json.loads((ROOT / "web" / "stories.json").read_text(encoding="utf-8"))
    paths = {item["path"] for item in manifest["stories"]}

    assert "stories/sagas/25_census_ch1_bureau.json" in paths
    assert "stories/sagas/24_saga_ch1_the_bridge.json" in paths


def test_github_pages_entrypoint_references_web_player_assets() -> None:
    index = (ROOT / "index.html").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert '<main id="app"' in index
    assert 'web/style.css' in index
    assert 'web/app.js' in index
    assert 'assets/banner.png' in index
    assert 'Content-Security-Policy' in index
    assert 'https://julianhernandezdev.github.io/ChoicesMatter/' in readme


def test_web_player_is_static_and_persists_progress_in_browser() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    storage = (ROOT / "web" / "storage.js").read_text(encoding="utf-8")

    assert 'fetch("web/stories.json")' in app
    assert "localStorage" in storage
    assert "python" not in app.lower()
    assert "localhost" not in app.lower()


def test_css_has_terminal_palette() -> None:
    css = (ROOT / "web" / "themes" / "terminal.css").read_text(encoding="utf-8")
    for token in ("--cm-color-bg", "--cm-color-accent", "--cm-color-success", "--cm-color-caution",
                  "--cm-color-danger", "--cm-color-border", "--cm-color-fg-dim"):
        assert token in css, f"Missing CSS variable: {token}"


def test_css_has_terminal_column() -> None:
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert "76ch" in css
    assert "Consolas" in (ROOT / "web" / "themes" / "terminal.css").read_text(encoding="utf-8")


def test_rule_js_has_make_rule() -> None:
    rule = (ROOT / "web" / "rule.js").read_text(encoding="utf-8")
    assert "export function makeRule(" in rule


def test_app_js_fixes_empty_style() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'style === ""' in app


def test_app_js_has_resolve_color() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "function resolveColor(" in app


def test_app_js_has_settings_store() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "TYPEWRITER_DEFAULTS" in tw
    assert "function loadTypewriterSettings(" in tw
    assert "function saveTypewriterSettings(" in tw


def test_app_js_has_typewriter() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "function startTypewriter(" in tw
    assert "function skipTypewriter(" in tw


def test_app_js_has_keyboard_handler() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "'keydown'" in app or '"keydown"' in app


def test_app_js_has_settings_screen() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "function renderSettings(" in app
    assert "SETTINGS_ROWS" in app


def test_typewriter_js_has_pause_token_support() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "function stripPauseTokens(" in tw
    assert "pause_ms" in tw
    assert "'{pause}'" in tw or '"{pause}"' in tw


def test_typewriter_js_pause_ms_in_defaults() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "pause_ms: 500" in tw


def test_app_js_assembles_text_in_static_html() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "function _assembleText(" in app
    # Text assembly is used in multiple prose placements (corruption and pause token handling)
    assert "_assembleText(" in app


def test_app_js_has_effective_mode_helper() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "function _effectiveMode(" in app


def test_app_js_has_effective_intensity_helper() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "function _effectiveIntensity(" in app


def test_app_js_corrupt_string_uses_effective_intensity() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "_effectiveIntensity(span.intensity" in app


def test_app_js_assemble_text_bypasses_resolving_spans() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "seg.resolve_style" in app


def test_app_js_settings_mode_row_relabeled() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "label: 'Mode Default'" in app


def test_app_js_settings_intensity_row_relabeled() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "label: 'Intensity Default'" in app


def test_app_js_settings_has_intensity_multiplier_row() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "corruption.intensity_multiplier" in app
    assert "label: 'Intensity Multiplier'" in app


def test_app_js_settings_has_resolve_timing_rows() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "corruption.resolve_frames" in app
    assert "corruption.resolve_delay_ms" in app
    assert "corruption.cascade_stagger_ms" in app


def test_app_js_player_name_row_relabeled() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "label: 'Player name Default'" in app


def test_typewriter_js_defaults_include_new_keys() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "intensity_multiplier: 1.0" in tw
    assert "resolve_frames: null" in tw
    assert "resolve_delay_ms: null" in tw


def test_typewriter_js_has_resolve_decay_queue_item() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "'resolve-decay'" in tw


def test_typewriter_js_has_resolve_cascade_queue_item() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "'resolve-cascade'" in tw


def test_typewriter_js_uses_effective_intensity_resolution() -> None:
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "_twEffectiveIntensity(" in tw
    assert "_twEffectiveMode(" in tw
    assert "cascade_stagger_ms: null" in tw


def test_typewriter_js_decay_resolves_intensity_only_once() -> None:
    """The decay handler must call the raw renderer directly with an already-resolved
    intensity, not re-invoke _twCorruptString (which would re-apply intensity_multiplier
    a second time, producing a quadratic instead of linear falloff)."""
    tw = (ROOT / "web" / "typewriter.js").read_text(encoding="utf-8")
    assert "_twCorruptStringRaw(" in tw
    # The decay handler's frame computation must use the raw renderer, not _twCorruptString
    # wrapped around an already-resolved intensity value.
    decay_section = tw[tw.index("if (item.type === 'resolve-decay')"):tw.index("if (item.type === 'resolve-cascade')")]
    assert "_twCorruptStringRaw(item.span.text" in decay_section
    assert "_twCorruptString(Object.assign" not in decay_section


def test_app_js_has_saga_library_layer() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'from "./saga.js"' in app
    for name in ("menuEntryFor", "visibleLibrary", "renderSagaEntry", "renderAccessibleSagaItem", "openMenuEntry"):
        assert f"function {name}(" in app, name
    assert "data-action=\"open-saga\"" in app


def test_app_js_has_saga_home_screen() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    for name in ("renderSagaHome", "renderAccessibleSagaHome", "leaveRun", "leaveSagaHome", "startChapter"):
        assert f"function {name}(" in app, name
    assert "currentScreen === 'saga-home'" in app
    assert "more to discover" in app


def test_app_js_has_saga_replay_lifecycle() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    for name in ("replayAtRisk", "renderReplayConfirm", "renderAccessibleReplayConfirm"):
        assert f"function {name}(" in app, name
    assert "replayConfirmedPath" in app
    assert "loadHandoff(" in app
    assert "Restarting this chapter will erase your progress in" in app


def test_app_js_handles_saga_ending_kinds() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    for name in (
        "settleEnding", "renderTransition", "renderAccessibleTransition", "continueChain", "chainAgain",
    ):
        assert f"function {name}(" in app, name
    assert "endingKind(" in app and "CLOSING_LINES" in app
    assert "writeHandoff(" in app and "buildSeed(" in app
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert ".terminal-closing" in css and ".r-closing" in css


def test_app_js_has_saga_error_rows_and_screen() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    for name in ("renderErrorScreen", "renderAccessibleErrorScreen", "errorReturn"):
        assert f"function {name}(" in app, name
    assert "type: 'error'" in app
    assert "-ERROR" in app
    assert "cliOrder(" in app
    assert "currentScreen = 'error'" in app


def test_app_js_has_author_tools() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "parseAuthorParams" in app.split("\n", 5)[2]
    assert "authorTools" in app
    assert "Author tools:" in app
    assert "authorTools.seed" in app and "authorTools.debug" in app


def test_settle_ending_ignores_chain_fields_outside_sagas() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    start = app.index("function settleEnding(")
    body = app[start:app.index("\nfunction ", start + 10)]
    assert "sagaGraph.chapter(" in body


def test_slice1_review_minors() -> None:
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    start = app.index("function renderTransition(")
    assert app[start:].split("\n", 2)[1].strip() == "if (isAccessibleMode()) { renderAccessibleTransition(view); return; }"
    assert "function leaveLabel(" in app and "leaveLabel(" in app.split("function leaveLabel(", 1)[1]
    assert "function readerInsetHtml(" in app
    click = app.split("action === 'chain-continue'", 1)[1][:200]
    assert "isTwAnimating()" in click
    mobile = app.split("mobileCapture.addEventListener('keydown'", 1)[1][:300]
    assert "isTwAnimating()" in mobile
    claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    web_line = next(l for l in claude.splitlines() if l.startswith("/web "))
    assert "saga.js" in web_line
    for name in ("renderAccessibleSagaHome", "renderAccessibleReplayConfirm",
                 "renderAccessibleTransition", "renderAccessibleErrorScreen"):
        assert f"`{name}()`" in claude, name
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    assert ".r-page-hint" in css and ".saga-more" in css


def test_transition_screen_shows_one_instruction() -> None:
    """The chapter_transition terminal screen shows one 'to continue' instruction:
    the tappable chain-continue row, worded like Display.show_chapter_transition.
    The prompt line falls through to the bare '> ' cursor."""
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    start = app.index("function renderTransition(")
    body = app[start:app.index("\nfunction ", start + 10)]
    markup = "".join(l for l in body.splitlines() if not l.strip().startswith("//"))
    assert markup.count("to continue") == 1
    assert 'data-action="chain-continue"' in markup
    assert 'Press <span class="key-fwd">Enter</span> to continue</span>' in markup
    assert "any key" not in markup.lower()
    prefix = app[app.index("function promptPrefix("):app.index("function updatePrompt(")]
    assert "'transition'" not in prefix
    # Any single key or Enter still continues; reader renderer keeps its Continue button.
    assert "currentScreen === 'transition' && (key.length === 1 || keyUp === 'ENTER')" in app
    reader = app[app.index("function renderAccessibleTransition("):]
    assert 'r-continue-btn">Continue</button>' in reader.split("\nfunction ", 1)[0]
