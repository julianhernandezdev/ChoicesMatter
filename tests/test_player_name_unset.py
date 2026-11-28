"""An empty saved player_name means "not chosen", so a story's name_default can apply.

Order everywhere (CLI main.py and web/engine.js):
typed name > name saved in Settings > story's meta.name_default > built-in "Felix".
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from main import _launch_story, _prompt_name_state, _resolve_player_name
from src.config import BUILTIN_PLAYER_NAME, SETTINGS_SECTIONS, load_settings
from src.display import Display
from src.gallery import GalleryManager
from src.save import SaveManager

ROOT = Path(__file__).resolve().parents[1]

# (entered, name_default, saved) -> expected. Shared by the Python and JS checks.
CASES = [
    (("Casey", "Officer", "Zara"), "Casey"),   # typed name always wins
    (("", "Officer", "Zara"), "Zara"),         # a chosen name beats the story's default
    (("", "Officer", ""), "Officer"),          # nothing chosen: the story's default
    (("", "", ""), "Felix"),                   # nothing anywhere: the built-in name
    (("", "Officer", "Felix"), "Felix"),       # a stored "Felix" is a real choice
]


def _run_js(script: str) -> str:
    result = subprocess.run(
        ["node", "--input-type=module"], input=script.encode(),
        capture_output=True, cwd=ROOT, timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()


# --- Python ---------------------------------------------------------------

@pytest.mark.parametrize("args,expected", CASES)
def test_resolve_player_name_order(args, expected):
    assert _resolve_player_name(*args) == expected


def test_default_setting_is_empty_and_builtin_is_felix(tmp_path: Path):
    assert load_settings(tmp_path / "missing.json")["player_name"] == ""
    assert BUILTIN_PLAYER_NAME == "Felix"


def test_example_settings_ship_without_a_name():
    data = json.loads((ROOT / "settings.example.json").read_text(encoding="utf-8"))
    assert data["player_name"] == ""


def test_name_prompt_hint_shows_story_default_when_nothing_chosen():
    story = SimpleNamespace(name_prompt="Who are you?", name_default="Officer")
    display = MagicMock()
    display.prompt_protagonist_name.return_value = ""
    assert _prompt_name_state(story, display, "") == {"player_name": "Officer"}
    display.prompt_protagonist_name.assert_called_once_with("Who are you?", prefill="Officer")


def test_story_without_prompt_gets_builtin_name_when_nothing_chosen(
    valid_story_path: Path, saves_dir: Path
):
    display = MagicMock()
    with patch("main.Engine") as engine_cls, patch("main.load_settings", return_value={"player_name": ""}):
        engine_cls.return_value.run.return_value = None
        _launch_story(valid_story_path, {}, SaveManager(saves_dir), GalleryManager(saves_dir), display)
    assert engine_cls.call_args.kwargs["initial_state"] == {"player_name": "Felix"}


@pytest.fixture
def display():
    d = Display()
    d.console = MagicMock()
    return d


_NAME_ROW = next(r for s in SETTINGS_SECTIONS for r in s["rows"] if r["key"] == "player_name")


@pytest.mark.parametrize("typed,expected", [("-", ""), ("", "Zara"), ("  Casey ", "Casey")])
def test_settings_name_row_dash_clears_enter_keeps(display, typed, expected):
    display.console.input = MagicMock(return_value=typed)
    draft = {"player_name": "Zara"}
    display._edit_row(draft, _NAME_ROW)
    assert draft["player_name"] == expected


def test_settings_name_row_shows_not_set(display):
    assert "not set" in display._format_row_value(_NAME_ROW, "")
    assert "Zara" in display._format_row_value(_NAME_ROW, "Zara")


# --- Web (same rules) -----------------------------------------------------

def test_web_resolve_player_name_matches_python():
    script = (
        "import { resolvePlayerName } from './web/engine.js';\n"
        f"const cases = {json.dumps([list(a) for a, _ in CASES])};\n"
        "console.log(JSON.stringify(cases.map(c => resolvePlayerName(...c))));"
    )
    assert json.loads(_run_js(script)) == [expected for _, expected in CASES]


def test_web_builtin_name_matches_python():
    script = "import { BUILTIN_PLAYER_NAME } from './web/engine.js'; console.log(BUILTIN_PLAYER_NAME);"
    assert _run_js(script) == BUILTIN_PLAYER_NAME


def test_web_commit_text_setting_dash_clears_enter_keeps():
    script = (
        "import { commitTextSetting } from './web/engine.js';\n"
        "console.log(JSON.stringify([commitTextSetting('-', 'Zara'), commitTextSetting('  ', 'Zara'),"
        " commitTextSetting(' Casey ', 'Zara')]));"
    )
    assert json.loads(_run_js(script)) == ["", "Zara", "Casey"]
