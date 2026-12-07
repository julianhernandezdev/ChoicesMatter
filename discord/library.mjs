// Stories the bot offers: everything in web/stories.json except saga chapters.
import { readFileSync } from "node:fs";
import { join } from "node:path";

const AUTOCOMPLETE_MAX = 25;

export function loadLibrary(root) {
  const read = (path) => JSON.parse(readFileSync(join(root, path), "utf-8"));
  const byId = new Map();
  for (const { path } of read("web/stories.json").stories) {
    let story;
    try {
      story = read(path);
    } catch (error) {
      console.warn(`Skipping ${path}: ${error.message}`);
      continue;
    }
    const meta = story.meta;
    if (!meta?.id || !story.nodes?.[meta.start_node] || meta.saga_id || byId.has(meta.id)) continue;
    // A choice that leads to a missing node would break the game when its vote closes.
    const missing = Object.values(story.nodes).flatMap((node) => node?.choices ?? [])
      .map((choice) => choice?.next).filter((next) => !Object.hasOwn(story.nodes, next));
    if (missing.length) {
      console.warn(`Skipping ${path}: a choice references nonexistent node '${missing[0]}'`);
      continue;
    }
    byId.set(meta.id, { id: meta.id, title: meta.title, path, story });
  }
  return [...byId.values()].sort((a, b) => a.title.localeCompare(b.title));
}

export function searchLibrary(library, query) {
  const needle = String(query).trim().toLowerCase();
  return library
    .filter((e) => e.title.toLowerCase().includes(needle) || e.id.toLowerCase().includes(needle))
    .slice(0, AUTOCOMPLETE_MAX);
}
