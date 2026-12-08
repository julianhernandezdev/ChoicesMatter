"""A very long chain of saga chapters must not crash the game at start.

main() builds the saga graph on every picker refresh. The cycle check in SagaGraph.build used
to call itself once per chapter, so a chain of about a thousand chapter files ran past Python's
recursion limit and the game died before the picker appeared. These tests use chains of 5,000
chapters, and pin the cycle report so it stays exactly what it was for short sagas.
"""
from pathlib import Path

from main import _build_entries, _build_top_level_entries
from src.gallery import GalleryManager
from src.saga import ChainEdge, ChapterInfo, SagaGraph, SagaProgress, SagaStats
from src.save import SaveManager

LONG = 5000
IDS = [f"c{i:05d}" for i in range(LONG)]


def _chapter(story_id: str, targets: tuple[str, ...] = (), saga_title: str | None = None) -> ChapterInfo:
    return ChapterInfo(
        story_id=story_id,
        path=Path(f"{story_id}.json"),
        title=story_id,
        saga_id="s",
        saga_title=saga_title,
        chapter_label=None,
        edges=tuple(ChainEdge("end", target, (), False) for target in targets),
        saga_end_nodes=frozenset() if targets else frozenset({"end"}),
        ending_count=1,
    )


def _chain(loop_to: str | None = None) -> list[ChapterInfo]:
    """c00000 -> c00001 -> ... -> c04999, in file order. The last chapter ends the saga,
    or chains back to `loop_to`."""
    last = (loop_to,) if loop_to else ()
    return [
        _chapter(cid, (IDS[i + 1],) if i + 1 < LONG else last, "Long Saga" if i == 0 else None)
        for i, cid in enumerate(IDS)
    ]


def test_a_5000_chapter_chain_builds_a_clean_saga() -> None:
    graph = SagaGraph.build(_chain())
    saga = graph.sagas["s"]
    assert saga.problems == ()
    assert saga.entry == "c00000"
    assert saga.chapters == tuple(IDS)
    assert graph.depth("c04999") == LONG - 1
    assert graph.descendants("c00000") == frozenset(IDS[1:])


def test_the_picker_rows_for_a_5000_chapter_chain(tmp_path: Path) -> None:
    # The calls main() makes at startup once the graph is built: one folder, one saga row.
    chapters = _chain()
    graph = SagaGraph.build(chapters)
    paths = [info.path for info in chapters]
    saves, gallery = SaveManager(tmp_path), GalleryManager(tmp_path)
    top = _build_top_level_entries(
        [], {"long": paths}, {}, saves, gallery, graph, SagaProgress(), chapters
    )
    assert [(e["type"], e["story_count"]) for e in top] == [("folder", 1)]
    [row] = _build_entries(paths, {}, saves, gallery, graph, SagaProgress(), chapters)
    assert (row["type"], row["error"], row["label"]) == ("saga", False, "Long Saga")
    assert (row["chapters_reached"], row["chapters_total"], row["endings_total"]) == (1, LONG, LONG)


def test_the_saga_home_for_a_5000_chapter_chain() -> None:
    graph = SagaGraph.build(_chain())
    saga = graph.sagas["s"]
    progress = SagaProgress(
        saves=frozenset({"c04999"}),
        seeds=frozenset({"c02500"}),
        found={"c04999": frozenset({"end"})},
        activity={"c02500": "2026-01-01", "c04999": "2026-01-02"},
    )
    assert graph.reached(saga, progress) == ("c00000", "c02500", "c04999")
    assert graph.active(saga, progress) == ("c02500", "c04999")
    assert graph.default_chapter(saga, progress) == "c04999"
    assert graph.is_complete(saga, progress) is True
    assert graph.stats(saga, progress) == SagaStats(3, LONG, 1, LONG)


def test_a_5000_chapter_chain_that_ends_in_a_loop_reports_the_loop() -> None:
    graph = SagaGraph.build(_chain(loop_to="c04997"))
    saga = graph.sagas["s"]
    assert saga.problems == ("cycle: c04997 -> c04998 -> c04999 -> c04997",)
    assert saga.entry == "c00000"
    assert graph.depth("c04999") == LONG - 1
    assert graph.descendants("c04999") == frozenset({"c04997", "c04998"})


def test_a_5000_chapter_loop_with_no_way_in_names_every_chapter() -> None:
    graph = SagaGraph.build(_chain(loop_to="c00000"))
    saga = graph.sagas["s"]
    assert saga.problems == ("cycle: " + " -> ".join([*IDS, "c00000"]),)
    assert saga.entry is None
    assert graph.default_chapter(saga, SagaProgress()) == "c00000"


def test_a_two_chapter_loop_is_reported_as_before() -> None:
    graph = SagaGraph.build([_chapter("a", ("b",)), _chapter("b", ("a",))])
    assert graph.sagas["s"].problems == ("cycle: a -> b -> a",)
    # The walk starts at the first chapter in file order, as it always did.
    graph = SagaGraph.build([_chapter("b", ("a",)), _chapter("a", ("b",))])
    assert graph.sagas["s"].problems == ("cycle: b -> a -> b",)


def test_the_cycle_reported_is_the_first_one_the_walk_meets() -> None:
    # a links to b before c, so the walk goes a, b, d, e, c and then meets d again.
    graph = SagaGraph.build([
        _chapter("a", ("b", "c"), "Saga"),
        _chapter("b", ("d",)),
        _chapter("c", ("d",)),
        _chapter("d", ("e",)),
        _chapter("e", ("c",)),
    ])
    assert graph.sagas["s"].problems == ("cycle: d -> e -> c -> d",)
    # Two loops under a: the one behind a's first link is the one reported.
    graph = SagaGraph.build([
        _chapter("a", ("b", "c"), "Saga"),
        _chapter("b", ("x",)),
        _chapter("x", ("b",)),
        _chapter("c", ("y",)),
        _chapter("y", ("c",)),
    ])
    assert graph.sagas["s"].problems == ("cycle: b -> x -> b",)
