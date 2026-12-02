"""Unit tests for web/saga.js, the saga helpers in web/engine.js and the seed
storage in web/storage.js — run via a Node subprocess, like test_web_engine.py.
Expected values mirror src/saga.py over the same story files."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(script: str) -> str:
    result = subprocess.run(
        ["node", "--input-type=module"],
        input=script.encode(),
        capture_output=True,
        cwd=ROOT,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr.decode()
    return result.stdout.decode().strip()


def _json(script: str):
    return json.loads(_run(script))


_REAL = """
import fs from 'node:fs';
import { chapterInfoFromStory, buildSagaGraph, emptyProgress, sagaLayout } from './web/saga.js';
const dir = 'stories/sagas';
const infos = fs.readdirSync(dir).filter((f) => f.endsWith('.json')).sort()
  .map((f) => chapterInfoFromStory(dir + '/' + f, JSON.parse(fs.readFileSync(dir + '/' + f, 'utf8'))));
const graph = buildSagaGraph(infos);
const prog = (o = {}) => ({ ...emptyProgress(), ...o });
"""

_SYNTH = """
import { buildSagaGraph } from './web/saga.js';
const mk = (id, sagaId, targets = [], extra = {}) => ({
  storyId: id, path: id + '.json', title: extra.title ?? id, sagaId,
  sagaTitle: extra.sagaTitle ?? null, chapterLabel: null,
  edges: targets.map((t) => ({ nodeId: 'n', target: t, exports: [], transition: false })),
  sagaEndNodes: new Set(), endingCount: 1, author: '', version: '',
});
const problems = (infos, sagaId = 's') => buildSagaGraph(infos).sagas.get(sagaId).problems;
"""


def test_census_saga_graph_matches_python() -> None:
    out = _json(_REAL + """
const saga = graph.sagas.get('census_of_the_dead');
console.log(JSON.stringify({
  title: saga.title, entry: saga.entry, chapters: saga.chapters, problems: saga.problems,
  hasDangling: saga.hasDangling, desc: [...graph.descendants('cotd_3_village')].sort(),
}));
""")
    assert out["title"] == "The Census of the Dead"
    assert out["entry"] == "cotd_1_bureau"
    assert out["chapters"] == [
        "cotd_1_bureau", "cotd_2_regional_office", "cotd_3_village",
        "cotd_4_the_report", "cotd_5_archive_1989",
    ]
    assert out["problems"] == []
    assert out["hasDangling"] is False
    assert out["desc"] == ["cotd_4_the_report", "cotd_5_archive_1989"]


def test_saga_demo_depth_and_order() -> None:
    out = _json(_REAL + """
const saga = graph.sagas.get('saga_demo');
console.log(JSON.stringify({ chapters: saga.chapters, depths: saga.chapters.map((c) => graph.depth(c)) }));
""")
    assert out["chapters"] == ["saga_demo_ch1", "saga_demo_ch2a", "saga_demo_ch2b", "saga_demo_ch3"]
    assert out["depths"] == [0, 1, 1, 2]


def test_reached_active_stats_default() -> None:
    out = _json(_REAL + """
const saga = graph.sagas.get('census_of_the_dead');
const empty = prog();
const busy = prog({
  seeds: new Set(['cotd_2_regional_office']), saves: new Set(['cotd_3_village']),
  activity: { cotd_2_regional_office: '2026-01-02', cotd_3_village: '2026-01-03' },
});
console.log(JSON.stringify({
  r0: graph.reached(saga, empty), d0: graph.defaultChapter(saga, empty),
  r1: graph.reached(saga, busy), a1: graph.active(saga, busy), d1: graph.defaultChapter(saga, busy),
  stats: graph.stats(saga, empty),
}));
""")
    assert out["r0"] == ["cotd_1_bureau"]
    assert out["d0"] == "cotd_1_bureau"
    assert out["r1"] == ["cotd_1_bureau", "cotd_2_regional_office", "cotd_3_village"]
    assert out["a1"] == ["cotd_2_regional_office", "cotd_3_village"]
    assert out["d1"] == "cotd_3_village"
    assert out["stats"] == {"chaptersReached": 1, "chaptersTotal": 5, "endingsFound": 0, "endingsTotal": 13}


def test_default_chapter_ties_go_to_earlier_chapter() -> None:
    out = _run(_REAL + """
const saga = graph.sagas.get('census_of_the_dead');
const p = prog({ saves: new Set(['cotd_2_regional_office', 'cotd_3_village']) });
console.log(graph.defaultChapter(saga, p));
""")
    assert out == "cotd_2_regional_office"


def test_is_complete_requires_saga_end_ending_in_gallery() -> None:
    out = _json(_REAL + """
const c = graph.sagas.get('census_of_the_dead');
const d = graph.sagas.get('saga_demo');
console.log(JSON.stringify([
  graph.isComplete(c, prog({ found: { cotd_1_bureau: new Set(['e_depart']) } })),
  graph.isComplete(c, prog({ found: { cotd_5_archive_1989: new Set(['e_stands']) } })),
  graph.isComplete(d, prog({ found: { saga_demo_ch3: new Set(['e_win']) } })),
]));
""")
    assert out == [False, True, True]


def test_problems() -> None:
    cycle = _json(_SYNTH + "console.log(JSON.stringify(problems([mk('a','s',['b']), mk('b','s',['a'])])));")
    assert "cycle: a -> b -> a" in cycle

    multi = _json(_SYNTH + "console.log(JSON.stringify(problems([mk('x','s'), mk('y','s')])));")
    assert "multiple entry chapters (nothing chains into them): x, y" in multi

    cross = _json(_SYNTH + """
const g = buildSagaGraph([mk('x', 's', ['y']), mk('y', 't')]);
console.log(JSON.stringify(g.sagas.get('s').problems));
""")
    assert "chapter 'x' node 'n' targets 'y', which belongs to a different saga" in cross

    title = _json(_SYNTH + "console.log(JSON.stringify(problems([mk('a','s',['b']), mk('b','s')])));")
    assert "entry chapter 'a' must declare saga_title" in title

    extra = _json(_SYNTH + """
console.log(JSON.stringify(problems([mk('a','s',['b'],{sagaTitle:'T'}), mk('b','s',[],{sagaTitle:'U'})])));
""")
    assert "chapter 'b' declares saga_title but is not the entry chapter" in extra

    dup = _json(_SYNTH + "console.log(JSON.stringify(problems([mk('a','s'), mk('a','s')])));")
    assert "duplicate story id 'a'" in dup


def test_dangling_target_sets_flag_without_problem() -> None:
    out = _json(_SYNTH + """
const s = buildSagaGraph([mk('a', 's', ['ghost'])]).sagas.get('s');
console.log(JSON.stringify({ d: s.hasDangling, p: s.problems }));
""")
    assert out == {"d": True, "p": []}


def test_sagalayout_hides_non_entry_paths() -> None:
    out = _json(_REAL + """
const { anchors, hidden } = sagaLayout(graph, infos);
console.log(JSON.stringify({
  anchors: [...anchors.keys()].sort(), hidden: [...hidden].sort().length,
  census: anchors.get('stories/sagas/25_census_ch1_bureau.json').sagaId,
}));
""")
    assert out["anchors"] == [
        "stories/sagas/24_saga_ch1_the_bridge.json",
        "stories/sagas/25_census_ch1_bureau.json",
    ]
    assert out["hidden"] == 7  # 3 + 4 non-entry chapters
    assert out["census"] == "census_of_the_dead"


# ---------------------------------------------------------------------------
# engine.js — ending kinds and seeds
# ---------------------------------------------------------------------------

_ENGINE = "import { endingKind, buildSeed, CLOSING_LINES } from './web/engine.js';\nconst known = new Set(['next']);\n"


def _kind(node: dict) -> str:
    return _run(_ENGINE + f"console.log(endingKind({json.dumps(node)}, known));")


def test_ending_kind_precedence() -> None:
    assert _kind({"saga_end": True, "next_story": "next"}) == "saga_end"
    assert _kind({"next_story": "ghost", "chapter_transition": True}) == "dangling"
    assert _kind({"next_story": "next", "chapter_transition": True}) == "transition"
    assert _kind({"next_story": "next"}) == "chain"
    assert _kind({}) == "plain"


def test_dangling_kind_has_closing_line_and_no_chain() -> None:
    out = _json(_ENGINE + """
console.log(JSON.stringify({ kind: endingKind({ next_story: 'ghost' }, known), closing: CLOSING_LINES }));
""")
    assert out["kind"] == "dangling"
    assert out["closing"] == {"saga_end": "End of saga", "dangling": "To be continued"}


def test_build_seed_exports_and_player_name() -> None:
    out = _json(_ENGINE + """
const node = { exports: ['trust', 'missing'] };
console.log(JSON.stringify(buildSeed(node, { trust: 3, player_name: 'Ana', other: 1 })));
""")
    assert out == {"trust": 3, "player_name": "Ana"}


def test_build_seed_omits_absent_player_name() -> None:
    out = _json(_ENGINE + "console.log(JSON.stringify(buildSeed({ exports: ['a'] }, { a: false })));")
    assert out == {"a": False}
