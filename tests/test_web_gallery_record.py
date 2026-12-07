"""loadGallery in web/storage.js treats a wrongly shaped localStorage gallery as empty.

The story lists in web/app.js put the number of endings found straight into their
markup, and buildProgress and recordEnding expect the shape recordEnding writes.
A damaged record counts as "no endings found yet" instead, the way loadSave
treats a damaged save as no save. Run via Node.js like the other web storage tests.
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

KEY = "choices-matter:gallery:s"
EMPTY = {"story_id": "s", "endings_found": []}
GOOD = {"story_id": "s", "endings_found": ["bad_end", "good_end"]}

DAMAGED = [
    '{"story_id": "s", "endings_found": {"length": "<b>x</b>"}}',
    '{"story_id": "s", "endings_found": "<b>x</b>"}',
    '{"story_id": "s", "endings_found": 5}',
    '{"story_id": "s", "endings_found": ["good_end", 3]}',
    '{"story_id": "s"}',
    "null",
    "5",
    '"text"',
    "[]",
]


def _run(raw: str, code: str) -> object:
    script = f"""
{_FAKE_STORAGE}
const {{ loadGallery, recordEnding, buildProgress }} = await import('./web/storage.js');
localStorage.setItem({json.dumps(KEY)}, {json.dumps(raw)});
{code}
"""
    result = subprocess.run(
        ["node", "--input-type=module"], input=script.encode(),
        capture_output=True, cwd=ROOT, timeout=10,
    )
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout.decode().strip())


def _load(raw: str) -> object:
    return _run(raw, "console.log(JSON.stringify(loadGallery('s')));")


def _record(raw: str, node_id: str) -> object:
    return _run(raw, f"""
recordEnding({{ meta: {{ id: 's' }} }}, {json.dumps(node_id)});
console.log(localStorage.getItem({json.dumps(KEY)}));
""")


@pytest.mark.parametrize("raw", DAMAGED)
def test_wrongly_shaped_gallery_loads_as_empty(raw: str) -> None:
    assert _load(raw) == EMPTY


@pytest.mark.parametrize("raw", DAMAGED)
def test_reaching_an_ending_replaces_a_wrongly_shaped_gallery(raw: str) -> None:
    assert _record(raw, "good_end") == {"story_id": "s", "endings_found": ["good_end"]}


def test_progress_snapshot_counts_a_null_gallery_as_nothing_found() -> None:
    found = _run("null", "console.log(JSON.stringify([...buildProgress([{ storyId: 's' }]).found.s]));")
    assert found == []


def test_good_gallery_still_loads() -> None:
    assert _load(json.dumps(GOOD)) == GOOD


def test_reaching_an_ending_still_adds_to_a_good_gallery() -> None:
    assert _record(json.dumps(GOOD), "mid_end") == {
        "story_id": "s", "endings_found": ["bad_end", "good_end", "mid_end"],
    }
