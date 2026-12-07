import { emptyProgress } from "./saga.js";

const STORE_PREFIX = "choices-matter";

function saveKey(storyId) {
  return `${STORE_PREFIX}:save:${storyId}`;
}

function galleryKey(storyId) {
  return `${STORE_PREFIX}:gallery:${storyId}`;
}

function handoffKey(storyId) {
  return `${STORE_PREFIX}:handoff:${storyId}`;
}

function loadJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function storeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

function removeStoredItem(key) {
  try {
    localStorage.removeItem(key);
  } catch {
    // Storage can be unavailable in locked-down browser contexts.
  }
}

function storedKeys() {
  try {
    return Object.keys(localStorage);
  } catch {
    return [];
  }
}

function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isFlagValue(value) {
  return typeof value === "boolean" || typeof value === "string" || Number.isInteger(value);
}

// Mirrors SaveState.from_dict in src/save.py: a record of the wrong shape is
// treated as no save, so it is never offered as resumable.
export function loadSave(storyId) {
  const save = loadJson(saveKey(storyId), null);
  if (!isPlainObject(save)) return null;
  if (typeof save.story_id !== "string" || typeof save.current_node !== "string") return null;
  if (!Array.isArray(save.history) || !save.history.every((n) => typeof n === "string")) return null;
  if (!isPlainObject(save.state) || !Object.values(save.state).every(isFlagValue)) return null;
  // The timestamp is display-only, so a bad one is blanked rather than rejecting the save.
  if (typeof save.timestamp !== "string") save.timestamp = "";
  return save;
}

export function writeSave(story, run) {
  const saved = storeJson(saveKey(story.meta.id), {
    story_id: story.meta.id,
    current_node: run.nodeId,
    history: run.history,
    state: run.state,
    timestamp: new Date().toISOString(),
  });
  return saved
    ? "✓ Progress saved."
    : "Progress could not be saved in this browser.";
}

export function deleteSave(storyId) {
  removeStoredItem(saveKey(storyId));
}

// Same idea as loadSave: a record of the wrong shape is treated as no endings
// found yet. The story lists put endings_found.length straight into their markup.
export function loadGallery(storyId) {
  const empty = { story_id: storyId, endings_found: [] };
  const gallery = loadJson(galleryKey(storyId), null);
  if (!isPlainObject(gallery)) return empty;
  if (!Array.isArray(gallery.endings_found) || !gallery.endings_found.every((n) => typeof n === "string")) return empty;
  return gallery;
}

export function recordEnding(story, nodeId) {
  const gallery = loadGallery(story.meta.id);
  gallery.endings_found = Array.from(new Set([...(gallery.endings_found || []), nodeId])).sort();
  storeJson(galleryKey(story.meta.id), gallery);
}

// Chapter-entry seed: written for the *next* chapter when a chain/transition ending is reached.
export function loadHandoff(storyId) {
  const record = loadJson(handoffKey(storyId), null);
  if (!record || typeof record !== "object" || !record.state || typeof record.state !== "object") {
    return null;
  }
  return record;
}

export function writeHandoff(targetId, fromId, state) {
  return storeJson(handoffKey(targetId), {
    story_id: targetId,
    from_story: fromId,
    state,
    timestamp: new Date().toISOString(),
  });
}

export function deleteHandoff(storyId) {
  removeStoredItem(handoffKey(storyId));
}

function stamp(value) {
  return typeof value === "string" ? value : "";
}

// Saga progress snapshot for the given ChapterInfo list (see saga.js).
export function buildProgress(infos) {
  const progress = emptyProgress();
  for (const info of infos) {
    const id = info.storyId;
    const stamps = [];
    const save = loadSave(id);
    if (save) {
      progress.saves.add(id);
      stamps.push(stamp(save.timestamp));
    }
    const handoff = loadHandoff(id);
    if (handoff) {
      progress.seeds.add(id);
      stamps.push(stamp(handoff.timestamp));
    }
    const found = loadGallery(id).endings_found;
    progress.found[id] = new Set(Array.isArray(found) ? found : []);
    if (stamps.length) progress.activity[id] = stamps.reduce((a, b) => (b > a ? b : a));
  }
  return progress;
}

export function clearAllProgress() {
  for (const key of storedKeys()) {
    // Saves, ending lists and chapter-entry seeds go, same as the terminal game. The player's settings are not progress, so they stay.
    if (key.startsWith(saveKey("")) || key.startsWith(galleryKey("")) || key.startsWith(handoffKey(""))) {
      removeStoredItem(key);
    }
  }
}
