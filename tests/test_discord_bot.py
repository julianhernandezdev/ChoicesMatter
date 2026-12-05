"""
Tests for the pure modules of the Discord group-vote spike (discord/*.mjs),
run via Node.js subprocess. None of them import discord.js, so no npm install
or bot token is needed.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PRELUDE = """
import * as S from './discord/session.mjs';
import * as R from './discord/render.mjs';
import * as L from './discord/library.mjs';

const story = (over = {}) => ({
  meta: { id: 't', title: 'Test', start_node: 'a', ...(over.meta || {}) },
  nodes: over.nodes || {
    a: { text: 'Start', choices: [
      { label: 'Left', next: 'b', sets: { went_left: true } },
      { label: 'Right', next: 'c' },
      { label: 'Hidden', next: 'c', requires: { key: true } },
    ] },
    b: { text: 'Middle {went_left?left|none}', choices: [{ label: 'On', next: 'c' }] },
    c: { text: 'Done', choices: [], is_ending: true, ending_type: 'good' },
  },
});
const make = (over, opts = {}) =>
  S.createSession({ entry: { story: story(over) }, hostId: 'host', id: 's1', ...opts });
const out = (v) => console.log(JSON.stringify(v));
"""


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


# ---------------------------------------------------------------------------
# session: setup and voting
# ---------------------------------------------------------------------------

def test_defaults() -> None:
    got = _run("const s = make(); out([s.phase, s.settings]);")
    assert got == ["voting", {"mode": "timer", "seconds": 60, "quorum": 3, "visibility": "live"}]


def test_warnings_phase_blocks_votes_until_begin() -> None:
    got = _run("""
const s = make({ meta: { warnings: ['x'] } });
const before = [s.phase, S.castVote(s, 'u', 0, 0).ok];
S.begin(s);
out([before, s.phase, S.castVote(s, 'u', 0, 0).ok]);
""")
    assert got == [["warnings", False], "voting", True]


def test_vote_can_be_changed_and_counts_once_per_user() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0); S.castVote(s, 'u', 1, 0); S.castVote(s, 'v', 1, 0);
out([S.tally(s), s.votes.size]);
""")
    assert got == [[0, 2], 2]


def test_stale_round_and_hidden_choice_rejected() -> None:
    got = _run("""
const s = make();
out([S.castVote(s, 'u', 0, 7).ok, S.castVote(s, 'u', 2, 0).ok, S.castVote(s, 'u', -1, 0).ok, s.votes.size]);
""")
    assert got == [False, False, False, 0]


def test_close_advances_run_and_applies_sets() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0);
const r = S.closeVote(s);
out([r.winner, r.tied, r.counts, s.run.nodeId, s.run.state.went_left, s.round, s.votes.size, s.phase]);
""")
    assert got == [0, None, [1, 0], "b", True, 1, 0, "voting"]


def test_close_with_no_votes_does_nothing() -> None:
    got = _run("const s = make(); out([S.closeVote(s), s.run.nodeId, s.round]);")
    assert got == [None, "a", 0]


def test_close_cannot_happen_twice_for_one_round() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0);
S.closeVote(s);
out([S.closeVote(s), s.run.nodeId]);
""")
    assert got == [None, "b"]


def test_tie_is_broken_by_injected_random() -> None:
    got = _run("""
const play = (n) => {
  const s = make(undefined, { random: () => n });
  S.castVote(s, 'u', 0, 0); S.castVote(s, 'v', 1, 0);
  const r = S.closeVote(s);
  return [r.winner, r.tied, s.run.nodeId];
};
out([play(0), play(0.999)]);
""")
    assert got == [[0, [0, 1], "b"], [1, [0, 1], "c"]]


def test_reaching_ending_ends_session() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 1, 0); S.closeVote(s);
out([s.phase, S.castVote(s, 'u', 0, 1).ok]);
""")
    assert got == ["ended", False]


def test_player_name_uses_story_default() -> None:
    got = _run("""
out([make({ meta: { name_default: 'Officer' } }).run.state.player_name, make().run.state.player_name]);
""")
    assert got == ["Officer", "Felix"]


# ---------------------------------------------------------------------------
# session: close rules and settings
# ---------------------------------------------------------------------------

def test_quorum_closes_only_in_quorum_mode() -> None:
    got = _run("""
const s = make();
S.updateSettings(s, { quorum: 2 });
const timer = [S.castVote(s, 'u', 0, 0).closeNow, S.castVote(s, 'v', 0, 0).closeNow];
const t = make();
S.updateSettings(t, { mode: 'quorum', quorum: 2 });
const quorum = [S.castVote(t, 'u', 0, 0).closeNow, S.castVote(t, 'u', 1, 0).closeNow, S.castVote(t, 'v', 0, 0).closeNow];
out([timer, quorum]);
""")
    assert got == [[False, False], [False, False, True]]


def test_switching_to_met_quorum_closes_at_once() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0); S.castVote(s, 'v', 0, 0);
out(S.updateSettings(s, { mode: 'quorum', quorum: 2 }));
""")
    assert got == {"ok": True, "closeNow": True, "restartTimer": True}


def test_visibility_change_keeps_votes_and_timer() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0);
const r = S.updateSettings(s, { visibility: 'hidden' });
out([r, s.settings.visibility, s.votes.size]);
""")
    assert got == [{"ok": True, "closeNow": False, "restartTimer": False}, "hidden", 1]


def test_invalid_settings_rejected_unchanged() -> None:
    got = _run("""
const s = make();
const bad = [{ mode: 'x' }, { seconds: 5 }, { quorum: 99 }, { visibility: 'x' }, { other: 1 }]
  .map((p) => S.updateSettings(s, p).ok);
out([bad, s.settings.mode, s.settings.seconds]);
""")
    assert got == [[False] * 5, "timer", 60]


_FAKE_CLOCK = """
const pending = new Map(); let n = 0; const fired = [];
const clock = {
  set: (fn, ms) => { pending.set(++n, { fn, ms }); return n; },
  clear: (h) => pending.delete(h),
};
const fire = () => { const [h, t] = [...pending][0]; pending.delete(h); t.fn(); };
"""


def test_timer_starts_once_and_restarts_on_demand() -> None:
    got = _run(_FAKE_CLOCK + """
const s = make();
const t = S.createVoteTimer(s, () => fired.push(1), clock);
t.sync(); t.sync();
const a = [pending.size, n];
S.updateSettings(s, { seconds: 120 });
t.restart();
out([a, pending.size, n, [...pending.values()][0].ms]);
""")
    assert got == [[1, 1], 1, 2, 120000]


def test_expired_timer_can_be_rearmed_by_next_sync() -> None:
    got = _run(_FAKE_CLOCK + """
const s = make();
const t = S.createVoteTimer(s, () => fired.push(1), clock);
t.sync(); fire();
const idle = pending.size;
t.sync();
out([fired.length, idle, pending.size]);
""")
    assert got == [1, 0, 1]


def test_timer_off_in_manual_mode_and_after_ending() -> None:
    got = _run(_FAKE_CLOCK + """
const s = make();
const t = S.createVoteTimer(s, () => {}, clock);
t.sync();
S.updateSettings(s, { mode: 'manual' }); t.restart();
const manual = pending.size;
S.updateSettings(s, { mode: 'timer' }); s.phase = 'ended'; t.sync();
out([manual, pending.size]);
""")
    assert got == [0, 0]


# ---------------------------------------------------------------------------
# render
# ---------------------------------------------------------------------------

def test_live_scene_shows_counts_and_numbers() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 0, 0);
const m = R.renderScene(s);
out([m.buttons.map((b) => b.label), m.description.includes('Left'), m.description.includes('Hidden'), m.footer]);
""")
    labels, has_left, has_hidden, footer = got
    assert labels == ["1 · 1 vote", "2 · 0 votes"]
    assert has_left and not has_hidden
    assert "60s" in footer and "live" in footer.lower() and "1 voted" in footer


def test_hidden_scene_shows_no_counts() -> None:
    got = _run("""
const s = make();
S.updateSettings(s, { visibility: 'hidden' });
S.castVote(s, 'u', 0, 0);
const m = R.renderScene(s);
out([m.buttons.map((b) => b.label), m.footer, m.description]);
""")
    labels, footer, description = got
    assert labels == ["1", "2"]
    assert "1 voted" in footer and "hidden" in footer.lower()
    assert "1 vote" not in description


def test_footer_names_each_close_rule() -> None:
    got = _run("""
const s = make();
S.updateSettings(s, { mode: 'manual' }); const a = R.renderScene(s).footer;
S.updateSettings(s, { mode: 'quorum', quorum: 4 }); const b = R.renderScene(s).footer;
out([a, b]);
""")
    assert "host closes" in got[0].lower()
    assert "4 voters" in got[1]


def test_obfuscated_label_never_rendered() -> None:
    got = _run("""
const s = make({ nodes: {
  a: { text: 'x', choices: [{ label: 'SECRET', next: 'b', obfuscated: true }] },
  b: { text: 'y', choices: [] },
} });
const open = R.renderScene(s).description;
S.castVote(s, 'u', 0, 0);
const r = S.closeVote(s);
out([open, R.renderResult(r)]);
""")
    assert all("SECRET" not in text and "REDACTED" in text for text in got)


def test_text_is_flattened_escaped_and_substituted() -> None:
    got = _run("""
const s = make({ meta: { name_default: 'Ann' }, nodes: {
  a: { text: 'Hi {player_name}{pause} *x* {corrupt:0.8}gone{/corrupt}', scene: 'Dock',
       insets: [{ text: 'SYS', position: 'before' }],
       overlays: [{ text: 'whisper', position: 'after' }],
       choices: [{ label: 'a_b', next: 'a' }] },
} });
out(R.renderScene(s));
""")
    d = got["description"]
    assert "Hi Ann \\*x\\* gone" in d
    assert "{pause}" not in d and "corrupt" not in d
    assert "Dock" in d and "a\\_b" in d
    assert d.index("SYS") < d.index("Hi Ann") < d.index("a\\_b") < d.index("whisper")


def test_ending_has_no_buttons_and_type_colour() -> None:
    got = _run("""
const s = make();
S.castVote(s, 'u', 1, 0); S.closeVote(s);
const m = R.renderScene(s);
out([m.buttons, m.color === R.ENDING_COLORS.good, m.footer]);
""")
    assert got[0] == [] and got[1] is True
    assert "end" in got[2].lower()


def test_result_reports_split_and_tie() -> None:
    got = _run("""
const s = make(undefined, { random: () => 0 });
S.updateSettings(s, { visibility: 'hidden' });
S.castVote(s, 'u', 0, 0); S.castVote(s, 'v', 1, 0);
out(R.renderResult(S.closeVote(s)));
""")
    assert "Left" in got and "Right" in got
    assert "tie" in got.lower() and "random" in got.lower()


def test_long_text_is_clamped() -> None:
    got = _run("""
const s = make({ nodes: { a: { text: 'x'.repeat(9000), choices: [{ label: 'y'.repeat(3000), next: 'a' }] } } });
const m = R.renderScene(s);
S.castVote(s, 'u', 0, 0);
out([m.description.length, R.renderResult(S.closeVote(s)).length]);
""")
    assert got[0] <= 4096 and got[1] <= 1024


# ---------------------------------------------------------------------------
# library, plus every real node renders within Discord's limits
# ---------------------------------------------------------------------------

def test_library_excludes_saga_chapters() -> None:
    got = _run("""
const lib = L.loadLibrary('.');
out([lib.length, lib.filter((e) => e.story.meta.saga_id).length, new Set(lib.map((e) => e.id)).size === lib.length]);
""")
    assert got[0] > 0 and got[1] == 0 and got[2] is True


def test_search_matches_title_and_caps_results() -> None:
    got = _run("""
const lib = Array.from({ length: 40 }, (_, i) => ({ id: 'id' + i, title: 'Story ' + i }));
out([L.searchLibrary(lib, '').length, L.searchLibrary(lib, 'STORY 39').map((e) => e.id)]);
""")
    assert got == [25, ["id39"]]


def test_every_listed_node_fits_discord_limits() -> None:
    got = _run("""
const bad = []; let nodes = 0;
for (const entry of L.loadLibrary('.')) {
  for (const nodeId of Object.keys(entry.story.nodes)) {
    const s = S.createSession({ entry, hostId: 'h', id: 's' });
    s.run.nodeId = nodeId; s.phase = 'voting';
    const m = R.renderScene(s);
    nodes++;
    const total = m.title.length + m.description.length + m.footer.length;
    if (m.title.length > 256 || m.description.length > 4096 || total > 6000 || m.buttons.length > 20
        || m.description.endsWith(R.TRUNCATED)) bad.push([entry.id, nodeId]);
  }
}
out([nodes > 0, bad]);
""")
    assert got == [True, []]
