"""Tests for the home showcase: web/showcase.js and web/showcaseView.js, run via a
Node subprocess like test_web_saga.py, plus static checks on how app.js uses them."""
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
    return result.stdout.decode("utf-8").strip()


def _json(script: str):
    return json.loads(_run(script))


# The real library, assembled the way loadLibrary() does it.
_LIB = """
import fs from 'node:fs';
import { chapterInfoFromStory, buildSagaGraph, sagaLayout, cliOrder } from './web/saga.js';
import { resolveShowcase } from './web/showcase.js';
const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
  d.isDirectory() ? walk(dir + '/' + d.name) : d.name.endsWith('.json') ? [dir + '/' + d.name] : []);
const entries = walk('stories').map((path) => ({ path, story: JSON.parse(fs.readFileSync(path, 'utf8')) }));
const infos = cliOrder(entries).map((e) => chapterInfoFromStory(e.path, e.story));
const graph = buildSagaGraph(infos);
const layout = sagaLayout(graph, infos.filter((i) => i.sagaId != null));
const ok = (o) => ({ date: '2026-11-23', teaser: 't', notes: 'n', ...o });
const resolve = (raw) => resolveShowcase(raw, entries, graph, layout.duplicates);
"""


def test_format_date() -> None:
    out = _json("""import {formatDate} from './web/showcase.js';
console.log(JSON.stringify(['2026-11-23','2026-07-05','2026-02-30','23/11/2026',5,null].map(formatDate)));""")
    assert out == ["23 Nov 2026", "5 Jul 2026", None, None, None, None]


def test_committed_showcase_resolves_completely() -> None:
    out = _json(_LIB + """const raw = JSON.parse(fs.readFileSync('web/showcase.json','utf8'));
console.log(JSON.stringify(resolve(raw)));""")
    assert out["errors"] == []
    assert [i["title"] for i in out["items"]] == [
        "The Census of the Dead", "The Last Ferry", "The One-Eyed Guest", "The Cartographer's Confession"]
    assert out["items"][0]["kind"] == "saga"
    assert out["items"][0]["path"] == "stories/sagas/25_census_ch1_bureau.json"
    assert (out["items"][0]["version"], out["items"][0]["date"]) == ("1.0", "23 Nov 2026")


def test_bad_items_are_skipped_with_a_reason() -> None:
    out = _json(_LIB + """console.log(JSON.stringify(resolve({ items: [
  ok({ story: 'no_such_story' }),
  ok({ story: 'cotd_1_bureau' }),
  ok({ story: 'the_one_eyed_guest', saga: 'saga_demo' }),
  { story: 'the_one_eyed_guest', date: '2026-11-23', notes: 'n' },
  ok({ story: 'the_one_eyed_guest', date: '2026-02-30' }),
  'x',
  ok({ story: 'the_one_eyed_guest', version: '9.9' }),
  ok({ story: 'the_one_eyed_guest' }),
] })));""")
    assert [i["id"] for i in out["items"]] == ["the_one_eyed_guest"]
    assert out["items"][0]["version"] == "9.9"
    assert len(out["errors"]) == 7
    assert "no_such_story" in out["errors"][0] and "#6" in out["errors"][5]


def test_wrong_shapes_never_throw() -> None:
    out = _json(_LIB + """console.log(JSON.stringify(
  [null, [], {}, { items: 'x' }, { items: [] }].map(resolve)));""")
    assert all(r["items"] == [] and r["errors"] for r in out)


def test_only_first_four_valid_items_are_kept() -> None:
    out = _json(_LIB + """console.log(JSON.stringify(resolve({ items: [
  ok({ saga: 'census_of_the_dead' }), ok({ saga: 'saga_demo' }), ok({ story: 'the_one_eyed_guest' }),
  ok({ story: 'the_cartographers_confession' }), ok({ story: 'the_last_train' }),
] })));""")
    assert len(out["items"]) == 4
    assert out["items"][3]["id"] == "the_cartographers_confession"


def test_saga_with_problems_is_skipped() -> None:
    out = _json("""
import { buildSagaGraph } from './web/saga.js';
import { resolveShowcase } from './web/showcase.js';
const mk = (id) => ({ storyId: id, path: id + '.json', title: id, sagaId: 's', sagaTitle: null,
  chapterLabel: null, edges: [], sagaEndNodes: new Set(), endingCount: 1, author: '', version: '' });
const graph = buildSagaGraph([mk('a'), mk('b')]);
const entries = ['a', 'b'].map((id) => ({ path: id + '.json', story: { meta: { id, saga_id: 's' } } }));
console.log(JSON.stringify(resolveShowcase(
  { items: [{ saga: 's', date: '2026-11-23', teaser: 't', notes: 'n' }] }, entries, graph, new Map())));""")
    assert out["items"] == [] and "s" in out["errors"][0] and "problem" in out["errors"][0]


# The two-branch example saga, plus a progress builder.
_SAGA = _LIB.replace("import { resolveShowcase }", """import { emptyProgress } from './web/saga.js';
import { mapRows, sagaButton, latestSave, isFirstVisit, endingSlots, splitLibrary, parseLibraryInput } from './web/showcase.js';
import { resolveShowcase }""") + """
const saga = graph.sagas.get('saga_demo');
const prog = (o = {}) => ({ ...emptyProgress(), ...o });
const oneFinished = () => prog({ found: { saga_demo_ch1: new Set(['x']) }, seeds: new Set(['saga_demo_ch2a']) });
"""


def test_map_rows_branch_and_hide_unreached_names() -> None:
    rows = _json(_SAGA + "console.log(JSON.stringify(mapRows(graph, saga, oneFinished(), false)));")
    assert [[c["key"] for c in r] for r in rows] == [["1"], ["2A", "2B"], ["3"]]
    assert [[c["state"] for c in r] for r in rows] == [["finished"], ["ready", "locked"], ["locked"]]
    assert rows[1][1] == {"id": None, "key": "2B", "label": None, "state": "locked"}
    assert rows[1][0]["label"] == "2A — Chapter Two: The Far Bank"


def test_map_rows_debug_names_everything() -> None:
    rows = _json(_SAGA + "console.log(JSON.stringify(mapRows(graph, saga, oneFinished(), true)));")
    assert all(c["label"] and c["id"] for r in rows for c in r)
    assert [[c["state"] for c in r] for r in rows] == [["finished"], ["ready", "new"], ["new"]]


def test_saga_button_verbs() -> None:
    out = _json(_SAGA + """console.log(JSON.stringify([
  prog(),
  prog({ saves: new Set(['saga_demo_ch2a']) }),
  prog({ seeds: new Set(['saga_demo_ch2a']) }),
  prog({ found: { saga_demo_ch1: new Set(['x']) } }),
].map((p) => sagaButton(graph, saga, p))));""")
    assert [b["text"] for b in out] == [
        "Start: Chapter One: The Bridge", "Continue: 2A — Chapter Two: The Far Bank",
        "Start: 2A — Chapter Two: The Far Bank", "Replay: Chapter One: The Bridge"]
    assert out[1]["chapterId"] == "saga_demo_ch2a"


def test_latest_save() -> None:
    out = _json(_SAGA + """console.log(JSON.stringify([
  [{ id: 'a', timestamp: '2026-01-01T00:00:00Z' }, { id: 'b' }, { id: 'c', timestamp: '2026-05-01T00:00:00Z' }, { id: 'd', timestamp: 7 }],
  [],
  [{ id: 'b' }],
].map(latestSave)));""")
    assert out == ["c", None, "b"]


def test_first_visit() -> None:
    out = _json(_SAGA + """console.log(JSON.stringify([
  prog(), prog({ found: { a: new Set() } }), prog({ saves: new Set(['a']) }),
  prog({ seeds: new Set(['a']) }), prog({ found: { a: new Set(['x']) } }),
].map(isFirstVisit)));""")
    assert out == [True, True, False, False, False]


def test_ending_slots_ignore_stale_ids() -> None:
    out = _json(_SAGA + """console.log(JSON.stringify([
  endingSlots(['x', 'y', 'z'], ['y', 'gone', 'y']), endingSlots(['x'], null),
]));""")
    assert out == [[True, False, False], [False]]


def test_split_library_removes_featured_from_top_level_only() -> None:
    out = _json(_SAGA + """const split = splitLibrary(
  [{ path: 'a' }, { path: 'b' }, { path: 'c', category: 'horror' }], new Set(['a', 'c']));
console.log(JSON.stringify({ root: split.root.map((e) => e.path),
  folders: Object.fromEntries(Object.entries(split.folders).map(([k, v]) => [k, v.map((e) => e.path)])) }));""")
    assert out == {"root": ["b"], "folders": {"horror": ["c"]}}


def test_parse_library_input() -> None:
    out = _json(_SAGA + """console.log(JSON.stringify(
  ['r', '1', '4', '5', '9', '10', '0', 'i1', 'i 4', 'i0', 'i5', '12abc', 'x', '']
    .map((s) => parseLibraryInput(s, 4, 5))));""")
    assert out == [{"type": "resume"}, {"type": "feature", "index": 0}, {"type": "feature", "index": 3},
                   {"type": "list", "index": 0}, {"type": "list", "index": 4}, None, None,
                   {"type": "info", "index": 0}, {"type": "info", "index": 3}, None, None, None, None, None]


def test_parse_library_input_without_showcase() -> None:
    out = _json(_SAGA + "console.log(JSON.stringify(['1', 'i1'].map((s) => parseLibraryInput(s, 0, 5))));")
    assert out == [{"type": "list", "index": 0}, None]


# One fixture model: a branching saga and a single story.
_VIEW = """
import { resumeHtml, featuredHtml, readerFeaturedHtml } from './web/showcaseView.js';
const rows = [
  [{ id: 'saga_demo_ch1', key: '1', label: 'Chapter One: The Bridge', state: 'finished' }],
  [{ id: 'saga_demo_ch2a', key: '2A', label: '2A — Chapter Two: The Far Bank', state: 'ready' },
   { id: null, key: '2B', label: null, state: 'locked' }],
  [{ id: null, key: '3', label: null, state: 'locked' }],
];
const common = { date: '23 Nov 2026', version: '1.0', teaser: 'A bridge.', notes: 'First saga.', hasSave: false, hasWarnings: false };
const sagaItem = { ...common, kind: 'saga', id: 'saga_demo', path: 'a.json', title: 'The Last Ferry', summary: '4 chapters',
  pane: { type: 'saga', rows, button: { chapterId: 'saga_demo_ch2a', text: 'Start: 2A — Chapter Two: The Far Bank' } } };
const storyItem = { ...common, kind: 'story', id: 'guest', path: 'b.json', title: 'The One-Eyed Guest', summary: 'by Fable · 10–15 min',
  pane: { type: 'story', slots: [true, false, false], button: { text: 'Play' } } };
const model = (o = {}) => ({ resume: null, firstVisit: false, selected: 0, open: true, items: [sagaItem, storyItem], ...o });
"""


def test_terminal_showcase_open_saga() -> None:
    html = _run(_VIEW + "console.log(featuredHtml(model()));")
    assert "v1.0 · 23 Nov 2026 ▾" in html and "Teaser" in html and "Release notes" in html
    assert "· 2B — ???" in html and "The Skiff" not in html
    assert 'data-action="home-chapter" data-id="saga_demo_ch2a"' in html
    assert html.count('data-action="home-chapter"') == 2
    assert html.count('data-action="home-pick"') == 2 and "Start here" not in html


def test_closed_accordion_and_story_pane() -> None:
    html = _run(_VIEW + "console.log(featuredHtml(model({ selected: 1, open: false })));")
    assert "▸" in html and "Teaser" not in html
    assert html.count("✓ found") == 1 and html.count("???") == 2 and "Play" in html


def test_first_visit_marks_hero() -> None:
    out = _json(_VIEW + """console.log(JSON.stringify(
  [featuredHtml, readerFeaturedHtml].flatMap((f) =>
    [f(model({ firstVisit: true })), f(model({ firstVisit: true, selected: 1 }))])));""")
    assert [html.count(">Start here<") for html in out] == [2, 1, 2, 1]


def test_reader_showcase_semantics() -> None:
    html = _run(_VIEW + "console.log(readerFeaturedHtml(model()));")
    assert 'aria-pressed="true"' in html and 'aria-expanded="true"' in html
    assert 'aria-controls="r-showcase-acc"' in html and "Chapter 3, not yet reached" in html
    assert '<section class="r-showcase-pane" aria-labelledby="r-showcase-title">' in html
    assert "2A — Chapter Two: The Far Bank, ready to start" in html
    closed = _run(_VIEW + "console.log(readerFeaturedHtml(model({ selected: 1, open: false })));")
    assert 'id="r-showcase-acc" hidden' in closed and "1 of 3 endings found" in closed


def test_hostile_text_is_escaped() -> None:
    out = _json(_VIEW + """const bad = '<img src=x onerror=1> "q"';
const hostile = { ...sagaItem, title: bad, teaser: bad, notes: bad, version: bad, summary: bad };
const m = model({ items: [hostile], resume: { label: bad } });
console.log(JSON.stringify([featuredHtml(m), readerFeaturedHtml(m), resumeHtml(m, false), resumeHtml(m, true)]));""")
    for html in out:
        assert "<img" not in html and "&lt;img" in html and '"q"' not in html


def test_resume_bar() -> None:
    out = _json(_VIEW + """const m = model({ resume: { label: 'The Last Train' } });
console.log(JSON.stringify([resumeHtml(model(), false), resumeHtml(m, false), resumeHtml(m, true)]));""")
    assert out[0] == ""
    for bar in out[1:]:
        assert 'data-action="home-resume"' in bar and "The Last Train" in bar


def test_no_items_renders_nothing() -> None:
    out = _json(_VIEW + """console.log(JSON.stringify(
  [featuredHtml(model({ items: [] })), readerFeaturedHtml(model({ items: [] }))]));""")
    assert out == ["", ""]


APP = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "style.css").read_text(encoding="utf-8")


def test_app_wires_the_showcase() -> None:
    assert 'from "./showcase.js"' in APP and 'from "./showcaseView.js"' in APP
    assert 'fetch("web/showcase.json")' in APP
    for action in ("home-resume", "home-pick", "home-tag", "home-play", "home-chapter"):
        assert f"action === '{action}'" in APP
    assert "parseLibraryInput(" in APP and "homeSelected = 0" in APP


def test_page_keys_do_not_swallow_a_zero_inside_a_number() -> None:
    # With picks numbered first, the list reaches 10 sooner; "0" is "first page" only on an empty prompt.
    assert "if (key === '0' && !pendingInput)" in APP


def test_showcase_styles_stack_on_narrow_screens() -> None:
    assert ".showcase-split" in CSS and "max-width: 600px" in CSS
    assert "grid-template-columns: 1fr 1.25fr" in CSS


def _reader_picker() -> str:
    return APP[APP.index("function renderAccessiblePicker("):APP.index("function renderAccessibleFolder(")]


def test_reader_picker_shows_showcase_and_manages_focus() -> None:
    body = _reader_picker()
    assert "readerFeaturedHtml(" in body and "resumeHtml(" in body
    assert "libraryMenu()" in body and "homeFocus" in body and "startTypewriter" not in body


def test_reader_paging_keeps_focus_in_the_list_and_library_visits_reset_it() -> None:
    assert _reader_picker().count("homeFocus = '.r-story-btn'") == 2
    assert "homeFocus = null;" in APP[APP.index("function renderLibrary("):APP.index("function toggleTypewriter(")]


def test_reader_showcase_styles() -> None:
    assert ".reader-screen .r-showcase-split" in CSS
    assert ".reader-screen .r-showcase-pick" in CSS and "min-height: 44px" in CSS[CSS.index(".reader-screen .r-showcase-resume"):]


def test_committed_showcase_text_names_no_hidden_chapter() -> None:
    # The map hides chapters the player has not reached; the copy beside it must not name them.
    out = _json(_LIB + """const raw = JSON.parse(fs.readFileSync('web/showcase.json','utf8'));
console.log(JSON.stringify(resolve(raw).items.filter((i) => i.kind === 'saga').map((i) => {
  const saga = graph.sagas.get(i.id);
  return { text: i.teaser + ' ' + i.notes, saga: saga.title,
    hidden: graph.chaptersOf(saga).filter((c) => c.storyId !== saga.entry).map((c) => c.title) };
})));""")
    leaks = []
    for item in out:
        for title in item["hidden"]:
            name = title.split(": ", 1)[-1]
            if name == item["saga"]:
                continue
            if name.removeprefix("The ").lower() in item["text"].lower():
                leaks.append(name)
    assert leaks == []


def test_terminal_showcase_buttons_keep_native_space_and_enter() -> None:
    keys = APP[APP.index("document.addEventListener('keydown'"):APP.index("// --- Mobile keyboard capture ---")]
    assert """closest?.('button[data-action^="home-"]')""" in keys
    assert "if (onHomeButton && !pendingInput && key === ' ') return;" in keys
    assert "if (onHomeButton && pendingInput) e.preventDefault();" in keys


def test_library_prompt_stays_on_screen_below_the_showcase() -> None:
    # The showcase pushes the footer past a laptop viewport, so typed input needs a pinned line.
    body = APP[APP.index("function renderPicker() {"):APP.index("function renderFolder(folderName) {")]
    assert 'class="terminal-prompt-line library-prompt"' in body
    # A sibling of the footer: sticky inside the footer could never rise above it.
    assert """'</div></div>' +\n    '<div class="terminal-prompt-line library-prompt"></div>'""" in body.replace("\r", "")
    rule = CSS[CSS.index(".library-prompt"):]
    assert "position: sticky; bottom: 0;" in rule[:rule.index("}")]
