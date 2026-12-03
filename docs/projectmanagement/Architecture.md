# Architecture

What the system is shaped like and why. CLAUDE.md has the tactical detail (exact fields, exact method signatures) and changes with every feature; this file has the durable shape and changes rarely. If the two ever disagree, CLAUDE.md is more likely to be current: fix this file to match.

---

## System Overview

Choices Matter is a data-driven text-adventure engine with two independent runtime implementations of the same interpreter, reading the same story format:

```
                    stories/*.json  (data, no code)
                          │
              ┌───────────┴───────────┐
              ▼                       ▼
      Python CLI engine         JS web engine
      (src/, main.py)           (web/engine.js, web/saga.js, web/app.js)
      reference implementation  reference implementation
              │                       │
              ▼                       ▼
        terminal (rich)        browser, 3 themes:
                                terminal / CRT (keyboard, typewriter)
                                reader (accessible, button-driven)
```

Both are "reference implementations." The stated end goal (see CLAUDE.md's v1.0 definition) is a **third** runtime, a GDScript/Godot port, once the story format and engine semantics are stable enough to bind to. Every architectural choice below is evaluated against "does this stay portable to a third runtime," not just "does this work in Python and JS." `godot/themes/` already holds generated, experimental Godot Theme stubs; there is no Godot engine code yet.

---

## Core Architectural Principles

These are the load-bearing decisions. This is the index of *why the codebase is shaped like this* in one place.

1. **Content is data, never code.** All story content lives in `.json` under `/stories/`. The engine is a generic interpreter with zero domain knowledge of any specific story. Adding a story is a file drop (plus a manifest regen for the web player), never a code change.
2. **One coordinator, one passive renderer.** `Engine` is the only module that owns game state and drives the loop. `Display` (Python) and the render functions (JS) never make game decisions: they render what they are given and report input back. `rich` is imported only in `src/display.py`; in JS, the DOM lives only in `web/app.js`, `web/typewriter.js` and `web/theme.js`.
3. **The engine never launches a story.** Multi-chapter play (sagas) is driven by the host. `Engine.run()` returns a `ChainResult` when the player continues into the next chapter; the chain loop in `main.py` launches it. The same split holds in the browser (`app.js` launches, `engine.js` only reports `endingKind`).
4. **Pure logic modules, I/O at the edges.** `src/saga.py`, `web/saga.js`, `web/engine.js` and `web/showcase.js` do no I/O and touch no DOM. Hosts (`main.py`, `app.js`) build a progress snapshot from saves, seeds and galleries and pass it in. This keeps them testable from Python (via Node) and portable to Godot.
5. **Fail fast, at load time, never mid-game.** `StoryLoader` validates the full structural and type contract of a story before the engine sees it. Cross-file saga problems (cycles, duplicate ids, several entry chapters) are computed by `SagaGraph` and shown as a `-ERROR` row, not raised mid-run. The web player does not run per-file validation; it relies on every bundled story passing `StoryLoader` and `scripts/validate_story.py` before commit.
6. **Dual-runtime parity is a tested invariant, not a hope.** Every engine-level feature added to Python must be ported to JS. `tests/test_web_engine.py` and `tests/test_web_saga.py` shell out to Node to exercise the JS modules directly against the same scenarios as the Python tests. `src/saga.py` and `web/saga.js` are kept in step by hand (no shared fixtures yet). Divergence is a bug; see RISKS.md.
7. **Declarative registries as single sources of truth.** `SETTINGS_SECTIONS` (in `src/config.py` and `web/app.js`) defines what settings exist, how they render and how they reset; numeric ranges are mirrored in `SETTING_RANGES` (`web/engine.js`) with a parity test. `web/tokens.json` defines every theme colour, size and spacing value; the CSS and Godot theme files are generated from it.
8. **Accessibility is a parallel first-class path, not a conditional layer.** The web player's reader mode is a separate set of `renderAccessible*()` functions dispatched at the top of each renderer, not `if` branches threaded through one renderer. See the Accessible Mode section of CLAUDE.md for the priority chain and dispatch pattern.

---

## Module Map (Python CLI)

```
main.py                                       host: picker, saga home, name prompt, chain loop, --debug/--seed
  └── StoryLoader (src/story.py)             discovers + loads + validates JSON
  └── load_settings (src/config.py)          reads settings.json (seeds player_name)
  └── SagaGraph (src/saga.py)                chapter graph + progress queries (pure)
  └── Display (src/display.py)               all terminal rendering (only module that imports rich)
  └── Engine (src/engine.py)                 the coordinator for one story run
        └── Story (src/story.py)             data model, node resolver
        └── SaveManager (src/save.py)        active save + chapter-entry seed files
        └── GalleryManager (src/gallery.py)  record + persist found endings
        └── resolve_corruption (src/corruption.py)  {corrupt} spans → TextSegments
        └── Display (src/display.py)         render calls only
```

| Module | Owns | Imports (project) |
|---|---|---|
| `main.py` | Story picker and folders, saga picker rows and home screen, protagonist name prompt, composed `fresh_run_state` provider per chapter, chapter chain loop, `--debug` / `--seed` | display, engine, gallery, saga, save, config, story |
| `src/engine.py` | Game loop, flag state, requires/sets, text pipeline, autosave, ending kind, writing the next chapter's seed | corruption, display, gallery, save, story |
| `src/story.py` | Data models (`Story`, `Node`, `Choice`, `Overlay`, `Inset`), discovery, all per-file validation | none |
| `src/saga.py` | `SagaGraph`, `ChapterInfo`, `SagaProgress`, `parse_seed_arg`; no I/O | story |
| `src/save.py` | `saves/<id>.save.json` and `saves/<id>.handoff.json`; story-id path guard | none |
| `src/gallery.py` | `saves/<id>.gallery.json` | none |
| `src/display.py` | Every screen and prompt; input re-prompting | config, corruption, story |
| `src/config.py` | `settings.json` load/save/deep-merge, `SETTINGS_SECTIONS`, range clamps | none |
| `src/corruption.py` | `{corrupt}` parsing to `TextSegments`, effective intensity/mode, scramble helpers | none |
| `scripts/validate_story.py` | Author CLI: per-file checks, reachability, dead ends, cross-file saga checks | saga, story |

## Module Map (JS Web)

```
index.html                 CSP (self only), loads fonts.css, the 3 theme sheets, style.css, app.js
  └── web/app.js           host: screens, input, mode/theme dispatch, saga launching, settings UI, boot
        └── web/engine.js        pure game logic: run state, requires/sets, text pipeline, endingKind, buildSeed, clamps
        └── web/saga.js          pure port of src/saga.py (graph, ordering, reached/active, stats, problems, author params)
        └── web/storage.js       localStorage saves, galleries, seeds; buildProgress snapshot
        └── web/showcase.js      pure logic for the library showcase (web/showcase.json)
        └── web/showcaseView.js  showcase model → terminal or reader HTML
        └── web/typewriter.js    character animation, corruption scramble/resolve, web settings storage
        └── web/theme.js         applyTheme: switches the live theme sheet and CRT phosphor
        └── web/rule.js          rule-line markup that shrinks to the column (pure)
        └── web/style.css        layout only; uses --cm-* variables, no raw colours
        └── web/themes/*.css     GENERATED from web/tokens.json (terminal, reader, crt)
```

There is no build step for the player. `index.html` loads `web/app.js` as an ES module; the browser resolves the rest via native `import`. The only generated assets are the theme files (`scripts/build_tokens.py`) and the story manifest (`scripts/sync_stories.py`), both committed.

---

## Data Flow

1. **Discovery.** The CLI calls `StoryLoader.discover_with_folders()` on `/stories/`. The web player reads `web/stories.json`, generated by `scripts/sync_stories.py`, then fetches every listed story at boot.
2. **Saga graph.** Both hosts turn every story into a `ChapterInfo` and build a `SagaGraph`. Non-entry chapters are hidden; each saga gets one picker row. The web player builds the graph in CLI file order (`cliOrder`) so duplicate-id handling matches the CLI.
3. **Load and validate.** CLI only: a selected story is parsed into typed models and validated against the rules in CLAUDE.md. Failure raises `StoryValidationError`, lazily on selection, and the row shows `-ERROR`.
4. **Fresh-run seed.** At every fresh start (no save, New game, play again) the engine calls the host's `fresh_run_state` provider. For saga chapters it runs: confirm downstream replay → resolve the seed (chapter-entry seed, name prompt, `--seed` overlay on cold starts) → erase downstream progress last.
5. **Run loop.** `Engine` resolves the current node, filters choices, overlays and insets by `requires` against `_state`, renders via `Display`, applies `choice.sets` on advance, sets `visited_<node>`, and autosaves every advance.
6. **Text resolution pipeline** (node, inset and overlay text, in order): variable substitution (`{key}`) → inline conditionals (`{flag?a|b}`) → corruption span resolution (`{corrupt}…{/corrupt}`) → typewriter and `{pause}` handling at render time. Each stage is a separate, independently testable pass.
7. **Endings.** The engine classifies the ending (`saga_end` > `dangling` > `transition` > `chain` > `plain`), records it in the gallery and deletes the active save. For `chain` and `transition` it writes the next chapter's seed *before* prompting, then returns a `ChainResult`; the host launches the next chapter.

---

## External Interfaces / Boundaries

| Boundary | Format | Notes |
|---|---|---|
| Story content | `.json` under `/stories/` | The only content-authoring surface. Full schema in CLAUDE.md. |
| CLI active save | `saves/<story_id>.save.json` | One slot per story. Deleted on ending, New game, play-again reset. |
| CLI ending gallery | `saves/<story_id>.gallery.json` | Survives save deletion. |
| CLI chapter-entry seed | `saves/<chapter_id>.handoff.json` | Exported flags plus `player_name` for the next chapter. |
| Web saves, galleries, seeds | `localStorage` keys `choices-matter:save:<id>`, `:gallery:<id>`, `:handoff:<id>` | Same shapes as the CLI files, via `web/storage.js`. |
| Per-user settings | `settings.json` (gitignored) / `localStorage` `choices-matter:typewriter-settings` (web) | Deep-merged over hardcoded defaults; `settings.example.json` is the committed template. |
| Web story manifest | `web/stories.json` | Generated by `scripts/sync_stories.py`; must be committed after any story add or move. `tests/test_web_player_assets.py` fails if it is out of sync. |
| Web showcase | `web/showcase.json` | Hand-curated featured items; a broken file falls back to the plain library. |
| Design tokens | `web/tokens.json` → `web/themes/*.css`, `web/themes/tokens.html`, `godot/themes/*.tres` | Generated by `scripts/build_tokens.py`; `--check` fails on stale output or a failing contrast pair. |
| Web fonts | `web/fonts/*.woff2` + `fonts.css` | Self-hosted (IBM Plex Mono, Newsreader); the CSP allows fonts from `'self'` only. |
| Author tools | CLI `--debug`, `--seed`; web `?debug`, `?seed=` | Never persisted. |
| External network | None at runtime | The deployed site is static files on GitHub Pages. |

---

## Reusable Pattern (Template Candidate)

This project's shape may get reused as a starting skeleton for future projects. The domain-specific pieces (stories, nodes, choices) are not what is reusable; the *pattern* is:

- **Data-driven core + one owning coordinator + one passive renderer**, with the renderer's library (here, `rich`) isolated to a single importing module so it can be swapped without touching logic.
- **The coordinator returns intents, the host acts on them** (here, `ChainResult`), so multi-unit flows do not leak into the core loop.
- **Pure logic modules fed by host-built snapshots**, so the same rules can be tested in two runtimes and ported to a third.
- **Dual-runtime parity enforced by tests**, when a project genuinely needs to run the same logic in two environments.
- **Fail-fast validation at the content/config boundary**, so malformed input is a clear load-time error, never a confusing mid-run crash.
- **Declarative registries and generated artifacts** (settings, design tokens) as the single source of truth, instead of hardcoding values into N call sites.
- **A `docs/projectmanagement/` knowledge base** (this directory): Architecture, Dependencies, Glossary, Postmortems, Risks, Runbook, Process, plus Backlog and Board, structured enough to lift into a new project on day one.

When starting a new project from this skeleton: keep the coordinator/renderer split and the fail-fast validation from day one; they are cheap early and expensive to retrofit. Defer the dual-runtime parity requirement until a second runtime is actually needed.
