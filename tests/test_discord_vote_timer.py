"""
Tests for the Discord bot's story library (discord/library.mjs): a story with a
choice that points to a node the story does not have is not offered. Voting for
that choice used to break the game when the vote closed, and in timer mode the
error ended the whole bot process. Run via Node.js subprocess like
tests/test_discord_bot.py, so no npm install or bot token is needed.

The other half of the fix, close() in discord/bot.mjs, imports discord.js and is
covered by reading, not by these tests.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_PRELUDE = """
import * as L from './discord/library.mjs';
const out = (v) => console.log(JSON.stringify(v));
const warnings = [];
console.warn = (...args) => warnings.push(args.join(' '));
"""

_GOOD_CHOICES = [{"label": "Open it", "next": "end"}]


def _run(body: str):
    result = subprocess.run(
        ["node", "--input-type=module"],
        input=(_PRELUDE + body).encode("utf-8"),
        capture_output=True,
        cwd=ROOT,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    return json.loads(result.stdout.decode("utf-8").strip())


def _story(story_id: str, choices: list[dict], nodes: dict | None = None) -> dict:
    return {
        "meta": {
            "id": story_id, "title": story_id.title(), "version": "1.0",
            "author": "Test", "start_node": "start",
        },
        "nodes": {
            "start": {"text": "A door.", "choices": choices},
            "end": {"text": "The end.", "choices": [], "is_ending": True, "ending_type": "good"},
            **(nodes or {}),
        },
    }


def _load(root: Path, *stories: dict):
    """Writes the stories and a web/stories.json listing them under root, then runs
    the real loadLibrary on it. Returns (library entries, console warnings)."""
    (root / "web").mkdir()
    (root / "stories").mkdir()
    manifest = []
    for story in stories:
        path = f"stories/{story['meta']['id']}.json"
        (root / path).write_text(json.dumps(story), encoding="utf-8")
        manifest.append({"path": path, "category": "test"})
    (root / "web" / "stories.json").write_text(json.dumps({"stories": manifest}), encoding="utf-8")
    return _run(f"out([L.loadLibrary({json.dumps(str(root))}), warnings]);")


def _ids(library: list[dict]) -> list[str]:
    return [entry["id"] for entry in library]


# ---------------------------------------------------------------------------
# stories the bot must not offer
# ---------------------------------------------------------------------------

def test_story_with_a_choice_to_a_missing_node_is_not_offered(tmp_path: Path) -> None:
    broken = _story("broken", [{"label": "Open it", "next": "hallway"}, {"label": "Leave", "next": "end"}])
    library, warnings = _load(tmp_path, broken, _story("fine", _GOOD_CHOICES))
    assert _ids(library) == ["fine"]
    assert len(warnings) == 1
    assert "stories/broken.json" in warnings[0] and "'hallway'" in warnings[0]


@pytest.mark.parametrize("name", ["toString", "__proto__", "constructor", "hasOwnProperty"])
def test_next_naming_a_built_in_object_property_is_not_offered(tmp_path: Path, name: str) -> None:
    # Every JS object answers to these names, so story.nodes[name] is not undefined
    # even though the story has no node by that name.
    broken = _story("broken", [{"label": "Open it", "next": name}])
    library, warnings = _load(tmp_path, broken, _story("fine", _GOOD_CHOICES))
    assert _ids(library) == ["fine"]
    assert len(warnings) == 1 and f"'{name}'" in warnings[0]


def test_missing_node_behind_a_hidden_choice_or_in_a_later_node_is_not_offered(tmp_path: Path) -> None:
    # A hidden choice can show up later, and a later node is reached by voting.
    hidden = _story("hidden", [
        {"label": "Leave", "next": "end"},
        {"label": "Use the key", "next": "vault", "requires": {"has_key": True}},
    ])
    deeper = _story("deeper", [{"label": "Go in", "next": "middle"}], {
        "middle": {"text": "A hallway.", "choices": [{"label": "Keep going", "next": "nowhere"}]},
    })
    library, warnings = _load(tmp_path, hidden, deeper, _story("fine", _GOOD_CHOICES))
    assert _ids(library) == ["fine"]
    assert len(warnings) == 2
    assert "'vault'" in warnings[0] and "'nowhere'" in warnings[1]


# ---------------------------------------------------------------------------
# stories that must keep working exactly as before
# ---------------------------------------------------------------------------

def test_valid_story_is_offered_unchanged(tmp_path: Path) -> None:
    # A node the story really defines counts, whatever its name.
    story = _story("fine", [{"label": "Open it", "next": "toString"}, {"label": "Leave", "next": "end"}], {
        "toString": {"text": "Odd name, real node.", "choices": [{"label": "Back", "next": "start"}]},
    })
    library, warnings = _load(tmp_path, story)
    assert warnings == []
    assert library == [{"id": "fine", "title": "Fine", "path": "stories/fine.json", "story": story}]


def test_every_shipped_story_is_still_offered() -> None:
    manifest = json.loads((ROOT / "web" / "stories.json").read_text(encoding="utf-8"))["stories"]
    expected = set()
    for item in manifest:
        meta = json.loads((ROOT / item["path"]).read_text(encoding="utf-8"))["meta"]
        if not meta.get("saga_id"):
            expected.add(meta["id"])
    ids, warnings = _run("out([L.loadLibrary('.').map((e) => e.id), warnings]);")
    assert warnings == []
    assert sorted(ids) == sorted(expected)
