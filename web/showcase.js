// Pure logic for the library's curated showcase (web/showcase.json). No DOM, no storage.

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
