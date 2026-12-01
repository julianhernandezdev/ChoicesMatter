"""scripts/sync_stories.py reads stories the same way StoryLoader does (utf-8-sig)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import sync_stories


def _story(title: str) -> str:
    return json.dumps({"meta": {"title": title}, "nodes": {}})


def test_story_title_reads_a_file_saved_with_a_bom(tmp_path: Path):
    path = tmp_path / "zz_file_name.json"
    path.write_text(_story("Alpha"), encoding="utf-8-sig")  # writes the BOM
    assert sync_stories.story_title(path) == "Alpha"


def test_story_title_plain_utf8_unchanged(tmp_path: Path):
    path = tmp_path / "x.json"
    path.write_text(_story("Beta"), encoding="utf-8")
    assert sync_stories.story_title(path) == "Beta"


def test_manifest_sorts_a_bom_story_by_its_title(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    stories = tmp_path / "stories"
    stories.mkdir()
    (tmp_path / "web").mkdir()
    # By filename the BOM story would sort last; by title it sorts first.
    (stories / "zz_notepad.json").write_text(_story("Alpha"), encoding="utf-8-sig")
    (stories / "aa_plain.json").write_text(_story("Beta"), encoding="utf-8")
    monkeypatch.setattr(sync_stories, "ROOT", tmp_path)
    monkeypatch.setattr(sync_stories, "STORIES_DIR", stories)
    monkeypatch.setattr(sync_stories, "OUTPUT", tmp_path / "web" / "stories.json")

    assert sync_stories.main() == 0

    manifest = json.loads((tmp_path / "web" / "stories.json").read_text(encoding="utf-8"))
    assert [e["path"] for e in manifest["stories"]] == ["stories/zz_notepad.json", "stories/aa_plain.json"]
