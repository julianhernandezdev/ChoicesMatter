"""
Tests for who may end a Discord group-vote game: canEnd in discord/session.mjs.
The host can, and so can a member with Manage Messages in the channel, so a game
nobody plays can't hold the channel's only slot. Run via Node.js subprocess like
tests/test_discord_bot.py; no discord.js or bot token is needed. bot.mjs (which
imports discord.js) passes memberPermissions?.has(ManageMessages) as isModerator
and is not loaded here.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_PRELUDE = """
import * as S from './discord/session.mjs';

const story = (meta = {}) => ({
  meta: { id: 't', title: 'Test', start_node: 'a', ...meta },
  nodes: {
    a: { text: 'Start', choices: [{ label: 'Left', next: 'b' }, { label: 'Right', next: 'b' }] },
    b: { text: 'Done', choices: [], is_ending: true, ending_type: 'good' },
  },
});
const make = (meta) => S.createSession({ entry: { story: story(meta) }, hostId: 'host', id: 's1' });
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


def test_moderator_can_end_a_game_someone_else_started() -> None:
    got = _run("out(S.canEnd(make(), 'moderator', true));")
    assert got is True


def test_moderator_can_end_a_game_held_in_the_warnings_phase() -> None:
    # Only the host can press Begin, so without the host this game never moves.
    got = _run("""
const s = make({ warnings: ['Spoilers'] });
out([s.phase, S.canEnd(s, 'moderator', true)]);
""")
    assert got == ["warnings", True]


def test_moderator_can_end_a_game_held_by_the_manual_close_rule() -> None:
    # A manual vote only closes when the host presses Close now.
    got = _run("""
const s = make();
S.updateSettings(s, { mode: 'manual' });
S.castVote(s, 'member', 0, 0);
out([s.settings.mode, S.canEnd(s, 'moderator', true)]);
""")
    assert got == ["manual", True]


def test_member_without_the_permission_still_cannot_end_someone_elses_game() -> None:
    # undefined is what memberPermissions?.has(...) gives when Discord sends no permissions.
    got = _run("""
const s = make({ warnings: ['Spoilers'] });
out([S.canEnd(s, 'member', false), S.canEnd(s, 'member', undefined)]);
""")
    assert got == [False, False]


def test_host_can_still_end_their_own_game() -> None:
    got = _run("const s = make(); out([S.canEnd(s, 'host', false), S.canEnd(s, 'host', undefined)]);")
    assert got == [True, True]
