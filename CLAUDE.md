# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Choices Matter** is a Python CLI text adventure engine. Stories are fully data-driven — all content lives in `.json` files under `/stories/`. The engine discovers and runs them; no story content belongs in code.

**v1.0 goal: Godot library readiness.** The Python CLI and JS web player are reference implementations. v1.0 ships when the story format and engine semantics are stable enough for a GDScript port (`ChoicesMatter-Godot`). Until then, versioning is 0.x. Format-breaking features (Chapters, Cross-Story Persistent State, Asset Association Layer) must ship and stabilise before v1.0 is declared. Design decisions should favour format stability and clean API surfaces over convenience features.

## Running the Game

```bash
python main.py
python main.py --debug --seed trust=3,key_taken=true   # author testing: list every saga chapter, seed cold chapter starts
```

## Module Responsibilities

| File | Role |
|---|---|
| `main.py` | Entry point — story picker, wires together all components; owns the protagonist name prompt (`_prompt_name_state`) and `player_name` seeding; builds the saga graph, saga picker rows and saga home screen, the composed fresh-run provider for saga chapters (confirm → seed → erase last) and the chapter chain loop; each picker entry carries its own target (`path` / saga id) rather than a list position; `--debug` lists every chapter on the saga home screen and `--seed` seeds cold chapter starts (see **Sagas**) |
| `src/engine.py` | Game loop, navigation, flag state, save triggers, ending detection; accepts an `initial_state` dict (default seed state) and an optional `fresh_run_state` callable — a host-supplied provider invoked at every fresh-run start (no save, New game, play again) that returns the seed dict, or `None` to abort back to the picker; `run()` returns a `ChainResult` when the player continues into the next chapter (else `None`) — `Engine` never launches a story itself; `known_chapter_ids` names the discoverable chapters |
| `src/story.py` | Data models (`Story`, `Node`, `Choice`, `Overlay`, `Inset`), JSON loader, validation |
| `src/save.py` | Persistent save state — read/write/delete per story; also chapter-entry seeds (`saves/<chapter_id>.handoff.json`, `HandoffRecord`) |
| `src/gallery.py` | Ending gallery — tracks found endings per story across runs |
| `src/display.py` | All `rich` rendering — nothing else imports `rich` |
| `src/config.py` | Loads and saves `settings.json`, deep-merges with hardcoded defaults |
| `src/corruption.py` | Resolves `{corrupt}` spans and node-level `corruption` baselines into `TextSegments`; imported by `engine.py` (resolution) and `display.py` (rendering) |
| `src/saga.py` | Pure saga (chapter graph) logic — `SagaGraph` (entry chapter, depth, descendants, reached/active chapters, stats, completion, `problems`), `ChapterInfo`, `SagaProgress`, `parse_seed_arg`; no I/O; imported by `main.py` and `scripts/validate_story.py` |

```
/src                 Python CLI engine package (imported as src.X from main.py and tests/)
/web                 Browser-based web player — app.js (rendering/UI), engine.js (pure game logic), typewriter.js, storage.js, saga.js (pure saga graph port), style.css
                       tokens.json        design tokens, source of truth for theme colours, type, spacing, components
                       themes/            GENERATED from tokens.json: terminal.css, reader.css, crt.css, tokens.html
                       theme.js           applyTheme(theme, phosphor): makes one theme sheet live (media toggle, not disabled)
                       rule.js            makeRule / ruleHtml: rule lines as dash|label|dash spans that shrink to the column (pure; tests/test_web_rules.py)
                       fonts/             self-hosted WOFF2 (Plex Mono, Newsreader; OFL) + fonts.css; the CSP allows fonts from 'self' only
/godot/themes        GENERATED Godot Theme stubs (cm_*.tres) from web/tokens.json; EXPERIMENTAL until the v1.0 signal API
/stories             Story JSON files — auto-discovered at startup; organized into subfolders:
                       horror/
                       sagas/            (24_saga_*: the four-chapter example saga; 25_census_*: the five-chapter Census saga — playable in the CLI and the web player)
                       ChoicesMatterGPT/ (GPT-authored stories)
/tests               Test suite — pytest for Python; tests/test_web_engine.py shells out to Node
                       (subprocess) to exercise web/engine.js directly, so `pytest` alone covers both
/education           Feature guide docs — one .md per example story + feature-reference.md master index
/accessibility       WCAG docs: implementation guide, screen reader test scripts, renderer authoring checklist
/scripts             Developer tools (sync_stories.py, validate_story.py, build_tokens.py)
/saves               Auto-generated at runtime — one .save.json + one .gallery.json per story
settings.json        Gitignored, per-user visual style overrides
settings.example.json  Committed template
```

## Dependency Flow

`Engine` is the only coordinator. `Display` is purely passive.

```
main.py
  └── StoryLoader (src/story.py)             loads + validates JSON
  └── load_settings (src/config.py)          reads settings.json (seeds player_name)
  └── Display (src/display.py)               all terminal rendering
  └── SagaGraph (src/saga.py)                chapter graph + progress (pure; built from loaded stories)
  └── Engine (src/engine.py)
        └── Story (src/story.py)             data model, node resolver
        └── SaveManager (src/save.py)        read/write save state
        └── GalleryManager (src/gallery.py)  record + persist found endings
        └── resolve_corruption (src/corruption.py)  {corrupt} spans → TextSegments
        └── Display (src/display.py)         render calls only
```

`src/config.py` is imported by `src/display.py` and by `main.py` (which reads the saved `player_name` setting). `src/corruption.py` is imported by `src/engine.py` (span resolution) and `src/display.py` (rendering). `src/saga.py` is imported by `main.py` and `scripts/validate_story.py`. `Engine` never launches a story: it returns a `ChainResult` and the chain loop in `main.py` launches the next chapter.

## Story JSON Format

Stories have two top-level keys: `meta` and `nodes`.

**`meta`** — `id` is the save file key; `start_node` must match a key in `nodes`. `est_time` is optional; if omitted the engine auto-computes it from word count. `warnings` is optional; if present, a warning screen is shown before the story launches. `auto_visited_flags` defaults to `true`; set to `false` to disable automatic `visited_` flag tracking.

| Field | Required | Notes |
|---|---|---|
| `id` | Yes | Save file key |
| `title` | Yes | Display title |
| `version` | Yes | Version string |
| `author` | Yes | Author name |
| `start_node` | Yes | Must match a key in `nodes` |
| `est_time` | No | Optional; if omitted the engine auto-computes it from word count |
| `warnings` | No | Optional; if present, a warning screen is shown before the story launches |
| `auto_visited_flags` | No | Defaults to `true`; set to `false` to disable automatic `visited_` flag tracking |
| `name_prompt` | No | Non-empty string. Triggers a protagonist name prompt after content warnings and before the first node. Prompt is skipped on save resume. |
| `name_default` | No | Non-empty string. Fallback name used when the player submits empty and has not chosen a name in Settings (saved `player_name` is `""`). Requires `name_prompt` to also be set. |
| `saga_id` | No | Safe-ID string (`[A-Za-z0-9_.-]+`), the same on every chapter of a saga. Chapters sharing it form a saga graph — see **Sagas** below |
| `saga_title` | No | Requires `saga_id`. Required on the saga's single entry chapter (the one nothing chains into) once the saga has two or more chapters, forbidden on every other chapter |
| `chapter_label` | No | Requires `saga_id`. Short label shown before the title on the saga home screen (e.g. `2A`, rendered `2A — <title>`); falls back to `title` |

```json
{
  "id": "your_story_id",
  "title": "Display Title",
  "version": "1.0",
  "author": "Name",
  "start_node": "intro",
  "est_time": "15–25 min"
}
```

**`nodes`** — each keyed by node ID:

| Field | Required | Notes |
|---|---|---|
| `text` | Yes | Scene description shown to the player |
| `choices` | Yes | Array of choice objects (see below) |
| `insets` | No | Array of inset objects — styled text inside the story panel |
| `overlays` | No | Array of overlay objects — flavour text around the choice list |
| `is_ending` | No | Marks terminal node — triggers ending screen |
| `ending_type` | No | `good`, `bad`, or `neutral` — controls ending panel color |
| `scene` | No | Location label displayed as a dim Rule header above the story panel; once set, carries forward to nodes without a `scene` key |
| `choice_number_color` | No | `rich` color name or hex (e.g. `bright_red`, `#ffaa00`) — node-level fallback for choice number prefixes; overridden per-choice by `choice.color` |
| `corruption` | No | `float` 0–1 or `{ "intensity": float, "mode": "consistent"\|"random", "resolve_style": "decay"\|"cascade" }` — baseline corruption for all text on this node; provides defaults for inline `{corrupt}` spans that omit params |
| `next_story` | No | Ending nodes only; requires `meta.saga_id`. The target chapter's `meta.id`. See **Sagas** |
| `exports` | No | With `next_story` only. Exact flag names carried into the next chapter (`visited_<node>` allowed; no `*`, no `player_name`) |
| `chapter_transition` | No | With `next_story` only. `true` = normal story panel + one keypress instead of the ending screen |
| `saga_end` | No | Ending nodes only; requires `meta.saga_id`. `true` marks the saga finale; exclusive with the three fields above |

An empty `choices` array is treated as an ending even without `is_ending: true`.

**Conditional Inline Text**

Any `text` field (node text, inset text, overlay text) may embed conditional spans:

```
{flag?shown when true|shown when false}
```

The `|false branch` is optional — omitting it collapses the span to an empty string when the condition is false. Spans are resolved at runtime against the current flag state.

Flag names in inline spans must match `\w+` (letters, digits, underscores). Flags with hyphens or dots in their names cannot be referenced by inline syntax.

| Condition | Resolves to |
|---|---|
| Flag is `true` | true branch |
| Flag is `false` | false branch |
| Flag missing from state | false branch |
| Integer ≥ 1 | true branch |
| Integer 0 | false branch |
| Non-empty string | true branch |
| Empty string `""` | false branch |

`{key}` patterns without `?` are handled by Variable Text Substitution (see below), which runs before inline resolution. A substituted value may appear inside a conditional branch — this is intentional and the recommended way to personalise branching text.

Example: `"text": "You address {knows_name?the guard by name|the stranger}."`

Inset with no false branch (collapses when unset): `{ "text": "{is_staff?STAFF ACCESS GRANTED}", "style": "system" }`

**Variable Text Substitution**

Any `text` field may embed `{key}` placeholders that are replaced at runtime with the string representation of the named flag's current value:

```
"text": "Hello, {player_name}. You have {coins} coins."
```

| Condition | Result |
|---|---|
| Key present in state | Replaced with `str(value)` — booleans become `True`/`False` (Python) or `true`/`false` (JS) |
| Key present, value is `""` | Placeholder replaced with empty string — `{name}` disappears from the rendered text |
| Key absent from state | Placeholder left intact — `{player_name}` stays in the rendered text |

Substitution runs **before** conditional inline resolution. This means a substituted value can appear inside a conditional branch:

```
"text": "{known?Hello, {player_name}!|Hello, stranger!}"
```

`{player_name}` is the standard token for the player's protagonist name. It is populated automatically from `settings.json` or overridden per-story via `meta.name_prompt`. The saved `player_name` defaults to `""`, meaning "not chosen"; resolution order is typed name > name saved in Settings > story's `name_default` > built-in `"Felix"` (`_resolve_player_name` in `main.py`, `resolvePlayerName` in `web/engine.js`; the built-in name is `BUILTIN_PLAYER_NAME` in `src/config.py` and `web/engine.js`). A name always resolves, so the prompt never rejects an empty submission. In Settings, typing `-` on the Player name row clears a saved name.

**Reserved flag names:** do not use `pause` as a flag name — it collides with the `{pause}` typewriter delay token, which is also a `{key}` pattern. Do not use `player_name` as a flag name set by `choice.sets` — it is reserved for the protagonist name prompt feature and the engine's `initial_state`. The tokens `{corrupt}` and `{/corrupt}` are reserved corruption span delimiters; `corrupt` alone (without the closing brace syntax) is not a reserved flag name and can be used freely as a flag key.

**Choice object:**

| Field | Required | Notes |
|---|---|---|
| `label` | Yes | Text shown to the player — does not support `{key}` substitution or `{flag?…}` conditional inline syntax |
| `next` | Yes | Node ID to navigate to |
| `requires` | No | `{ "flag": true/false }` — hides choice if not matched |
| `sets` | No | `{ "flag": true/false }` — applies to player state on advance |
| `color` | No | `rich` color name or hex — overrides the node-level `choice_number_color` (or default `cyan`) for this choice's number prefix |
| `obfuscated` | No | If `true`, renders the label as dim `[REDACTED ██████]` — player can still select it; the real label is never shown |

**Inset object:**

| Field | Required | Notes |
|---|---|---|
| `text` | Yes | Line rendered inside the story panel |
| `position` | No | `"before"` (default) or `"after"` the main text |
| `style` | No | Named style key (`system`, `memory`, etc.); `""` renders as dim italic |
| `requires` | No | Same flag dict as choices — hides inset if not matched |

Insets are separated from the main text by a dim rule line inside the panel.

**Overlay object:**

| Field | Required | Notes |
|---|---|---|
| `text` | Yes | Whispered line of text |
| `position` | No | `"before"` or `"after"` (default: `"after"`) |
| `style` | No | Named style key; `""` uses the default overlay config |
| `requires` | No | Same flag dict as choices — hides overlay if not matched |

Overlays render around the choice list: `before` above the choices, `after` below. On ending nodes, all overlays appear before the ending panel.

## Flag System

`Engine` maintains a `_state: dict[str, bool | int | str]` across the run.

- `choice.requires` — checked before presenting choices; unmet choices are hidden entirely
- `choice.sets` — applied to `_state` when a choice is taken (via `_apply_sets`)
- `visited_<node_id>` — automatically set to `true` every time a node is entered via `_advance`; use in `requires` to detect revisits. The `visited_` prefix is reserved — manually setting it via `choice.sets` raises a validation error unless `meta.auto_visited_flags` is `false`.
- `overlay.requires` / `inset.requires` — same check; unmet elements are filtered before rendering

**State value types and evaluation:**

| `sets` value | Effect |
|---|---|
| `true` / `false` | Boolean assignment |
| integer (e.g. `5`) | Absolute integer assignment |
| string (e.g. `"red"`) | String assignment |
| delta string (e.g. `"+1"`, `"-2"`) | Adds/subtracts from current int value; missing key defaults to 0 |

| `requires` value | Condition |
|---|---|
| `true` / `false` | Boolean match. A flag that was never set counts as `false` |
| integer (e.g. `3`) | Current value ≥ 3 (threshold) |
| string (e.g. `"red"`) | Exact string match |
| list of strings (e.g. `["red","blue"]`) | Current value is a member of the list |

Flags accumulate within a run and are persisted in the save file. `_reset()` clears them.

## Sagas (Multi-Chapter Stories)

A story ending can chain into another story file. Chapters that share `meta.saga_id` form a **saga** — a directed graph linked by ending-node `next_story` edges. A story without `meta.saga_id` is unaffected.

**Ending kinds** (`Engine._ending_kind`):

| Kind | Trigger | Player sees |
|---|---|---|
| `chain` | `next_story` resolves to a discoverable chapter | Ending screen, then `[C]ontinue / play [A]gain / [M]enu` (Enter continues) |
| `transition` | as `chain`, plus `chapter_transition: true` | Normal story panel + one keypress, then chains (no ending screen, no prompt) |
| `saga_end` | `saga_end: true` | Ending screen with an `End of saga` closing line, then the ordinary play-again prompt |
| `dangling` | `next_story` names no discoverable chapter | Ending screen with a `To be continued` closing line, ordinary play-again prompt, no chaining |
| `plain` | none of the above | An ordinary ending, e.g. a dead end |

Precedence when several apply: `saga_end` > `dangling` > `transition` > `chain` > `plain`. `known_chapter_ids` passed to `Engine` must come from validated `meta.id` values (`main.py` passes `SagaGraph.known_ids`): `SaveManager.handoff_path` additionally rejects unsafe ids with `ValueError`, so a host must not populate it from unvalidated input.

**Chapter-entry seed.** When a `chain` or `transition` ending is reached, `Engine` writes `saves/<next_chapter_id>.handoff.json` — the `exports` flags that are present in state plus `player_name` — *before* it shows the `[C]ontinue / play [A]gain / [M]enu` prompt (or the transition panel), so quitting loses nothing. Choosing play [A]gain at that prompt withdraws the seed just written. Otherwise the seed persists until a parent chapter chains in again, a confirmed replay erases it, or all save data is cleared. It seeds every fresh start of that chapter (New game, Play again, replay) and makes the chapter's own `name_prompt` skip.

**Reached chapter:** the entry chapter, or any chapter that currently has a seed or an active save. The picker shows one row per saga (`[SAGA]`, `● RESUME` while any chapter has an active save, `X/Y chapters · X/Y endings`, `✓ Complete` once a `saga_end` ending is in any chapter's gallery, `· more chapters coming` while a `next_story` dangles). Selecting it opens the **saga home screen** — reached chapters ordered by depth then title, with a `…more to discover` line when others exist; Enter takes the default: the chapter whose save or seed was written most recently (a seeded chapter the player has not started yet counts), else the entry chapter. Non-entry chapters never appear as picker or folder rows. A saga with problems renders as an `-ERROR` row that shows the problems when selected. A chapter file whose `meta.id` duplicates another chapter's is hidden when its saga is listed (the saga's `-ERROR` row carries the `duplicate story id` message), or shown as a non-launchable `-ERROR` row when its saga is not in the graph.

**Replay.** Any fresh start of a chapter (home-screen replay, New game, Play again) whose downstream chapters (reachable by `next_story`) hold a save or seed asks `prompt_replay_confirm`, then erases those saves and seeds. The provider order is confirm → resolve the seed → erase last, so aborting the name prompt erases nothing. Galleries are never touched. Invariant: a chapter with an active save has no downstream progress (debug cold starts can violate it). Caveat: choosing "New game" at the resume prompt starts the run through `Engine._begin_fresh` and does not delete the chapter's own active save first (Play again does, via `_reset`); the first autosave overwrites it. So if the player confirms the replay prompt (downstream progress is erased) and then quits before making the first choice, the chapter's old save is still there and the erased downstream progress is not restored.

**`player_name`** always carries implicitly; a seeded chapter skips its `name_prompt`. `main.py` runs the chain loop and builds one composed `fresh_run_state` provider per saga chapter. Content warnings (`meta.warnings`) are shown at every chapter launch, chained or not.

**Authoring/testing.** `--debug` lists every chapter of a saga on the saga home screen; a chapter with no seed is a cold start. `--seed key=value,...` requires `--debug` (`true`/`false` → bool, integers → int, else string), overlays flags on cold starts only (a fresh start where the chapter has no seed) and is never persisted. Example: `stories/sagas/24_saga_*.json`; guide: `education/24_chapters_sagas.md`.

## Validation Rules

`StoryLoader` validates before the engine starts. It raises `StoryValidationError` on:
- Missing or non-string `meta` fields
- `start_node` not present in `nodes`
- Any node missing `text` or `choices`
- Any choice referencing a nonexistent node ID
- `story_id` containing characters outside `[A-Za-z0-9_.-]` (path traversal guard)
- `ending_type` not one of `good`, `bad`, `neutral`
- Overlay `position` not `before` or `after`
- `requires` dict: non-string keys, or values not in `{bool, int, str, list[str]}`; list values must be non-empty and contain only strings
- `sets` dict: non-string keys, or values not in `{bool, int, str}`; delta strings must match `^[+-]\d+$`
- `est_time` present but not a non-empty string
- `warnings` present but not a list of non-empty strings
- `scene` present but not a non-empty string
- `choice_number_color` present but not a non-empty string
- Choice `color` present but not a non-empty string
- Choice `obfuscated` present but not a boolean
- `name_prompt` present but not a non-empty string
- `name_default` present without `name_prompt` also being set
- `name_default` present but not a non-empty string
- `corruption` (node field): float not in `[0.0, 1.0]`; dict containing unknown keys (only `intensity`, `mode`, and `resolve_style` are allowed); dict `intensity` not a float in `[0.0, 1.0]`; dict `mode` not `"consistent"` or `"random"`; dict `resolve_style` not `"decay"` or `"cascade"`; any other type
- `{corrupt}` inline span: unclosed `{corrupt}` open tag; stray `{/corrupt}` without matching open; nested `{corrupt}` spans; intensity param not parseable as float in `[0.0, 1.0]`; mode param not `"consistent"` or `"random"`; resolve_style param not `"decay"` or `"cascade"`
- `saga_id` not a non-empty string matching `[A-Za-z0-9_.-]+`; `saga_title` / `chapter_label` not a non-empty string, or present without `saga_id`
- `next_story` / `saga_end` without `meta.saga_id`, on a non-ending node, or of the wrong type; `next_story` naming the story's own `id`
- `exports` / `chapter_transition` without `next_story`; `exports` not a list of non-empty strings, or containing `*`, `player_name` or a duplicate, or a `visited_X` that names no node (or with `auto_visited_flags: false`)
- `saga_end: true` combined with `next_story`, `exports` or `chapter_transition`

Cross-file saga problems are not per-file `StoryValidationError`s. `SagaGraph.problems` reports duplicate chapter `meta.id`, a `next_story` target in another saga, a cycle, several entry chapters, and `saga_title` missing on the entry chapter or present on a non-entry one; `main.py` shows them as the saga's `-ERROR` row and `scripts/validate_story.py` reports them as `ERROR`. The validator alone also errors on an exported `visited_X` where the target chapter has its own node `X`.

- The same key written twice in one JSON object (a duplicate node ID, `meta` field, choice field and so on)

Keys the loader does not read are not load errors; `scripts/validate_story.py` warns about them.

Fail fast at load with a clear error — never mid-game. In `main.py`, validation is lazy (on selection, not startup) — broken stories show as `-ERROR` and can still be selected to display the error message.

## Save System

**Active save** (`/saves/<story_id>.save.json`):
- **Written:** on every node advance (autosave)
- **Deleted:** when an ending is reached, on New Game, or on play-again reset
- **Structure:** `story_id`, `current_node`, `history` (breadcrumb), `state` (flag dict), `timestamp`
- **Unreadable = absent:** a save that won't parse, or whose `history` is not a list of strings or `state` is not a dict of bool/int/str, loads as `None`; `has_save()` returns `load() is not None`, so it shows no `● RESUME` and does not count as an active saga save. The file is left on disk until the first autosave overwrites it
- **Web:** `loadSave` in `web/storage.js` applies the same shape rule as the CLI and returns `null` for a malformed record, so a damaged localStorage save is never offered as resumable

**Ending gallery** (`/saves/<story_id>.gallery.json`):
- **Written:** each time an ending node is reached — accumulates found ending node IDs
- **Survives** active save deletion — persists across playthroughs
- **Cleared:** only via "C → clear all save data" at the story picker, or `GalleryManager.clear_all()`
- **Structure:** `story_id`, `endings_found` (sorted list of node IDs)
- **Displayed:** story picker shows `X/Y endings` (or `X/?` for single-ending stories)

**Chapter-entry seed** (`/saves/<story_id>.handoff.json`):
- **Written:** when a `chain` or `transition` ending is reached, for the *next* chapter: `story_id`, `from_story`, `state` (exported flags + `player_name`), `timestamp`
- **Not deleted** on the chapter's first autosave. Replaced when a parent chains in again; erased by a confirmed replay of an earlier chapter; withdrawn if the player picks play [A]gain at the chain prompt; removed by "C → clear all save data"
- A corrupt or unreadable seed file is treated as absent

## Display Layer

All `rich` calls are isolated in `display.py`. Named methods:

| Method | Signature |
|---|---|
| `show_title_screen()` | — |
| `clear_screen()` | — |
| `show_node(story_title, node_text, before_insets, after_insets, current_scene=None)` | Story panel; renders dim Rule above panel when `current_scene` is set |
| `show_choices(choices, before_overlays, after_overlays, choice_number_color=None, debug_state=None)` | Overlays wrap the choice list; staggers when typewriter is on; number color resolved as `choice.color → choice_number_color → "cyan"`; when `--debug` is on and `debug_state` (the flag dict) is given, a debug panel follows the choices |
| `show_ending(node_text, ending_type, overlays, closing=None)` | Overlays appear before the ending panel; `closing` adds a dim centered line below it (`End of saga` / `To be continued`) |
| `show_save_indicator()` | — |
| `show_saga_home(saga_title, rows, more_to_discover)` | Saga home screen: one numbered row per listed chapter (`rows` items carry `label`, `state`, `endings_found`, `endings_total`; marker by precedence: `▶` active save, else `●` seed ready, else `✓` gallery endings found (no save or seed), else `·` new) plus an optional `…more to discover` line |
| `show_chapter_transition(story_title, node_text, before_insets, after_insets, current_scene, overlays)` | Renders a `chapter_transition` node as a normal story panel (insets shown, overlays before it), then waits for Enter |
| `show_content_warnings(title, warnings)` | Warning panel before story launch; returns True (proceed) / False (back) |
| `show_story_picker(entries, title="Select a Story", page=0, total_pages=1)` | Renders one page of entries; shows the prev/next/first-page hint when `total_pages > 1`. Saga entries (`type: "saga"`) render a `[SAGA]` badge, `● RESUME` when any chapter has an active save (`has_save`), `X/Y chapters · X/Y endings`, `✓ Complete` and `· more chapters coming`; an errored saga or duplicate-id chapter renders `-ERROR` |
| `get_page_size()` | Stories per picker page — `picker.page_size` from settings |
| `show_no_stories()` | — |
| `show_picker_error(name, message)` | — |
| `show_clear_complete()` | — |
| `toggle_typewriter()` | Flips `typewriter.enabled` in-memory; prints new state |
| `show_settings_screen()` | Sectioned settings screen (Typewriter, Display, Corruption, Player) driven by `config.SETTINGS_SECTIONS` — edits a draft copy of config, writes to `settings.json` via `config.save_settings()` on confirm; changes take effect next launch |
| `prompt_story_select(count, has_back=False, total_pages=1)` | Returns a 1-based int, `None` (quit), `"back"` (only when `has_back`, i.e. inside a folder), `"clear"` / `"toggle_typewriter"` / `"settings"` (only at the top level, when `has_back` is False), or — when `total_pages > 1` — `"prev_page"`, `"next_page"`, `"first_page"` |
| `prompt_protagonist_name(prompt_text, prefill="")` | Name prompt for `meta.name_prompt`; `prefill` is the name a bare Enter resolves to, shown in brackets; returns the entered string (empty is valid — the caller applies the fallback chain) or `None` on Q |
| `prompt_continue_or_new()` | Returns True (continue) / False (new) |
| `prompt_clear_confirm()` | Returns True/False |
| `prompt_choice(choices)` | Returns 1-based int or None (Q to menu) |
| `prompt_play_again()` | Returns True/False |
| `prompt_saga_select(count, default_index)` | Returns a 1-based chapter index (Enter takes `default_index`) or `"back"` (B / Q) |
| `prompt_chapter_transition()` | After a chaining ending, shows `[C]ontinue / play [A]gain / [M]enu` and returns `"continue"` (also Enter), `"again"` or `"menu"` |
| `prompt_replay_confirm(chapter_titles)` | Prints `Restarting this chapter will erase your progress in: <titles>.` then `Continue? [Y/N]` before erasing downstream chapter progress; returns bool (Enter = no) |

Ending color map: `good` → bright green, `bad` → bright red, `neutral` → bright yellow.

Invalid input is caught and re-prompted in `display.py` — `Engine` never sees bad input.

## Web Home Showcase

The web library screen shows a hand-curated showcase above the numbered list (the CLI picker has none). `web/showcase.json` is `{ "items": [ ... ] }`; array order is display order and the first item is the hero.

| Field | Required | Notes |
|---|---|---|
| `saga` / `story` | Exactly one | A `saga_id`, or the `meta.id` of a story that is not a saga chapter |
| `date` | Yes | `YYYY-MM-DD`, shown as `23 Nov 2026` |
| `teaser`, `notes` | Yes | Plain text, escaped; line breaks kept. Shown under the release tag |
| `version` | No | Defaults to the story's `meta.version`, or the entry chapter's for a saga |

Up to four items are shown. An item that does not resolve (unknown id, saga with `problems`, saga chapter listed as `story`, missing field, bad date, repeat) is skipped and named in the `Author tools:` banner under `?debug`. A missing or broken file leaves the plain library plus the resume bar; it never stops the library loading. `tests/test_web_showcase.py` fails if a committed item does not resolve.

`web/showcase.js` is the pure logic (resolution, chapter-map rows, resume choice, input parsing); `web/showcaseView.js` turns a model into terminal or reader HTML; `app.js` builds the model (`homeModel`). Featured picks take numbers `1`–`N` and the list continues from `N+1` on every page; featured top-level entries leave the list, folders keep everything. A pick's number starts the saga's default chapter, or the story. `I`+number selects a pick and toggles its release tag; `R` resumes the most recent save. `0` is "first page" only on an empty prompt. A saga pane's chapter map never puts an unreached chapter's name in the page unless `?debug`.

In reader mode, focus goes to the control last used (`homeFocus`), else the resume button, else the first pick; paging refocuses the list.

---

## Accessible Mode

The web viewer supports two rendering modes: **terminal mode** (default, existing behaviour) and **reader mode** (light paper theme, semantic HTML, button-driven). The decision of which mode to use is made by `isAccessibleMode()` in `web/app.js` — call it before rendering, not once at boot.

### Priority chain

Three layers evaluated in order. Lower layers only apply when the layer above returns no value:

| Priority | Source | Variable / API |
| --- | --- | --- |
| 1 (highest) | Session toggle | `sessionAccessible` (module var in `app.js`, never written to disk) |
| 2 | Saved preference | `loadTypewriterSettings().accessible_mode` from localStorage |
| 3 (lowest) | Auto-detect | `matchMedia('(prefers-reduced-motion: reduce)').matches` OR `matchMedia('(prefers-contrast: more)').matches` |

```js
function isAccessibleMode() {
  if (sessionAccessible !== null) return sessionAccessible;
  var saved = loadTypewriterSettings().accessible_mode;
  if (saved !== null && saved !== undefined) return saved;
  return matchMedia('(prefers-reduced-motion: reduce)').matches ||
         matchMedia('(prefers-contrast: more)').matches;
}
```

### `accessible_mode` in web localStorage

| Value | Meaning |
|---|---|
| `null` (default) | Auto-detect — check OS media queries |
| `true` | Always reader mode — auto-detect bypassed |
| `false` | Always terminal mode — auto-detect bypassed |

### Toggle surfaces

- **A key** — at the library screen only (terminal mode), sets `sessionAccessible = !isAccessibleMode()`. Session-only; does not write to disk.
- **"Accessible mode" button** — on the accessible library screen, calls `toggleAccessibleMode()`. Same effect.
- **Settings screen row 9** — cycles `null → true → false → null`. Writes to localStorage on Save.

### Non-reader theme (terminal or CRT)

When reader mode is off, the terminal-DOM renderers use the theme from `baseTheme()` in `web/app.js`: the session override from the **P key** (library only; cycles CRT amber → green → white → terminal, not saved), else the **Theme** setting (Display section; `auto | terminal | crt-amber | crt-green | crt-white`, stored as `theme` in the web settings, validated by `THEME_SETTINGS` in `web/typewriter.js`). `auto` is CRT amber. Reader mode still wins whenever `isAccessibleMode()` is true, so OS reduced-motion or more-contrast users get reader, not CRT. CRT is web-only; the CLI has no equivalent setting.

Story colours (`choice.color`, `choice_number_color`) resolve through `resolveColor` to one `--cm-story-<name>` token per colour name: terminal shows the hue, CRT quantizes plain hues to normal phosphor and `white` / `bright_*` to hot. A raw hex colour passes through in terminal and is quantized by luminance in CRT (< 0.2 dim, > 0.6 hot, else normal). A choice with no story colour uses `--cm-choice-num`.

Corrupted `{corrupt}` spans render inside `<span class="cm-corrupt">` (CRT draws a redaction bar): statically through `_assembleHtml` in `web/app.js`, and during typewriter playback through `paintCorrupt` in `web/typewriter.js`, which every typewriter write goes through. A span with a `resolve_style` loses the wrapper once it reads clean.

### Dispatch pattern

One line at the top of each terminal renderer:

```js
function renderGame() {
  if (isAccessibleMode()) { renderAccessibleGame(); return; }
  useReaderTheme(false);
  // ... existing terminal code
}
```

Each accessible renderer calls `useReaderTheme(true)`; each terminal renderer calls `useReaderTheme(false)`. That makes `web/themes/reader.css` (or the terminal theme) the live stylesheet via `applyTheme` in `web/theme.js` and sets `data-theme` on `<html>`. `web/style.css` uses only `--cm-*` variables, so a theme never needs its own rules there; `tests/test_design_tokens.py` rejects hex or colour functions in `style.css`.

Naming convention: `render<ScreenName>()` = terminal renderer, `renderAccessible<ScreenName>()` = accessible renderer.

The accessible renderers (all in `web/app.js`):

- `renderAccessiblePicker()`
- `renderAccessibleFolder()`
- `renderAccessibleResume()`
- `renderAccessibleWarnings()`
- `renderAccessibleGame()`
- `renderAccessibleEnding()`
- `renderAccessibleSettings()`
- `renderAccessibleSpeedPresets()`
- `renderAccessibleSagaHome()`
- `renderAccessibleReplayConfirm()`
- `renderAccessibleTransition()`
- `renderAccessibleErrorScreen()`

### Focus management rule

Every accessible renderer must call `focus()` on the first meaningful interactive element **immediately after setting `app.innerHTML`**. Without this, focus lands on `<body>` and screen reader users must re-navigate from the top of the page on every screen transition.

```js
app.innerHTML = html;
var first = app.querySelector('.r-choice-btn');
if (first) first.focus();
```

### Typewriter prohibition

Never call `startTypewriter()` from any accessible renderer. Prose appears fully rendered immediately. This is consistent with `prefers-reduced-motion` intent and eliminates animation flicker for users who triggered reader mode via the OS motion setting.

### `debugMode` across mode switches

`debugMode` persists when switching between terminal and reader mode. It only resets in `renderLibrary()`. In reader mode, the Debug button in `r-nav` cycles `false → "author" → "all" → false` and re-renders.

## Typewriter Effect

When `typewriter.enabled` is true, `show_node` and `show_ending` stream the main prose character by character via `rich.live.Live`. Insets appear instantly. Any keypress skips to the full text.

After prose finishes, `show_choices` waits 250ms then reveals each line (overlays and choices) at 60ms intervals.

Per-character extra pauses are configurable in `settings.json`:

```json
{
  "typewriter": {
    "enabled": false,
    "delay_ms": 20,
    "pause_ms": 500,
    "punctuation_pauses": {
      ".": 150,
      "!": 150,
      "?": 150,
      "…": 200,
      "—": 100
    }
  },
  "corruption": {
    "enabled": true,
    "intensity": 0.6,
    "intensity_multiplier": 1.0,
    "mode": "consistent",
    "charset": "blocks",
    "custom_chars": "█▓▒░",
    "animate": true,
    "scramble_frames": 85,
    "scramble_delay_ms": 40,
    "resolve_frames": null,
    "resolve_delay_ms": null,
    "cascade_stagger_ms": null
  }
}
```

**Inline Pause Token**

Authors may embed `{pause}` anywhere in node or ending `text` to inject an intentional delay mid-stream during typewriter playback:

```
"text": "You reach for the handle.{pause}The door swings open."
```

The pause duration is `typewriter.pause_ms` (default 500 ms). In non-typewriter mode the token is stripped silently. `{pause}` has no effect in inset or overlay text.

`T` at the story picker toggles the effect for the current session. `settings.json` controls the permanent default.

**Corruption Spans**

Authors wrap phrases in `{corrupt}…{/corrupt}` to mark them for glitch rendering. Optional params control intensity and mode for that span:

| Syntax | Effect |
|---|---|
| `{corrupt}text{/corrupt}` | Inherits node-level and global settings defaults |
| `{corrupt:0.8}text{/corrupt}` | Sets intensity (0.0–1.0) for this span |
| `{corrupt:random}text{/corrupt}` | Sets mode for this span (`consistent` or `random`) |
| `{corrupt:0.8:random}text{/corrupt}` | Sets both — intensity first, then mode |
| `{corrupt:0.8:random:decay}text{/corrupt}` | Sets intensity, mode, and resolve style — span types in corrupted, then settles into clean text via a shrinking-intensity decay |
| `{corrupt:0.8:random:cascade}text{/corrupt}` | Same, but characters lock into their clean value one at a time instead of decaying together |

Params are positional and must appear in order (`intensity:mode:resolve_style`) — a value in the wrong slot is not validated against the other params' formats and is rendered as literal text instead of being applied.

Story-defined `intensity`/`mode` (node or span) now fully **override** the global `Intensity Default`/`Mode Default` settings rather than being multiplied with them — the global settings apply only when the story defines neither. `Intensity Multiplier` is a separate, always-applied accessibility control layered on top of whichever value wins (span → node → global default).

Inheritance chain: span param → node `corruption` field → `settings.json` `corruption` defaults. `resolve_style` follows the same chain but has no global-settings fallback — omitting it everywhere simply means the span never enters a resolve phase.

`{corrupt}` spans are not supported in choice `label` fields. Nested spans are forbidden. Every open tag must have a matching close tag — mismatches raise `StoryValidationError` at load time.

In web accessible mode, all corruption is stripped and original text is shown. The CLI `enabled: false` setting has the same effect.

## Key Design Constraints

- `rich` is imported **only** in `display.py`. If rendering changes, no other module is affected.
- Stories are a **tree** (not a graph) by authoring convention, not engine enforcement — the engine navigates by node ID, so convergent nodes just need `next` to point to the same ID.
- One save slot per story — avoids slot-management UI.
- Save is deleted on ending — a save at an ending node would require distinguishing "just reached" from "resuming at", adding edge cases for no benefit.
- `settings.json` is gitignored (per-user). `settings.example.json` is committed as a template.
- Numeric settings are range-limited. A row's `range` in `SETTINGS_SECTIONS` (`src/config.py`) is mirrored by `SETTING_RANGES` in `web/engine.js`; `tests/test_web_engine.py` fails if the two tables differ, or if a default falls outside its own range. Add a ranged row on both sides, and keep the default inside the range. Use time clamps through `config.clamp_setting` / `corruption_timing` (Python) and `clampSetting` / `corruptionTiming` (JS).
- `tests/test_web.py` (Playwright, Chromium) runs against a local server it starts on the repo root, so it verifies local `web/` changes; `CM_WEB_URL` points it at another address (e.g. the deployed site). Install with `requirements-dev.txt` and `python -m playwright install chromium`; the file is skipped without Playwright, except when `CI` is set. The library's showcase takes the first page's numbers, so the tests page through to find folders and answer the name prompt before gameplay.
- Sagas run in the web player too. `web/saga.js` is a pure port of `src/saga.py` (graph, ordering, reached/active chapters, stats, completion, `problems`); `endingKind` and `buildSeed` live in `web/engine.js`; chapter-entry seeds are stored at `choices-matter:handoff:<chapter_id>` (`{story_id, from_story, state, timestamp}`, same shape as the CLI file) and `buildProgress` in `web/storage.js` assembles the progress snapshot. `app.js` hides non-entry chapters and shows one `[SAGA]` row where the entry chapter would sit, plus a saga home screen, replay-confirm and chain/transition/`saga_end` endings, each with a terminal and a reader renderer (a featured saga also appears in the **Web Home Showcase**). A saga with `problems`, or a duplicate-`meta.id` file whose saga is not in the graph, shows as a `-ERROR` row that opens an error screen (`renderErrorScreen` / `renderAccessibleErrorScreen`); the saga graph is built in CLI file order (`cliOrder`) so the duplicate-id winner matches the CLI; picker rows stay sorted by title. Author tools are URL params: `?debug` lists every chapter on the saga home, `?seed=key=value,...` (requires `?debug`, same parsing as `parse_seed_arg`) overlays flags on cold saga starts only and is never persisted; a bad `seed` shows an `Author tools: ...` banner on the library. Saga ending fields (`next_story`, `saga_end`) are ignored on stories that are not saga chapters. Shared Python↔JS conformance fixtures are not done yet, so keep `web/saga.js` and `src/saga.py` in step by hand.

## Exploration Tooling

For open-ended code-understanding questions ("how does X work", "where is Y
handled", "why does Z happen") — in the main session and in any dispatched
subagent — try `mcp__semble__search` (and `find_related` on a promising hit)
before reaching for Read/Grep/Glob. Read/Grep/Glob remain the right tool once
the exact file is already known: opening a specific file to edit it, reading a
plan/brief/spec, or reading a small config or story JSON.

Don't re-Read a file already Read earlier in this same conversation with the
same range, unless there's specific reason to believe it changed since (an
edit landed, a tool ran that could have modified it, or substantial time/turns
have passed). The content is already in context — reuse it.

## Adding a Story

Drop a `.json` file into `/stories/`. No code changes needed.

## Extension Points

- **Design tokens:** edit `web/tokens.json`, then run `python scripts/build_tokens.py` to regenerate `web/themes/*.css`, `web/themes/tokens.html` and `godot/themes/*.tres` (`--check` exits 1 when any is stale or a contrast pair fails). Three tiers: `palette` (raw hex) → `color` roles → `component`; CSS vars are `--cm-<category>-<role>` (components: `--cm-<component>-<part>`). Every theme must define the same role and component names. Contrast pairs and minimums are declared per theme in `tokens.json`; `tests/test_design_tokens.py` checks drift, contrast, parity and the CRT rules (burn-in is decor only; endings differ by border style). The CRT theme's phosphor colour is chosen by `[data-phosphor=amber|green|white]` on the root element. In `web/style.css`, every `font-size` is a `--cm-size-*` token (1.2 rem scale) and every margin, padding and gap is a `--cm-space-*` token or `0`/`auto` (ch steps in terminal/CRT, rem steps in reader); the terminal's mobile 76ch clamp sits on `:root` (not reader) so the rem tokens shrink with it.
- **Story validator CLI:** `python scripts/validate_story.py stories/your_story.json` — validates schema, reachability, and dead-ends, and warns on unknown keys (with a did-you-mean hint; the known-key tuples in the script must gain any new story field) and, for stories without `saga_id`, on flags that `requires` or inline conditionals need but nothing sets. Accepts multiple files: `python scripts/validate_story.py stories/**/*.json`. Exit codes: 0 = clean, 1 = errors found, 2 = no arguments. Cross-file saga checks run over the files passed together (pass all of a saga's files at once): graph problems and a colliding exported `visited_X` are errors; dangling `next_story` links, exports nothing sets, flags a chapter needs that no parent provides, and a chapter with no chaining or `saga_end` ending are warnings. `--strict` promotes only dangling links to errors. A lone chapter of a `saga_id` gets one "pass sibling chapters together" warning and skips the dangling, export, missing-flag, `saga_title` and `visited_` checks, but still gets the no-chaining warning. A duplicate saga chapter `meta.id` is always one error naming the id and files.
- **Multiple save slots:** Change `SaveManager` to accept a slot index; save path becomes `<story_id>.<slot>.save.json`.
- **Graph branching (convergent nodes):** No engine changes needed — just point multiple `next` values at the same node ID.
- **Godot / host engine binding:** The v1.0 deliverable. A GDScript port reads the same `.json` files and emits signals defined in a signal-API spec (not yet written). Format-changing backlog items (Chapters, Cross-Story Persistent State, Asset Association Layer) must ship before the signal API is frozen. Do not introduce new top-level `node` fields or new reserved flag namespaces without considering their GDScript surface.
