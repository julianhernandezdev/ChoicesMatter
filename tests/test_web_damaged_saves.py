"""loadSave in web/storage.js treats a wrongly shaped localStorage save as absent.

Mirrors the CLI rules in tests/test_damaged_save_files.py, so a damaged save is
never offered as resumable. Run via Node.js like the other web storage tests.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_FAKE_STORAGE = """
class FakeStorage {
  getItem(key) { return Object.prototype.hasOwnProperty.call(this, key) ? this[key] : null; }
  setItem(key, value) { this[key] = String(value); }
  removeItem(key) { delete this[key]; }
}
Object.defineProperty(globalThis, 'localStorage', { value: new FakeStorage(), configurable: true, writable: true });
"""

GOOD = {
    "story_id": "s",
    "current_node": "start",
    "history": ["start"],
    "state": {"a": True, "n": 2, "c": "red"},
    "timestamp": "2026-01-01T00:00:00",
}


def _load(raw: str) -> object:
    script = f"""
{_FAKE_STORAGE}
const {{ loadSave }} = await import('./web/storage.js');
localStorage.setItem('choices-matter:save:s', {json.dumps(raw)});
console.log(JSON.stringify(loadSave('s')));
"""
    result = subprocess.run(
        ["node", "--input-type=module"], input=script.encode(),
        capture_output=True, cwd=ROOT, timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout.decode().strip())


def _with(**changes: object) -> str:
    return json.dumps({**GOOD, **changes})


@pytest.mark.parametrize("raw", [
    "[]",
    '"text"',
    "42",
    "null",
    "not json",
    '{"story_id": "s"}',
    _with(story_id=5),
    _with(current_node=None),
    _with(history="start"),
    _with(history=["start", 3]),
    _with(state=[]),
    _with(state={"a": 1.5}),
    _with(state={"a": None}),
    _with(state={"a": ["x"]}),
])
def test_wrongly_shaped_save_is_not_loaded(raw: str) -> None:
    assert _load(raw) is None


def test_good_save_still_loads() -> None:
    assert _load(json.dumps(GOOD)) == GOOD


def test_null_timestamp_is_blanked_not_rejected() -> None:
    assert _load(_with(timestamp=None)) == {**GOOD, "timestamp": ""}
