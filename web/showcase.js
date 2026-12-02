// Pure logic for the library's curated showcase (web/showcase.json). No DOM, no storage.

import { chapterLabelText } from "./saga.js";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MAX_ITEMS = 4;

// "2026-11-23" -> "23 Nov 2026", from the string's own parts so no time zone can shift it.
export function formatDate(iso) {
  const match = typeof iso === "string" ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso) : null;
  if (!match) return null;
  const [year, month, day] = match.slice(1).map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  const roundTrips = date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  return roundTrips ? `${day} ${MONTHS[month - 1]} ${year}` : null;
}

function isText(value) {
  return typeof value === "string" && value.trim() !== "";
}

// The story or saga an item names: {kind, id, path, title, version}, or a string saying why not.
function findTarget(item, entries, graph, duplicates) {
  if (isText(item.saga) === isText(item.story)) return "needs exactly one of 'saga' or 'story'";
  const usable = entries.filter((entry) => !duplicates.has(entry.path));
  if (isText(item.saga)) {
    const saga = graph.sagas.get(item.saga);
    if (!saga) return "unknown saga";
    if (saga.problems.length) return "saga has problems: " + saga.problems[0];
    const entry = usable.find((e) => e.path === graph.chapter(saga.entry || saga.chapters[0]).path);
    if (!entry) return "saga entry chapter is not in the library";
    return { kind: "saga", id: saga.sagaId, path: entry.path, title: saga.title, version: entry.story.meta.version };
  }
  const entry = usable.find((e) => e.story.meta?.id === item.story);
  if (!entry) return "unknown story";
  if (entry.story.meta.saga_id) return "is a saga chapter; list its saga instead";
  return { kind: "story", id: item.story, path: entry.path, title: entry.story.meta.title, version: entry.story.meta.version };
}

// raw is the parsed showcase.json. Never throws: bad items are skipped and named in errors.
export function resolveShowcase(raw, entries, graph, duplicates) {
  const items = [];
  const errors = [];
  if (!raw || !Array.isArray(raw.items)) {
    return { items, errors: ["showcase.json must be an object with an 'items' list"] };
  }
  if (!raw.items.length) errors.push("showcase.json has no items");
  const seen = new Set();
  raw.items.forEach((item, position) => {
    if (items.length >= MAX_ITEMS) return;
    const isObject = !!item && typeof item === "object" && !Array.isArray(item);
    const name = isObject ? item.saga || item.story : null;
    const skip = (reason) => errors.push(`showcase item #${position + 1}${name ? ` '${name}'` : ""}: ${reason}`);
    if (!isObject) return skip("is not an object");
    const target = findTarget(item, entries, graph, duplicates);
    if (typeof target === "string") return skip(target);
    const date = formatDate(item.date);
    if (!date) return skip("'date' must be a real date written YYYY-MM-DD");
    if (!isText(item.teaser)) return skip("'teaser' is required");
    if (!isText(item.notes)) return skip("'notes' is required");
    const key = `${target.kind}:${target.id}`;
    if (seen.has(key)) return skip("is listed twice");
    seen.add(key);
    items.push({
      ...target,
      title: target.title || target.id,
      version: String(isText(item.version) ? item.version : target.version || ""),
      date,
      teaser: item.teaser,
      notes: item.notes,
    });
  });
  return { items, errors };
}

// The saga home precedence for a chapter the player can see: save, then seed, then gallery.
function chapterState(id, progress) {
  if (progress.saves.has(id)) return "active";
  if (progress.seeds.has(id)) return "ready";
  return progress.found[id]?.size ? "finished" : "new";
}

// One row per saga depth, branches side by side. A chapter the player has not reached carries
// neither its id nor its name, so neither can end up in the page.
export function mapRows(graph, saga, progress, debug) {
  const reached = new Set(graph.reached(saga, progress));
  const rows = new Map();
  for (const info of graph.chaptersOf(saga)) {
    const id = info.storyId;
    const depth = graph.depth(id) ?? 0;
    const key = info.chapterLabel || String(depth + 1);
    const cell = debug || reached.has(id)
      ? { id, key, label: chapterLabelText(info), state: chapterState(id, progress) }
      : { id: null, key, label: null, state: "locked" };
    if (!rows.has(depth)) rows.set(depth, []);
    rows.get(depth).push(cell);
  }
  return [...rows.keys()].sort((a, b) => a - b).map((depth) => rows.get(depth));
}

// The pane button: the saga home's default chapter, with a verb that says what pressing it does.
export function sagaButton(graph, saga, progress) {
  const chapterId = graph.defaultChapter(saga, progress);
  const state = chapterState(chapterId, progress);
  const verb = state === "active" ? "Continue" : state === "finished" ? "Replay" : "Start";
  return { chapterId, text: `${verb}: ${chapterLabelText(graph.chapter(chapterId))}` };
}

// saves: [{id, timestamp}]. The most recently written one; undated saves rank last.
export function latestSave(saves) {
  const stamp = (save) => (typeof save.timestamp === "string" ? save.timestamp : "");
  let best = null;
  for (const save of saves) {
    if (!best || stamp(save) > stamp(best)) best = save;
  }
  return best ? best.id : null;
}

export function isFirstVisit(progress) {
  return !progress.saves.size && !progress.seeds.size &&
    Object.values(progress.found).every((found) => !found.size);
}

// One slot per ending the story has now, found ones first. Ids the story dropped are not counted.
export function endingSlots(endingIds, foundIds) {
  const found = new Set(Array.isArray(foundIds) || foundIds instanceof Set ? foundIds : []);
  const count = endingIds.filter((id) => found.has(id)).length;
  return endingIds.map((_, index) => index < count);
}

// The numbered list: featured entries leave the top level, folders keep everything.
export function splitLibrary(visible, featuredPaths) {
  const root = [];
  const folders = {};
  for (const entry of visible) {
    if (entry.category) (folders[entry.category] ||= []).push(entry);
    else if (!featuredPaths.has(entry.path)) root.push(entry);
  }
  return { root, folders };
}

// Library-screen input, already trimmed and lower-cased. Picks take 1..featuredCount and the
// list's current page follows on from there.
export function parseLibraryInput(input, featuredCount, pageLength) {
  if (input === "r") return { type: "resume" };
  const info = /^i\s*(\d+)$/.exec(input);
  if (info) {
    const index = Number(info[1]) - 1;
    return index >= 0 && index < featuredCount ? { type: "info", index } : null;
  }
  if (!/^\d+$/.test(input)) return null;
  const index = Number(input) - 1;
  if (index < 0) return null;
  if (index < featuredCount) return { type: "feature", index };
  const listIndex = index - featuredCount;
  return listIndex < pageLength ? { type: "list", index: listIndex } : null;
}
