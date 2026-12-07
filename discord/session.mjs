// One group-vote game: votes, close rules and advancing the run. No discord.js here.
import { createRun, currentView, advance, resolvePlayerName } from "../web/engine.js";

export const MODES = ["timer", "manual", "quorum"];
export const TIMER_OPTIONS = [30, 60, 120, 300];
export const QUORUM_OPTIONS = [2, 3, 4, 5];
export const VISIBILITY_OPTIONS = ["live", "hidden"];

const _ALLOWED = {
  mode: MODES,
  seconds: TIMER_OPTIONS,
  quorum: QUORUM_OPTIONS,
  visibility: VISIBILITY_OPTIONS,
};

export function createSession({ entry, hostId, id, random = Math.random }) {
  const meta = entry.story.meta;
  const player_name = resolvePlayerName("", meta.name_default, "");
  const session = {
    id,
    hostId,
    random,
    run: createRun(entry, null, { player_name }),
    settings: { mode: "timer", seconds: 60, quorum: 3, visibility: "live" },
    votes: new Map(),
    round: 0,
    phase: "warnings",
  };
  if (!meta.warnings?.length) begin(session);
  return session;
}

export function begin(session) {
  if (session.phase !== "warnings") return false;
  session.phase = currentView(session.run).isEnding ? "ended" : "voting";
  return true;
}

// The host can end the game, and so can a moderator: bot.mjs passes whether the
// member has Manage Messages in the channel. Anything but true counts as no.
export function canEnd(session, userId, isModerator) {
  return userId === session.hostId || isModerator === true;
}

export function sessionView(session) {
  return currentView(session.run);
}

export function tally(session) {
  const counts = sessionView(session).choices.map(() => 0);
  for (const index of session.votes.values()) counts[index] += 1;
  return counts;
}

function _quorumMet(session) {
  return session.phase === "voting" &&
    session.settings.mode === "quorum" &&
    session.votes.size >= session.settings.quorum;
}

export function castVote(session, userId, index, round) {
  if (session.phase !== "voting" || round !== session.round) {
    return { ok: false, reason: "That vote is already closed.", closeNow: false };
  }
  if (!Number.isInteger(index) || !sessionView(session).choices[index]) {
    return { ok: false, reason: "That choice isn't available.", closeNow: false };
  }
  session.votes.set(userId, index);
  return { ok: true, closeNow: _quorumMet(session) };
}

// Applies a settings patch to the open vote. Votes are always kept.
export function updateSettings(session, patch) {
  const valid = Object.entries(patch).every(
    ([key, value]) => Object.hasOwn(_ALLOWED, key) && _ALLOWED[key].includes(value),
  );
  if (!valid) return { ok: false, closeNow: false, restartTimer: false };
  Object.assign(session.settings, patch);
  return {
    ok: true,
    closeNow: _quorumMet(session),
    restartTimer: "mode" in patch || "seconds" in patch,
  };
}

// Closes the open vote and advances the run. Returns null when there is nothing to
// close (no votes, or not voting). Synchronous, and it bumps `round`, so a second
// close of the same vote finds no votes.
export function closeVote(session) {
  if (session.phase !== "voting" || session.votes.size === 0) return null;
  const view = sessionView(session);
  const counts = tally(session);
  const best = Math.max(...counts);
  const leaders = counts.flatMap((count, index) => (count === best ? [index] : []));
  const winner = leaders[Math.floor(session.random() * leaders.length)];
  const result = {
    view,
    counts,
    winner,
    tied: leaders.length > 1 ? leaders : null,
  };
  advance(session.run, winner);
  session.votes.clear();
  session.round += 1;
  session.phase = currentView(session.run).isEnding ? "ended" : "voting";
  return result;
}

// The countdown for timer mode. `sync` arms it if it should be running and isn't;
// after it expires it stays off until the next `sync` or `restart`.
export function createVoteTimer(session, onExpire, clock = { set: setTimeout, clear: clearTimeout }) {
  let handle = null;
  const stop = () => {
    if (handle !== null) clock.clear(handle);
    handle = null;
  };
  const sync = () => {
    if (session.phase !== "voting" || session.settings.mode !== "timer") return stop();
    if (handle !== null) return;
    handle = clock.set(() => {
      handle = null;
      onExpire();
    }, session.settings.seconds * 1000);
  };
  const restart = () => {
    stop();
    sync();
  };
  return { sync, restart, stop, running: () => handle !== null };
}
