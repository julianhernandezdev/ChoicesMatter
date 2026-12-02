// HTML for the library's resume bar and showcase, terminal and reader. Takes a plain model and
// returns strings: no DOM, no storage. Every value from the model is escaped here.

const MARKERS = { active: "▶", ready: "●", finished: "✓", new: "·" };
const STATE_WORDS = { active: "in progress", ready: "ready to start", finished: "finished", new: "new" };

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function release(item) {
  return (item.version ? `v${item.version} · ` : "") + item.date;
}

function current(model) {
  const index = model.items[model.selected] ? model.selected : 0;
  return { index, item: model.items[index] };
}

function startHere(model, index, cls) {
  return model.firstVisit && index === 0 ? `<div class="${cls}">Start here</div>` : "";
}

function accordionBody(item, prefix) {
  return [["Teaser", item.teaser], ["Release notes", item.notes]]
    .map(([label, text]) => `<div class="${prefix}-acc-label">${label}</div><p class="${prefix}-acc-text">${esc(text)}</p>`)
    .join("");
}

export function resumeHtml(model, reader) {
  if (!model.resume) return "";
  const label = esc(model.resume.label);
  if (reader) {
    return `<button type="button" class="r-showcase-resume" data-action="home-resume" aria-label="Resume ${label}">` +
      `<span class="r-badge resume">&#x25CF; Resume</span> ${label}</button>`;
  }
  return '<button type="button" class="showcase-resume" data-action="home-resume">' +
    `<span class="badge-resume">● RESUME</span> <span class="key-fwd">R</span> ${label}</button>`;
}

// --- Terminal ---

function terminalPick(model, item, index, selected) {
  const badges = (item.kind === "saga" ? ' <span class="badge-saga">[SAGA]</span>' : "") +
    (item.hasWarnings ? ' <span class="badge-warning">[!]</span>' : "") +
    (item.hasSave ? ' <span class="badge-resume">● RESUME</span>' : "");
  return `<div class="showcase-pick${index === selected ? " selected" : ""}" data-action="home-pick" data-index="${index}">` +
    `<span class="item-num">${index + 1}.</span>` +
    `<div><div class="item-name">${esc(item.title)}${badges}</div>` +
    `<div class="item-meta">${esc(release(item))}</div>` +
    startHere(model, index, "showcase-start") +
    "</div></div>";
}

function terminalMap(rows) {
  const node = (cell) => {
    const cls = `showcase-node saga-marker-${cell.state}`;
    if (cell.state === "locked") return `<span class="${cls}">· ${esc(cell.key)} — ???</span>`;
    return `<button type="button" class="${cls}" data-action="home-chapter" data-id="${esc(cell.id)}">` +
      `${MARKERS[cell.state]} ${esc(cell.label)}</button>`;
  };
  return '<div class="showcase-map">' +
    rows.map((row) => `<div class="showcase-lane">${row.map(node).join("")}</div>`).join("") +
    "</div>";
}

function terminalSlots(slots) {
  return '<div class="showcase-slots">' +
    slots.map((found) => `<span class="showcase-slot${found ? " found" : ""}">${found ? "✓ found" : "???"}</span>`).join("") +
    "</div>";
}

export function featuredHtml(model) {
  if (!model.items.length) return "";
  const { index, item } = current(model);
  const picks = model.items.map((it, i) => terminalPick(model, it, i, index)).join("");
  return '<div class="showcase-split">' +
    `<div class="showcase-picks">${picks}</div>` +
    '<div class="showcase-pane">' +
    `<div class="showcase-title">${esc(item.title)}</div>` +
    `<div class="item-meta">${esc(item.summary)}</div>` +
    startHere(model, index, "showcase-start") +
    `<button type="button" class="showcase-tag" data-action="home-tag" data-index="${index}" aria-expanded="${model.open}">` +
    `${esc(release(item))} ${model.open ? "▾" : "▸"}</button>` +
    (model.open ? `<div class="showcase-acc">${accordionBody(item, "showcase")}</div>` : "") +
    (item.pane.type === "saga" ? terminalMap(item.pane.rows) : terminalSlots(item.pane.slots)) +
    `<button type="button" class="showcase-play" data-action="home-play" data-index="${index}">` +
    `<span class="key-fwd">${index + 1}</span> ${esc(item.pane.button.text)}</button>` +
    "</div></div>";
}

// --- Reader ---

function readerPick(model, item, index, selected) {
  const aria = [item.title, item.kind === "saga" ? "saga" : "story",
    item.version ? `version ${item.version}` : "", item.date,
    item.hasSave ? "save found" : "", item.hasWarnings ? "contains content warnings" : "",
    model.firstVisit && index === 0 ? "start here" : ""].filter(Boolean).join(", ");
  const badges = (item.kind === "saga" ? ' <span class="r-badge saga">Saga</span>' : "") +
    (item.hasWarnings ? ' <span class="r-badge warning">! Warnings</span>' : "") +
    (item.hasSave ? ' <span class="r-badge resume">&#x25CF; Resume</span>' : "");
  return `<li><button type="button" class="r-showcase-pick${index === selected ? " selected" : ""}" data-action="home-pick"` +
    ` data-index="${index}" aria-pressed="${index === selected}" aria-label="${esc(aria)}">` +
    `<span class="r-story-name">${esc(item.title)}${badges}</span>` +
    `<span class="r-story-meta">${esc(release(item))}</span>` +
    startHere(model, index, "r-showcase-start") +
    "</button></li>";
}

function readerMap(rows) {
  const node = (cell) => {
    const cls = `r-showcase-node saga-marker-${cell.state}`;
    if (cell.state === "locked") return `<span class="${cls}">Chapter ${esc(cell.key)}, not yet reached</span>`;
    return `<button type="button" class="${cls}" data-action="home-chapter" data-id="${esc(cell.id)}">` +
      `<span aria-hidden="true">${MARKERS[cell.state]}</span> ${esc(cell.label)}, ${STATE_WORDS[cell.state]}</button>`;
  };
  return '<ol class="r-showcase-map" aria-label="Chapters">' +
    rows.map((row) => `<li class="r-showcase-lane">${row.map(node).join("")}</li>`).join("") +
    "</ol>";
}

function readerSlots(slots) {
  return `<p class="r-showcase-slots">${slots.filter(Boolean).length} of ${slots.length} endings found</p>`;
}

export function readerFeaturedHtml(model) {
  if (!model.items.length) return "";
  const { index, item } = current(model);
  const picks = model.items.map((it, i) => readerPick(model, it, i, index)).join("");
  return '<div class="r-showcase-split">' +
    `<ul class="r-showcase-picks">${picks}</ul>` +
    '<section class="r-showcase-pane" aria-labelledby="r-showcase-title">' +
    `<h2 class="r-showcase-title" id="r-showcase-title">${esc(item.title)}</h2>` +
    `<p class="r-story-meta">${esc(item.summary)}</p>` +
    startHere(model, index, "r-showcase-start") +
    `<button type="button" class="r-showcase-tag" data-action="home-tag" data-index="${index}"` +
    ` aria-expanded="${model.open}" aria-controls="r-showcase-acc">` +
    `${esc(release(item))} <span aria-hidden="true">${model.open ? "▾" : "▸"}</span></button>` +
    `<div class="r-showcase-acc" id="r-showcase-acc"${model.open ? "" : " hidden"}>${accordionBody(item, "r-showcase")}</div>` +
    (item.pane.type === "saga" ? readerMap(item.pane.rows) : readerSlots(item.pane.slots)) +
    `<button type="button" class="r-showcase-play" data-action="home-play" data-index="${index}">${esc(item.pane.button.text)}</button>` +
    "</section></div>";
}
