// Turns a session into plain message data. No discord.js here.
import { sessionView, tally } from "./session.mjs";

export const ENDING_COLORS = { good: 0x57f287, bad: 0xed4245, neutral: 0xfee75c };
export const SCENE_COLOR = 0x5865f2;
export const TRUNCATED = "… *(cut off)*";
const REDACTED = "[REDACTED ██████]";

// Discord limits (embed title, description, field value).
const TITLE_MAX = 256;
const DESCRIPTION_MAX = 4096;
const FIELD_MAX = 1024;
const MAX_CHOICE_BUTTONS = 20; // four rows of five; the fifth row holds host controls

export function clamp(text, max) {
  return text.length <= max ? text : text.slice(0, max - TRUNCATED.length) + TRUNCATED;
}

// Text segments from the engine, as Discord Markdown. Corruption renders clean.
export function plain(value) {
  const text = Array.isArray(value)
    ? value.map((s) => (typeof s === "string" ? s : s.text)).join("")
    : String(value);
  return escapeMarkdown(text.replaceAll("{pause}", ""));
}

export function escapeMarkdown(text) {
  return text.replace(/[\\*_~`|[\]]/g, "\\$&").replace(/^(\s*)([#>-])/gm, "$1\\$2");
}

function _italic(text) {
  return text.split("\n").map((line) => (line.trim() ? `*${line.trim()}*` : line)).join("\n");
}

function _label(choice) {
  return choice.obfuscated ? REDACTED : escapeMarkdown(choice.label);
}

function _votes(n) {
  return `${n} ${n === 1 ? "vote" : "votes"}`;
}

export function describeSettings({ mode, seconds, quorum, visibility }) {
  const rule = mode === "timer" ? `closes after ${seconds}s`
    : mode === "quorum" ? `closes at ${quorum} voters`
    : "host closes";
  return `${rule} · ${visibility === "live" ? "live counts" : "counts hidden"}`;
}

export function renderScene(session) {
  const view = sessionView(session);
  const ended = view.isEnding;
  const overlayText = (o) => _italic(plain(o.text));
  const insetText = (i) => _italic(plain(i.text));
  const blocks = [];

  if (session.run.currentScene) blocks.push(`**— ${escapeMarkdown(session.run.currentScene)} —**`);
  blocks.push(...view.insets.before.map(insetText));
  blocks.push(plain(view.node.text));
  blocks.push(...view.insets.after.map(insetText));

  const counts = ended ? [] : tally(session);
  if (ended) {
    blocks.push(...view.overlays.before.map(overlayText), ...view.overlays.after.map(overlayText));
  } else {
    blocks.push(...view.overlays.before.map(overlayText));
    blocks.push(view.choices.map((c, i) => `**${i + 1}.** ${_label(c)}`).join("\n"));
    blocks.push(...view.overlays.after.map(overlayText));
  }

  const live = session.settings.visibility === "live";
  const buttons = ended ? [] : view.choices.slice(0, MAX_CHOICE_BUTTONS).map((_, index) => ({
    index,
    label: live ? `${index + 1} · ${_votes(counts[index])}` : `${index + 1}`,
  }));

  return {
    title: clamp(session.run.story.meta.title, TITLE_MAX),
    description: clamp(blocks.join("\n\n"), DESCRIPTION_MAX),
    footer: ended ? "The end" : `${session.votes.size} voted · ${describeSettings(session.settings)}`,
    color: ended ? ENDING_COLORS[view.node.ending_type] ?? ENDING_COLORS.neutral : SCENE_COLOR,
    buttons,
  };
}

export function renderWarnings(session) {
  const meta = session.run.story.meta;
  return {
    title: clamp(meta.title, TITLE_MAX),
    description: clamp(
      `**Content warnings**\n${meta.warnings.map((w) => `• ${escapeMarkdown(w)}`).join("\n")}`,
      DESCRIPTION_MAX,
    ),
    footer: "Waiting for the host to begin",
    color: ENDING_COLORS.neutral,
    buttons: [],
  };
}

// The text added to a scene's message once its vote closes: always the full split.
export function renderResult({ view, counts, winner, tied }) {
  // Labels share the field evenly, leaving room for the heading and tie note.
  const labelMax = Math.floor((FIELD_MAX - 200) / (view.choices.length + 1)) - 24;
  const label = (i) => clamp(_label(view.choices[i]), Math.max(labelMax, TRUNCATED.length));
  const lines = [`**Chosen:** ${winner + 1}. ${label(winner)}`];
  lines.push(...counts.map((n, i) => `${i + 1}. ${label(i)}: ${_votes(n)}`));
  if (tied) lines.push(`Tie between ${tied.map((i) => i + 1).join(" and ")}, picked at random.`);
  return clamp(lines.join("\n"), FIELD_MAX);
}
