// Pure saga (chapter graph) logic — a port of src/saga.py. No DOM, no storage:
// everything is derived from ChapterInfo records plus a Progress snapshot.

const UNREACHED_DEPTH = 1e6;

export function chapterInfoFromStory(path, story) {
  const meta = story.meta || {};
  const nodes = story.nodes || {};
  const edges = [];
  const sagaEndNodes = new Set();
  let endingCount = 0;
  for (const [nodeId, node] of Object.entries(nodes)) {
    if (node.next_story) {
      edges.push({
        nodeId,
        target: node.next_story,
        exports: [...(node.exports || [])],
        transition: !!node.chapter_transition,
      });
    }
    if (node.saga_end) sagaEndNodes.add(nodeId);
    if (node.is_ending || !(node.choices && node.choices.length)) endingCount++;
  }
  return {
    storyId: meta.id,
    path,
    title: meta.title,
    sagaId: meta.saga_id ?? null,
    sagaTitle: meta.saga_title ?? null,
    chapterLabel: meta.chapter_label ?? null,
    edges,
    sagaEndNodes,
    endingCount,
    author: meta.author || "",
    version: meta.version || "",
  };
}

export function chapterLabelText(info) {
  return info.chapterLabel ? `${info.chapterLabel} — ${info.title}` : info.title;
}

export function emptyProgress() {
  return { saves: new Set(), seeds: new Set(), found: {}, activity: {} };
}

function compareStrings(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function findCycle(ids, internal) {
  // Depth-first with its own stack instead of recursion: recursing takes one JS frame per
  // chapter, and a chain of a few thousand chapters overflows the call stack.
  const WHITE = 0, GREY = 1, BLACK = 2;
  const color = new Map(ids.map((id) => [id, WHITE]));
  for (const id of ids) {
    if (color.get(id) !== WHITE) continue;
    color.set(id, GREY);
    const stack = [id];
    const links = [internal.get(id)[Symbol.iterator]()]; // links[i]: targets of stack[i] not tried yet
    while (stack.length) {
      const step = links[links.length - 1].next();
      if (step.done) {
        color.set(stack.pop(), BLACK);
        links.pop();
      } else if (color.get(step.value) === GREY) {
        return stack.slice(stack.indexOf(step.value)).concat(step.value);
      } else if (color.get(step.value) === WHITE) {
        color.set(step.value, GREY);
        stack.push(step.value);
        links.push(internal.get(step.value)[Symbol.iterator]());
      }
    }
  }
  return null;
}

export class SagaGraph {
  constructor(chapters, sagas, depths, children) {
    this._chapters = chapters;
    this.sagas = sagas;
    this._depths = depths;
    this._children = children;
    this._sagaByChapter = new Map();
    for (const saga of sagas.values()) {
      for (const id of saga.chapters) this._sagaByChapter.set(id, saga.sagaId);
    }
  }

  get knownIds() {
    return new Set(this._chapters.keys());
  }

  chapter(id) {
    return this._chapters.get(id) ?? null;
  }

  chaptersOf(saga) {
    return saga.chapters.map((id) => this._chapters.get(id));
  }

  sagaOf(id) {
    const sagaId = this._sagaByChapter.get(id);
    return sagaId ? this.sagas.get(sagaId) : null;
  }

  depth(id) {
    return this._depths.has(id) ? this._depths.get(id) : null;
  }

  descendants(id) {
    const seen = new Set();
    const queue = [...(this._children.get(id) || [])];
    while (queue.length) {
      const current = queue.shift();
      if (seen.has(current) || current === id) continue;
      seen.add(current);
      queue.push(...(this._children.get(current) || []));
    }
    return seen;
  }

  reached(saga, progress) {
    return saga.chapters.filter(
      (id) => id === saga.entry || progress.saves.has(id) || progress.seeds.has(id)
    );
  }

  active(saga, progress) {
    return saga.chapters.filter((id) => progress.saves.has(id) || progress.seeds.has(id));
  }

  isComplete(saga, progress) {
    return saga.chapters.some((id) => {
      const found = progress.found[id];
      if (!found) return false;
      for (const nodeId of this._chapters.get(id).sagaEndNodes) {
        if (found.has(nodeId)) return true;
      }
      return false;
    });
  }

  stats(saga, progress) {
    return {
      chaptersReached: this.reached(saga, progress).length,
      chaptersTotal: saga.chapters.length,
      endingsFound: saga.chapters.reduce((n, id) => n + (progress.found[id] ? progress.found[id].size : 0), 0),
      endingsTotal: saga.chapters.reduce((n, id) => n + this._chapters.get(id).endingCount, 0),
    };
  }

  defaultChapter(saga, progress) {
    const active = this.active(saga, progress);
    if (active.length) {
      let best = active[0];
      for (const id of active.slice(1)) {
        if ((progress.activity[id] || "") > (progress.activity[best] || "")) best = id;
      }
      return best;
    }
    return saga.entry || saga.chapters[0];
  }
}

// infos: every story in CLI file order, standalone ones (sagaId null) included. A saga chapter
// whose id an earlier file already uses, ignoring letter case, stays in the graph but gets a
// "duplicate story id" problem, so its saga never launches and shares no saves with that file.
// This mirrors main.py (_duplicate_chapters / _saga_entry); the CLI ignores case because its
// saves are files named after the id, and the web player keeps the same rule so one story set
// is valid or invalid in both.
export function buildSagaGraph(infos) {
  const firstByFold = new Map();
  for (const info of infos) {
    const fold = info.storyId.toLowerCase();
    if (!firstByFold.has(fold)) firstByFold.set(fold, info);
  }
  const byId = new Map();
  const grouped = new Map();
  const duplicates = new Map();
  const clashes = new Map();
  const addDuplicate = (sagaId, id) => {
    if (!duplicates.has(sagaId)) duplicates.set(sagaId, new Set());
    duplicates.get(sagaId).add(id);
  };
  for (const info of infos) {
    if (info.sagaId == null) continue;
    if (byId.has(info.storyId)) {
      addDuplicate(info.sagaId, info.storyId);
      addDuplicate(byId.get(info.storyId).sagaId, info.storyId);
      continue;
    }
    byId.set(info.storyId, info);
    const first = firstByFold.get(info.storyId.toLowerCase());
    if (first.path !== info.path) {
      if (!clashes.has(info.sagaId)) clashes.set(info.sagaId, []);
      clashes.get(info.sagaId).push(duplicateMessage(first));
    }
    if (!grouped.has(info.sagaId)) grouped.set(info.sagaId, []);
    grouped.get(info.sagaId).push(info);
  }

  const sagas = new Map();
  const depths = new Map();
  const children = new Map();
  for (const [sagaId, members] of grouped) {
    const ids = members.map((m) => m.storyId);
    const idSet = new Set(ids);
    const problems = [];
    let hasDangling = false;
    const internal = new Map(ids.map((id) => [id, []]));
    for (const member of members) {
      for (const edge of member.edges) {
        if (idSet.has(edge.target)) {
          if (!internal.get(member.storyId).includes(edge.target)) {
            internal.get(member.storyId).push(edge.target);
          }
        } else if (byId.has(edge.target)) {
          problems.push(
            `chapter '${member.storyId}' node '${edge.nodeId}' targets '${edge.target}', ` +
            "which belongs to a different saga"
          );
        } else {
          hasDangling = true;
        }
      }
    }
    for (const dup of [...(duplicates.get(sagaId) || [])].sort()) {
      problems.push(`duplicate story id '${dup}'`);
    }
    for (const message of clashes.get(sagaId) || []) problems.push(message);

    const incoming = new Set([...internal.values()].flat());
    const entries = ids.filter((id) => !incoming.has(id));
    const cycle = findCycle(ids, internal);
    if (cycle) problems.push("cycle: " + cycle.join(" -> "));
    if (entries.length > 1) {
      problems.push("multiple entry chapters (nothing chains into them): " + entries.join(", "));
    }
    const entry = entries.length === 1 ? entries[0] : null;

    if (entry !== null && ids.length >= 2) {
      if (!byId.get(entry).sagaTitle) {
        problems.push(`entry chapter '${entry}' must declare saga_title`);
      }
      for (const member of members) {
        if (member.storyId !== entry && member.sagaTitle) {
          problems.push(`chapter '${member.storyId}' declares saga_title but is not the entry chapter`);
        }
      }
    }

    const depth = new Map();
    if (entry !== null) {
      depth.set(entry, 0);
      const queue = [entry];
      while (queue.length) {
        const current = queue.shift();
        for (const next of internal.get(current)) {
          if (!depth.has(next)) {
            depth.set(next, depth.get(current) + 1);
            queue.push(next);
          }
        }
      }
    }
    const depthOf = (id) => (depth.has(id) ? depth.get(id) : UNREACHED_DEPTH);
    const ordered = [...ids].sort((a, b) =>
      (depthOf(a) - depthOf(b)) ||
      compareStrings(byId.get(a).title, byId.get(b).title) ||
      compareStrings(a, b)
    );

    let title;
    if (entry !== null && byId.get(entry).sagaTitle) {
      title = byId.get(entry).sagaTitle;
    } else if (ids.length === 1) {
      title = byId.get(ids[0]).title;
    } else {
      title = (members.find((m) => m.sagaTitle) || {}).sagaTitle || sagaId;
    }

    sagas.set(sagaId, { sagaId, title, entry, chapters: ordered, problems, hasDangling });
    for (const [id, d] of depth) depths.set(id, d);
    for (const [id, targets] of internal) children.set(id, targets);
  }
  return new SagaGraph(byId, sagas, depths, children);
}

function duplicateMessage(winner) {
  return `duplicate story id '${winner.storyId}': already used by '${winner.path.split("/").pop()}'`;
}

// Files whose meta.id an earlier file already uses, ignoring letter case: path -> {loser, winner}.
// infos is every story in CLI file order, standalone included; the first file keeps the id.
function duplicateChapters(infos) {
  const first = new Map();
  const duplicates = new Map();
  for (const info of infos) {
    const fold = info.storyId.toLowerCase();
    if (!first.has(fold)) first.set(fold, info);
    const winner = first.get(fold);
    if (winner.path !== info.path) duplicates.set(info.path, { loser: info, winner });
  }
  return duplicates;
}

// anchors: path -> the saga rendered there; hidden: chapter paths folded into a saga row;
// duplicates: files an earlier file's id rules out. A duplicate the graph dropped, whose saga
// is in the graph, is hidden (the saga's own error row reports it); one whose saga is not in
// the graph stays visible so it can show as an error row. A duplicate the graph kept (its id
// clashes only in case, or with a standalone story) is laid out like any chapter, and its saga
// row carries the problem from buildSagaGraph.
export function sagaLayout(graph, infos = []) {
  const anchors = new Map();
  const hidden = new Set();
  const duplicates = duplicateChapters(infos);
  for (const [path, { loser }] of duplicates) {
    if (graph.sagas.has(loser.sagaId) && graph.chapter(loser.storyId).path !== path) hidden.add(path);
  }
  for (const saga of graph.sagas.values()) {
    const paths = graph.chaptersOf(saga).map((info) => info.path);
    const anchor = saga.entry ? graph.chapter(saga.entry).path : paths[0];
    anchors.set(anchor, saga);
    for (const p of paths) if (p !== anchor) hidden.add(p);
  }
  return { anchors, hidden, duplicates };
}

// Directly-in-stories files first, then folders by name; each group sorted by path (code units).
export function cliOrder(entries) {
  const key = (e) => [e.category ? 1 : 0, e.category || "", e.path];
  return [...entries].sort((a, b) => {
    const ka = key(a), kb = key(b);
    for (let i = 0; i < ka.length; i++) {
      if (ka[i] !== kb[i]) return ka[i] < kb[i] ? -1 : 1;
    }
    return 0;
  });
}

// "key=value,key=value": true/false -> boolean, integers -> number, anything else -> string.
// Error messages match src/saga.py::parse_seed_arg.
export function parseSeedArg(text) {
  const result = {};
  for (const raw of text.split(",")) {
    const pair = raw.trim();
    if (!pair) throw new Error("empty pair in seed list");
    if (!pair.includes("=")) throw new Error(`'${pair}' is not key=value`);
    const at = pair.indexOf("=");
    const key = pair.slice(0, at).trim();
    const value = pair.slice(at + 1).trim();
    if (!key) throw new Error(`'${pair}' has an empty key`);
    const lowered = value.toLowerCase();
    if (lowered === "true") result[key] = true;
    else if (lowered === "false") result[key] = false;
    else if (/^-?\d+$/.test(value)) result[key] = parseInt(value, 10);
    else result[key] = value;
  }
  return result;
}

// Browser equivalents of the CLI's --debug / --seed, read from the page's query string.
export function parseAuthorParams(search) {
  const params = new URLSearchParams(search || "");
  const debugValue = params.get("debug");
  const debug = debugValue !== null && debugValue !== "0" && debugValue.toLowerCase() !== "false";
  let seed = null;
  let error = null;
  if (params.has("seed")) {
    if (!debug) {
      error = "seed requires debug";
    } else {
      try {
        seed = parseSeedArg(params.get("seed"));
      } catch (e) {
        error = "seed: " + e.message;
      }
    }
  }
  return { debug, seed, error };
}
