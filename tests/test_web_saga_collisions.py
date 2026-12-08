"""web/saga.js: a very long chapter chain, and story ids that collide.

Mirrors tests/test_saga_long_chain.py and tests/test_story_id_collision.py for the web
player. Run through a Node subprocess, like test_web_saga.py.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _json(script: str):
    result = subprocess.run(
        ["node", "--input-type=module"], input=script.encode(), capture_output=True, cwd=ROOT, timeout=60
    )
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout.decode().strip())


_SETUP = """
import { buildSagaGraph, sagaLayout } from './web/saga.js';
const mk = (id, path, sagaId, targets = [], sagaTitle = null) => ({
  storyId: id, path, title: id, sagaId, sagaTitle, chapterLabel: null,
  edges: targets.map((t) => ({ nodeId: 'n', target: t, exports: [], transition: false })),
  sagaEndNodes: new Set(), endingCount: 1, author: '', version: '',
});
const run = (infos) => {
  const graph = buildSagaGraph(infos);
  const { anchors, hidden, duplicates } = sagaLayout(graph, infos);
  return {
    problems: Object.fromEntries([...graph.sagas].map(([k, s]) => [k, s.problems])),
    anchors: [...anchors.keys()].sort(),
    hidden: [...hidden].sort(),
    duplicates: [...duplicates].map(([p, d]) => [p, d.winner.path]),
  };
};
"""

_CHAIN = _SETUP + """
const LONG = 5000;
const ids = Array.from({ length: LONG }, (_, i) => 'c' + String(i).padStart(5, '0'));
const chain = (loopTo) => ids.map((id, i) => mk(id, id + '.json', 's',
  i + 1 < LONG ? [ids[i + 1]] : loopTo ? [loopTo] : [], i === 0 ? 'Long' : null));
"""


def test_a_5000_chapter_chain_builds_a_clean_saga() -> None:
    out = _json(_CHAIN + """
const g = buildSagaGraph(chain());
const s = g.sagas.get('s');
console.log(JSON.stringify({ p: s.problems, entry: s.entry, n: s.chapters.length, depth: g.depth('c04999') }));
""")
    assert out == {"p": [], "entry": "c00000", "n": 5000, "depth": 4999}


def test_a_5000_chapter_chain_that_ends_in_a_loop_reports_the_loop() -> None:
    out = _json(_CHAIN + "console.log(JSON.stringify(buildSagaGraph(chain('c04997')).sagas.get('s').problems));")
    assert out == ["cycle: c04997 -> c04998 -> c04999 -> c04997"]


def test_a_5000_chapter_loop_with_no_way_in_names_every_chapter() -> None:
    out = _json(_CHAIN + "console.log(JSON.stringify(buildSagaGraph(chain('c00000')).sagas.get('s').problems));")
    assert out == ["cycle: " + " -> ".join([*(f"c{i:05d}" for i in range(5000)), "c00000"])]


def test_cycle_reports_are_unchanged_for_short_sagas() -> None:
    out = _json(_SETUP + """
const p = (infos) => buildSagaGraph(infos).sagas.get('s').problems;
console.log(JSON.stringify([
  p([mk('a', 'a.json', 's', ['b']), mk('b', 'b.json', 's', ['a'])]),
  p([mk('b', 'b.json', 's', ['a']), mk('a', 'a.json', 's', ['b'])]),
  p([mk('a', 'a', 's', ['b', 'c'], 'S'), mk('b', 'b', 's', ['d']), mk('c', 'c', 's', ['d']),
     mk('d', 'd', 's', ['e']), mk('e', 'e', 's', ['c'])]),
  p([mk('a', 'a', 's', ['b', 'c'], 'S'), mk('b', 'b', 's', ['x']), mk('x', 'x', 's', ['b']),
     mk('c', 'c', 's', ['y']), mk('y', 'y', 's', ['c'])]),
]));
""")
    assert out == [
        ["cycle: a -> b -> a"],
        ["cycle: b -> a -> b"],
        ["cycle: d -> e -> c -> d"],
        ["cycle: b -> x -> b"],
    ]


def test_a_standalone_story_reusing_an_id_is_a_duplicate_and_the_first_keeps_it() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([mk('forest', 'a_forest.json', null), mk('forest', 'b_forest.json', null)])));
""")
    assert out["duplicates"] == [["b_forest.json", "a_forest.json"]]
    assert out["hidden"] == []  # stays visible, so the picker can show it as an error row


def test_ids_that_differ_only_in_case_collide() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([mk('forest', 'a.json', null), mk('Forest', 'b.json', null)])));
""")
    assert out["duplicates"] == [["b.json", "a.json"]]


def test_a_saga_chapter_reusing_an_earlier_standalone_id_makes_its_saga_an_error() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([
  mk('forest', 'a_forest.json', null),
  mk('forest', 'b_woods_1.json', 'woods', ['woods_2'], 'Woods'), mk('woods_2', 'b_woods_2.json', 'woods'),
])));
""")
    assert out["problems"]["woods"] == ["duplicate story id 'forest': already used by 'a_forest.json'"]
    assert out["anchors"] == ["b_woods_1.json"]  # the saga row carries the error
    assert out["hidden"] == ["b_woods_2.json"]


def test_a_standalone_story_reusing_an_earlier_chapter_id_is_an_error_row_not_the_saga() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([
  mk('forest', 'a_woods_1.json', 'woods', ['woods_2'], 'Woods'), mk('woods_2', 'a_woods_2.json', 'woods'),
  mk('forest', 'b_forest.json', null),
])));
""")
    assert out["problems"]["woods"] == []
    assert out["duplicates"] == [["b_forest.json", "a_woods_1.json"]]
    assert "b_forest.json" not in out["hidden"]


def test_saga_chapters_whose_ids_differ_only_in_case_leave_one_saga_playable() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([
  mk('forest', 'a_lake_1.json', 'lake', ['lake_2'], 'Lake'), mk('lake_2', 'a_lake_2.json', 'lake'),
  mk('hill_1', 'b_hill_1.json', 'hill', ['Forest'], 'Hill'), mk('Forest', 'b_hill_2.json', 'hill'),
])));
""")
    assert out["problems"]["lake"] == []
    assert out["problems"]["hill"] == ["duplicate story id 'forest': already used by 'a_lake_1.json'"]


def test_distinct_ids_report_nothing() -> None:
    out = _json(_SETUP + """
console.log(JSON.stringify(run([mk('a', 'a.json', null), mk('b', 'b.json', null),
  mk('c1', 'c1.json', 'c', ['c2'], 'C'), mk('c2', 'c2.json', 'c')])));
""")
    assert out["duplicates"] == [] and out["problems"]["c"] == []


_STORAGE = """
const store = new Map();
globalThis.localStorage = new Proxy({
  getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => void store.set(k, String(v)),
  removeItem: (k) => void store.delete(k),
}, { ownKeys: () => [...store.keys()], getOwnPropertyDescriptor: (_t, k) =>
  (store.has(k) ? { enumerable: true, configurable: true, value: store.get(k) } : undefined) });
const s = await import('./web/storage.js');
"""


def test_a_record_written_for_another_story_id_is_not_this_storys() -> None:
    out = _json(_STORAGE + """
const rec = (id) => JSON.stringify({ story_id: id, current_node: 'n', history: [], state: {}, from_story: 'x', timestamp: 't' });
localStorage.setItem('choices-matter:save:forest', rec('lake'));
localStorage.setItem('choices-matter:handoff:forest', rec('lake'));
localStorage.setItem('choices-matter:save:own', rec('own'));
localStorage.setItem('choices-matter:handoff:own', rec('own'));
console.log(JSON.stringify([s.loadSave('forest'), s.loadHandoff('forest'), s.loadSave('own') !== null, s.loadHandoff('own') !== null]));
""")
    assert out == [None, None, True, True]
