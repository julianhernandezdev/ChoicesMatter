"""Two story files with the same meta.id, or ids that differ only in letter case.

Saves, chapter seeds and endings galleries are files named after meta.id, and Windows and
macOS disks ignore letter case, so two such stories would overwrite, delete and resume each
other's progress. The first file in discovery order keeps the id; every later one is an
-ERROR row that never launches. SaveManager also stops handing out a record that was written
for a different story id.

No test relies on the disk ignoring case (CI runs on Linux and Windows): the stories use
different file names, and save records are written straight to the file name being asked for.
"""
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import main as main_module
from src.gallery import GalleryManager
from src.save import HandoffRecord, SaveManager, SaveState


def _story(
    path: Path,
    story_id: str,
    *,
    title: str | None = None,
    saga_id: str | None = None,
    saga_title: str | None = None,
    next_story: str | None = None,
) -> Path:
    """Write a two-node story (start -> end) under the given file name."""
    meta = {"id": story_id, "title": title or path.stem, "version": "1.0", "author": "Tester", "start_node": "start"}
    if saga_id:
        meta["saga_id"] = saga_id
    if saga_title:
        meta["saga_title"] = saga_title
    end = {"text": "The end.", "choices": [], "is_ending": True}
    if next_story:
        end["next_story"] = next_story
    nodes = {"start": {"text": "You begin.", "choices": [{"label": "Go on", "next": "end"}]}, "end": end}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"meta": meta, "nodes": nodes}), encoding="utf-8")
    return path


def _run_main(stories_dir: Path, saves_dir: Path, story_select, saga_select=("back",)):
    """Run the real main() against stories_dir with a pretend screen and engine."""
    display = MagicMock()
    display.get_page_size.return_value = 10
    display.prompt_story_select.side_effect = list(story_select)
    display.prompt_saga_select.side_effect = list(saga_select)
    with patch.object(sys, "argv", ["main.py"]), \
         patch.object(main_module, "STORIES_DIR", stories_dir), \
         patch.object(main_module, "SAVES_DIR", saves_dir), \
         patch("main.Display", return_value=display), \
         patch("main.load_settings", return_value={"player_name": "Felix"}), \
         patch("main.Engine") as engine_cls:
        engine_cls.return_value.run.return_value = None
        main_module.main()
    return display, engine_cls


def _rows(display: MagicMock, screen: int = 0) -> list[tuple[str, bool]]:
    return [(r["label"], r.get("error", False)) for r in display.show_story_picker.call_args_list[screen].args[0]]


def _launched(engine_cls: MagicMock) -> list[str]:
    return [call.args[0].title for call in engine_cls.call_args_list]


# ---------------------------------------------------------------------------
# The picker: one id, one playable story
# ---------------------------------------------------------------------------

def test_a_second_story_with_the_same_id_is_an_error_row_and_never_launches(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_forest.json", "forest", title="The Forest")
    _story(stories / "b_forest.json", "forest", title="The Other Forest")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, 1, None])

    assert _rows(display) == [("The Forest", False), ("b_forest", True)]
    name, message = display.show_picker_error.call_args.args
    assert name == "b_forest.json"
    assert message == "duplicate story id 'forest': already used by 'a_forest.json', so this file is ignored"
    assert _launched(engine_cls) == ["The Forest"]  # the first file keeps the id and still plays


def test_ids_that_differ_only_in_letter_case_count_as_the_same_id(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_forest.json", "forest", title="The Forest")
    _story(stories / "b_forest.json", "Forest", title="The Other Forest")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, None])

    assert _rows(display) == [("The Forest", False), ("b_forest", True)]
    engine_cls.assert_not_called()
    assert "already used by 'a_forest.json'" in display.show_picker_error.call_args.args[1]


def test_a_duplicate_in_a_folder_is_reported_there_and_never_launches(tmp_path: Path, saves_dir: Path) -> None:
    """Root stories come first in discovery order, so the root file keeps the id."""
    stories = tmp_path / "stories"
    _story(stories / "z_forest.json", "forest", title="The Forest")
    _story(stories / "more" / "a_forest.json", "FOREST", title="Forest Again")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, 1, None, None])

    assert _rows(display, 1) == [("a_forest", True)]
    engine_cls.assert_not_called()
    name, message = display.show_picker_error.call_args.args
    assert name == "a_forest.json" and "already used by 'z_forest.json'" in message


def test_a_saga_whose_chapter_reuses_an_earlier_story_id_is_an_error_row(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_forest.json", "forest", title="The Forest")
    _story(stories / "b_woods_1.json", "forest", saga_id="woods", saga_title="Woods Saga", next_story="woods_2")
    _story(stories / "b_woods_2.json", "woods_2", saga_id="woods")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, None])

    assert _rows(display) == [("The Forest", False), ("Woods Saga", True)]
    display.prompt_saga_select.assert_not_called()
    engine_cls.assert_not_called()
    label, message = display.show_picker_error.call_args.args
    assert label == "Woods Saga"
    assert "duplicate story id 'forest': already used by 'a_forest.json'" in message


def test_a_story_that_reuses_an_earlier_saga_chapter_id_is_an_error_row(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_woods_1.json", "forest", saga_id="woods", saga_title="Woods Saga", next_story="woods_2")
    _story(stories / "a_woods_2.json", "woods_2", saga_id="woods")
    _story(stories / "b_forest.json", "forest", title="The Forest")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, None])

    assert _rows(display) == [("Woods Saga", False), ("b_forest", True)]
    engine_cls.assert_not_called()
    assert "already used by 'a_woods_1.json'" in display.show_picker_error.call_args.args[1]


def test_saga_chapters_whose_ids_differ_only_in_case_leave_one_saga_playable(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_lake_1.json", "forest", saga_id="lake", saga_title="Lake Saga", next_story="lake_2")
    _story(stories / "a_lake_2.json", "lake_2", saga_id="lake")
    _story(stories / "b_hill_1.json", "hill_1", saga_id="hill", saga_title="Hill Saga", next_story="Forest")
    _story(stories / "b_hill_2.json", "Forest", saga_id="hill")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[2, None])

    assert _rows(display) == [("Lake Saga", False), ("Hill Saga", True)]
    display.prompt_saga_select.assert_not_called()
    engine_cls.assert_not_called()
    label, message = display.show_picker_error.call_args.args
    assert label == "Hill Saga" and "already used by 'a_lake_1.json'" in message


def test_stories_with_their_own_ids_still_show_their_saves_and_endings_and_play(tmp_path: Path, saves_dir: Path) -> None:
    stories = tmp_path / "stories"
    _story(stories / "a_forest.json", "forest", title="The Forest")
    _story(stories / "b_lake.json", "lake", title="The Lake")
    SaveManager(saves_dir).write(SaveState(story_id="forest", current_node="start"))
    GalleryManager(saves_dir).record_ending("lake", "end")

    display, engine_cls = _run_main(stories, saves_dir, story_select=[1, 2, None])

    rows = display.show_story_picker.call_args_list[0].args[0]
    assert [(r["label"], r["error"], r["has_save"], r["endings_found"]) for r in rows] == [
        ("The Forest", False, True, 0),
        ("The Lake", False, False, 1),
    ]
    assert _launched(engine_cls) == ["The Forest", "The Lake"]


# ---------------------------------------------------------------------------
# SaveManager: a record written for another story id is not this story's
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(("asked", "recorded"), [("Forest", "forest"), ("forest", "lake")])
def test_load_ignores_a_save_recorded_for_another_story_id(saves_dir: Path, asked: str, recorded: str) -> None:
    record = {
        "story_id": recorded,
        "current_node": "end",
        "history": ["start"],
        "state": {"lit": True},
        "timestamp": "2026-12-01T10:00:00+00:00",
    }
    (saves_dir / f"{asked}.save.json").write_text(json.dumps(record), encoding="utf-8")
    sm = SaveManager(saves_dir)

    assert sm.load(asked) is None
    assert sm.has_save(asked) is False


@pytest.mark.parametrize(("asked", "recorded"), [("Forest", "forest"), ("forest", "lake")])
def test_load_handoff_ignores_a_seed_recorded_for_another_story_id(saves_dir: Path, asked: str, recorded: str) -> None:
    record = {
        "story_id": recorded,
        "from_story": "hill_1",
        "state": {"trust": 3, "player_name": "Ash"},
        "timestamp": "2026-12-01T10:00:00+00:00",
    }
    (saves_dir / f"{asked}.handoff.json").write_text(json.dumps(record), encoding="utf-8")
    sm = SaveManager(saves_dir)

    assert sm.load_handoff(asked) is None
    assert sm.has_handoff(asked) is False


def test_a_story_still_resumes_its_own_save(saves_dir: Path) -> None:
    sm = SaveManager(saves_dir)
    sm.write(SaveState(story_id="Forest", current_node="end", history=["start"], state={"lit": True}))

    save = sm.load("Forest")

    assert (save.story_id, save.current_node, save.history, save.state) == ("Forest", "end", ["start"], {"lit": True})


def test_a_chapter_still_receives_its_own_seed(saves_dir: Path) -> None:
    sm = SaveManager(saves_dir)
    sm.write_handoff(HandoffRecord(story_id="Forest", from_story="hill_1", state={"trust": 3}))

    record = sm.load_handoff("Forest")

    assert (record.story_id, record.from_story, record.state) == ("Forest", "hill_1", {"trust": 3})
