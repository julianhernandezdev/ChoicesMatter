<p align="center">
  <img src="assets/banner.png" alt="Choices Matter" width="100%">
</p>

<table align="center" width="100%"><tr><td align="center">
<strong>✦ New in v0.11.0</strong> &nbsp;·&nbsp;
<a href="#corrupted-text">Corrupted text</a> — <code>{corrupt}…{/corrupt}</code> spans with scramble-settle animation &nbsp;·&nbsp;
<a href="CHANGELOG.md">Full changelog →</a>
</td></tr></table>

<p align="center"><strong>Every choice leaves a mark. Every ending remembers.</strong></p>

<p align="center">
  <a href="https://julianhernandezdev.github.io/ChoicesMatter/"><img src="https://img.shields.io/badge/▶%20Play%20in%20Browser-238636?style=for-the-badge" alt="Play in Browser"></a>
  &nbsp;&nbsp;
  <a href="#writing-a-story"><img src="https://img.shields.io/badge/📖%20Write%20a%20Story-30363d?style=for-the-badge" alt="Write a Story"></a>
</p>

<p align="center">
  A Python CLI text adventure engine with browser play mode.<br>
  Fully data-driven — stories are <code>.json</code> files, no code required.
</p>

<table align="center">
  <tr>
    <td>🌐 <strong>Browser play mode</strong><br>GitHub Pages, no install needed</td>
    <td>🎭 <strong>Rich flag system</strong><br>Booleans, ints, strings, deltas</td>
  </tr>
  <tr>
    <td>✍️ <strong>Conditional inline text</strong><br>Branch inside prose, no new node</td>
    <td>🤖 <strong>GPT authoring tool</strong><br>ChoicesMatterGPT writes the JSON</td>
  </tr>
  <tr>
    <td>🔤 <strong>Variable text substitution</strong><br><code>{player_name}</code> in any text field</td>
    <td>👤 <strong>Protagonist name prompt</strong><br>Per-story name input, <code>{player_name}</code> token</td>
  </tr>
  <tr>
    <td>💀 <strong>Corrupted text</strong><br><code>{corrupt}…{/corrupt}</code> spans, scramble-settle animation</td>
    <td>⚡ <strong>Typewriter mode</strong><br>Character streaming, punctuation pauses, inline <code>{pause}</code></td>
  </tr>
  <tr>
    <td valign="top">
      <strong>Getting started</strong><br>
      <a href="#requirements">Requirements</a><br>
      <a href="#install">Install</a><br>
      <a href="#running">Running</a><br>
      <a href="#web-player">Web Player</a><br>
      <a href="#configuration">Configuration</a><br>
      <a href="#adding-a-story">Adding a Story</a><br>
      <a href="#validating-a-story">Validating a Story</a><br>
      <a href="#project-structure">Project Structure</a><br>
      <a href="#running-tests">Running Tests</a><br>
      <a href="#contributing">Contributing</a>
    </td>
    <td valign="top">
      <strong>Writing stories</strong><br>
      <a href="#named-styles">Named Styles</a><br>
      <a href="#typewriter-mode">Typewriter Mode</a><br>
      <details>
        <summary><a href="#writing-a-story">Writing a Story</a></summary>
        &nbsp;&nbsp;&nbsp;<a href="#meta">meta</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#nodes">Nodes</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#conditional-choices-flags">Flags</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#obfuscated-choices">Obfuscated choices</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#choice-number-color">Choice colors</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#insets">Insets</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#conditional-overlays">Overlays</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#conditional-inline-text">Conditional inline text</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#variable-text-substitution">Variable substitution</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#protagonist-name-prompt">Protagonist name</a><br>
        &nbsp;&nbsp;&nbsp;<a href="#corrupted-text">Corrupted text</a>
      </details>
    </td>
  </tr>
</table>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/accessibility-WCAG%202.1%20AA-4ea94b" alt="WCAG 2.1 Level AA">
</p>

---

# Choices Matter

## Requirements

| Need | For | Notes |
|---|---|---|
| Python 3.12+ | Everything | CI runs 3.12, 3.13 and 3.14 on Linux, macOS and Windows |
| `rich` | The CLI | Terminal rendering |
| `pytest` | Tests | |
| Node.js | Tests only | `tests/test_web_engine.py` and other web tests run `web/*.js` through Node. CI uses Node 22 |

Nothing is needed to play in the browser: use the [hosted web player](https://julianhernandezdev.github.io/ChoicesMatter/).

## Install

```bash
git clone https://github.com/julianhernandezdev/ChoicesMatter.git
cd ChoicesMatter
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` installs both `rich` and `pytest`. There is no package build: run from the repo root.

## Running

```bash
python main.py
```

The engine discovers every `.json` file under `/stories/` (subfolders become folder rows), presents a numbered picker with node count, endings found and estimated read time, and runs whichever story you select. Stories with an active save show a `● RESUME` badge; stories with content warnings show `[!]`. A multi-chapter saga shows as one `[SAGA]` row. Progress autosaves after every choice. Saves are per-story and deleted automatically when you reach an ending.

At the picker prompt:
- **Number**: select a story or folder
- **Q**: quit
- **B**: back (inside a folder)
- **C**: clear all save data and ending progress (with confirmation)
- **T**: toggle typewriter mode on/off for the session
- **S**: open settings (Typewriter, Display, Corruption and Player sections; writes to `settings.json` on save)
- **A** / **D** / **0**: previous page, next page, first page (shown only when the list spans more than one page; page size is a Display setting, default 5)

### Command-line flags

| Flag | Effect |
|---|---|
| `--debug` | Shows a debug panel of the current flags under the choices, and lists every chapter on a saga's home screen |
| `--all` | With `--debug`: include `visited_*` flags in the debug panel |
| `--seed K=V,...` | With `--debug`: seed flags on a cold chapter start, e.g. `--seed trust=3,key_taken=true`. `true`/`false` become booleans, integers become ints, anything else is a string. Never saved |

## Web Player

The browser version is at [julianhernandezdev.github.io/ChoicesMatter](https://julianhernandezdev.github.io/ChoicesMatter/). It plays the same story files, including sagas, and adds a reader (accessible) mode and a CRT theme. Saves live in the browser's `localStorage`, separate from the CLI's `/saves/`.

To run it from your checkout, serve the **repo root** (`index.html` is at the root, not in `web/`):

```bash
python -m http.server 8766
# open http://localhost:8766/index.html
```

The web player reads its story list from `web/stories.json`. After adding, renaming or moving a story, regenerate it:

```bash
python scripts/sync_stories.py
```

Author tools are URL parameters: `?debug` lists every chapter on a saga's home screen, and `?debug&seed=trust=3` seeds cold chapter starts (same parsing as `--seed`).

## Configuration

Settings live in `settings.json` at the repo root. It is gitignored and optional: a missing or malformed file falls back to built-in defaults. Two ways to create it:

- Press **S** at the picker and save. The whole config, defaults included, is written.
- Copy `settings.example.json` to `settings.json` and edit it. The example lists every key with its default.

| Key | What it controls |
|---|---|
| `player_name` | Saved protagonist name. `""` means not chosen (see [Protagonist Name Prompt](#protagonist-name-prompt)) |
| `picker.page_size` | Stories per picker page (1 to 50, default 5) |
| `typewriter` | Character streaming, speed, `{pause}` length, punctuation pauses (see [Typewriter Mode](#typewriter-mode)) |
| `overlay`, `styles` | Default overlay style and named styles (see [Named Styles](#named-styles)) |
| `corruption` | Glitch text defaults and animation timing (see [Corrupted Text](#corrupted-text)) |

A value of the wrong type keeps its default without affecting the rest of the file, and numbers are clamped to their allowed range when used. Changes made in the settings screen take effect on the next launch. Web player settings are separate and stored in the browser.

## Writing a Story

> [!TIP]
> [ChoicesMatterGPT](https://chatgpt.com/g/g-6a07ba3fe91881918378538ca6cbfe8f-choicesmattergpt) is a custom GPT trained on this format — describe your story and it generates valid JSON.

Stories are JSON files with two top-level keys: `meta` and `nodes`.

### `meta`

```json
{
  "meta": {
    "id": "your_story_id",
    "title": "Display Title",
    "version": "1.0",
    "author": "Your Name",
    "start_node": "intro",
    "est_time": "15–25 min"
  }
}
```

`id` is used as the save file key. `start_node` must match a key in `nodes`. `est_time` is optional — if omitted, the engine auto-computes it from word count. `warnings` is optional — a list of strings shown in a yellow warning panel before launch; affected stories are marked `[!]` in the picker. `auto_visited_flags` defaults to `true` — see the Flags section below.

`name_prompt` is optional — a non-empty string that triggers a name input screen after content warnings and before the first node. The entered name is stored as `player_name` and available as `{player_name}` in any text field. `name_default` is optional — a per-story fallback used when the player submits empty input; requires `name_prompt` to also be set.

`saga_id`, `saga_title` and `chapter_label` are optional and only used by multi-chapter stories — see **Sagas** below.

### Nodes

Each node is a keyed object:

```json
"intro": {
  "text": "You wake up in a dim room.",
  "choices": [
    { "label": "Try the door", "next": "try_door" },
    { "label": "Search the desk", "next": "search_desk" }
  ]
}
```

**Ending nodes** — use `is_ending: true` and set `ending_type` to `good`, `bad`, or `neutral`:

```json
"escaped": {
  "text": "You slip out into the night. You made it.",
  "choices": [],
  "is_ending": true,
  "ending_type": "good"
}
```

An empty `choices` array is always treated as an ending, even without `is_ending: true`.

### Conditional Choices (Flags)

Choices support `requires` and `sets` to gate and track state. State values can be **booleans**, **integers**, or **strings**.

**`sets`** — applies values to the player's state when this choice is taken:

```json
{ "sets": { "has_key": true } }           // boolean flag
{ "sets": { "trust": 3 } }                // absolute integer
{ "sets": { "trust": "+1" } }             // delta — adds 1 (unset key defaults to 0)
{ "sets": { "trust": "-2" } }             // delta — subtracts 2
{ "sets": { "faction": "red" } }          // string assignment
```

**`requires`** — hides the choice entirely if conditions are not met:

```json
{ "requires": { "has_key": true } }                    // boolean match
{ "requires": { "has_key": false } }                   // also true if has_key was never set
{ "requires": { "trust": 3 } }                         // integer threshold (trust ≥ 3)
{ "requires": { "faction": "red" } }                   // string exact match
{ "requires": { "faction": ["red", "blue"] } }         // string membership (any of)
```

Multiple conditions in one `requires` dict are ANDed — all must pass for the choice to appear.

State accumulates across the run and is persisted in the save file.

**Auto-visited flags:** The engine automatically sets `visited_<node_id>: true` each time a node is entered. Use these in `requires` to create revisit-aware content with no `sets` boilerplate:

```json
{
  "label": "You remember this room. Check the panel again.",
  "next": "panel_check",
  "requires": { "visited_generator_room": true }
}
```

> [!WARNING]
> The `visited_` prefix is reserved — setting it via `choice.sets` raises a validation error. Set `"auto_visited_flags": false` in `meta` to opt out of automatic tracking.

### Obfuscated Choices

Choices with `"obfuscated": true` render as `[REDACTED ██████]` in the choice list. The player can still select the option — they just don't know what it is until after. Use it for irreversible decisions or choices the character makes without fully understanding what they're doing:

```json
{ "label": "Pull the lever", "next": "consequences", "obfuscated": true }
```

### Choice Number Color

Two-level color system for choice number prefixes. Set `"choice_number_color"` on a node as a fallback for all its choices, then override per-choice with `"color"`:

```json
"platform_7": {
  "choice_number_color": "bright_red",
  "choices": [
    { "label": "Run.", "next": "escape", "color": "green" },
    { "label": "Stay.", "next": "caught" }
  ]
}
```

Use color to signal emotional register, not decoration. `"bright_red"` for danger, `"green"` for safety, `"yellow"` for uncertainty. Both accept any `rich` color name or hex (e.g. `"#ffaa00"`).

### Insets

Nodes can have `insets` — styled lines rendered **inside** the story panel, above or below the main text, separated by a dim rule. Use them for timestamps, log entries, documents, or any in-world text that belongs inside the scene rather than around it:

```json
"intro": {
  "insets": [
    { "text": "Platform 3  —  23:58", "position": "before", "style": "system" }
  ],
  "text": "You've missed the last train...",
  "choices": [...]
}
```

| Field | Required | Notes |
|---|---|---|
| `text` | Yes | Line of text shown inside the panel |
| `position` | No | `"before"` (default) or `"after"` the main text |
| `style` | No | Named style key — see below; `""` renders as dim italic |
| `requires` | No | Same flag dict as choices — hides inset if not matched |

### Conditional Overlays

Nodes can have `overlays` — flavour lines that appear conditionally before or after the choice list, based on what the player knows:

```json
"use_key": {
  "text": "The key fits. The lock turns.",
  "overlays": [
    {
      "text": "Harrow's words surface: 'The guard has a weakness for silver.'",
      "requires": { "logbook_read": true },
      "position": "before",
      "style": "echo"
    }
  ],
  "choices": [...]
}
```

| Field | Required | Notes |
|---|---|---|
| `text` | Yes | Whispered line of text |
| `position` | No | `"before"` (above choices) or `"after"` (below choices, default) |
| `style` | No | Named style key — see below; `""` uses the default overlay style |
| `requires` | No | Same flag system as choices; omit to show unconditionally |

Multiple overlays can stack; `before` and `after` accumulate independently. On ending nodes, all overlays appear before the ending panel.

### Conditional Inline Text

Write conditional spans directly inside any `text` field — node text, inset text, or overlay text — without branching to a separate node:

```
{flag?shown when true|shown when false}
```

The false branch is optional; omitting it collapses to nothing when the flag is unset:

```json
"lobby": {
  "text": "The receptionist {is_staff?gives you a professional nod.|watches you carefully.}",
  "insets": [
    { "text": "{is_staff?STAFF ACCESS GRANTED}", "position": "before", "style": "system" }
  ],
  "choices": [...]
}
```

Truthiness mirrors the flag system: `true`, integer ≥ 1, and non-empty strings resolve to the true branch; `false`, `0`, `""`, and missing flags resolve to the false branch. Flag names must match `\w+` (letters, digits, underscores).

### Variable Text Substitution

Write `{key}` inside any text field — node text, insets, or overlays — and the engine replaces it at runtime with the current value of that flag:

```json
"text": "Welcome back, {player_name}. You have {coins} gold coins."
```

- Missing keys leave the placeholder intact (`{unknown_flag}` stays as-is)
- Substitution runs **before** conditional inline resolution, so substituted values can appear inside `{flag?...}` branches:

```json
"text": "{known?Hello, {player_name}!|Hello, stranger!}"
```

> [!WARNING]
> `{pause}` is reserved by the typewriter system — don't use it as a flag name. `player_name` is reserved for the protagonist name feature.

### Protagonist Name Prompt

Add `name_prompt` to `meta` to ask the player for a name before the first node:

```json
{
  "meta": {
    "name_prompt": "What is your name, Detective?",
    "name_default": "The Detective"
  }
}
```

- `name_prompt` — text shown on the name input screen (triggers the feature)
- `name_default` — fallback used when the player submits empty input and has not chosen a name in Settings (optional; requires `name_prompt`)
- The entered name is stored as `player_name` and available as `{player_name}` anywhere via variable substitution
- Prompt is skipped on save resume — the saved name is used directly
- Players can set a persistent name via **Settings → Player name** (empty by default; type `-` there to clear it). Order: typed name, then the saved name, then the story's `name_default`, then `Felix`

> [!NOTE]
> Stories that use `{player_name}` without `name_prompt` will use the player's saved name, or `Felix` if none is saved. You don't need a prompt to use the token.

### Sagas (Multi-Chapter Stories)

A story can end by handing the player into another story file. Give every chapter the same `meta.saga_id` and mark chaining endings with `next_story`. Once a saga has two or more chapters, the **first** chapter (the one nothing chains into) must have a `saga_title` and every other chapter must not:

```json
"e_left": {
  "text": "You reach the far post together.",
  "choices": [],
  "is_ending": true,
  "next_story": "saga_demo_ch2a",
  "exports": ["trust", "visited_bridge"]
}
```

- `next_story` is the next chapter's `meta.id`. Different endings may point at different chapters (branching), and two chapters may point at the same one.
- `exports` lists the flags that carry over, under the same names. Nothing else carries. `player_name` always does, and a chapter reached this way skips its own `name_prompt`.
- `chapter_transition: true` skips the ending screen: the node shows as a normal scene, then the next chapter starts.
- `saga_end: true` marks the finale ("End of saga"). An ending with none of these fields is an ordinary dead end.
- The picker shows one **[SAGA]** row per saga. Selecting it opens a chapter list (the saga home screen) where you can continue or replay; replaying an earlier chapter asks before erasing progress in later ones.
- Test a late chapter with `python main.py --debug --seed trust=3` (`--debug` lists every chapter of the saga; `--seed` seeds cold chapter starts and is never saved).
- Sagas (multi-chapter stories) play in both the CLI and the web player.

See `stories/sagas/24_saga_*.json` and `education/24_chapters_sagas.md`.

### Corrupted Text

Wrap any text in `{corrupt}…{/corrupt}` to render glitched characters at runtime:

```json
"text": "{corrupt:0.8:random}THE SIGNAL IS NOT —— ARTEFACT{/corrupt} — it responded."
```

All params are optional and positional, in the order `intensity:mode:resolve_style`. `intensity` is a float 0 to 1 controlling how many characters are replaced. `mode` is `consistent` (same characters every render, a stable glitch) or `random` (different each time). `resolve_style` is `decay` or `cascade`: the span types in corrupted, then settles into its clean text. Without it, the span stays corrupted.

Set a **node-level baseline** via `node.corruption` to corrupt all text in that node without repeating the span on every field:

```json
"corrupted_room": {
  "corruption": { "intensity": 0.4, "mode": "consistent" },
  "text": "The label is barely readable. {corrupt:0.9:random}DANGER{/corrupt}"
}
```

Inline span params override the node baseline, and a story-defined value (span or node) overrides the global `corruption.intensity` and `corruption.mode` defaults; the globals apply only when the story sets neither. `corruption.intensity_multiplier` is an accessibility control applied on top of whichever intensity wins.

Configure globally:

```json
{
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

| `charset` | Characters used |
|---|---|
| `blocks` (default) | `█ ▓ ▒ ░` |
| `symbols` | `# @ ! ? & * ~` |
| `diacritics` | Combining Unicode diacritic marks |
| `custom` | The characters in `"custom_chars"` |

When `animate: true` and typewriter mode is on, each span first scrambles (`scramble_frames` frames of noise at `scramble_delay_ms` each), then settles to its corrupted form. A span with a `resolve_style` then resolves into clean text; `resolve_frames`, `resolve_delay_ms` and `cascade_stagger_ms` time that phase and fall back to the scramble timing when `null`. Any keypress skips ahead. Full reference: [`education/23_corrupted_text.md`](education/23_corrupted_text.md).

> [!NOTE]
> Accessible mode strips all corruption — reader mode always shows plain text regardless of story or settings configuration.

## Named Styles

Both overlays and insets accept a `style` field. The built-in named styles are:

| Name | Color | Look | Prefix | Use for |
|---|---|---|---|---|
| `whisper` | cyan | dim italic | `✦ ` | Quiet asides, intimate atmosphere |
| `echo` | blue | dim italic | `~ ` | Distant voices, remembered words, intrusive thoughts |
| `warning` | yellow | bold | `⚠ ` | Danger signals, urgent realisations |
| `memory` | magenta | dim italic | `◈ ` | Flashbacks, implanted memories, recollections |
| `system` | white | dim | _(none)_ | Timestamps, logs, documents, clinical text |

### Customizing Styles

Copy `settings.example.json` to `settings.json` (gitignored, per-user). Override any built-in style or add your own:

```json
{
  "styles": {
    "warning": { "color": "red" },
    "classified": { "color": "green", "dim": true, "italic": false, "bold": false, "underline": false, "strike": false, "prefix": "[REDACTED] " }
  },
  "overlay": {
    "color": "cyan",
    "dim": true,
    "italic": true,
    "prefix": "✦ "
  }
}
```

`overlay` sets the default style for overlays with no `style` key. Missing or malformed `settings.json` silently falls back to built-in defaults.

> [!NOTE]
> `settings.json` is gitignored — it's per-user and never committed. Copy `settings.example.json` to get started.

## Typewriter Mode

Enable character-by-character text streaming in `settings.json`:

```json
{
  "typewriter": {
    "enabled": true,
    "delay_ms": 35,
    "pause_ms": 500,
    "punctuation_pauses": {
      ".": 550,
      "!": 250,
      "?": 350,
      "…": 700,
      "—": 600
    }
  }
}
```

- `delay_ms`: base delay per character in milliseconds
- `pause_ms`: length of the inline `{pause}` token (below)
- `punctuation_pauses`: extra pause (ms) after specific characters, 0 to 2000; set any to `0` to remove it
- Press any key mid-animation to skip to the full text
- After prose finishes, choices stagger in at 60ms each after a short breath
- Toggle on/off at the story picker with **T** without editing `settings.json`

**Inline pause token** — embed `{pause}` anywhere in node or ending `text` to inject a deliberate mid-stream delay:

```json
"text": "You reach for the handle.{pause}The door swings open."
```

The pause duration is `typewriter.pause_ms` (default 500 ms). In non-typewriter mode the token is stripped silently.

## Adding a Story

Drop any `.json` file into `/stories/`. No code changes needed for the CLI. For the web player, also run `python scripts/sync_stories.py` to regenerate `web/stories.json`.

> [!NOTE]
> Malformed stories show as `-ERROR` in the picker and can be selected to display the validation message — the engine never crashes at startup.

Stories can be organised into subfolders inside `/stories/`. The picker shows each subfolder as a named folder entry with a story count; selecting it drills into a sub-screen. Root stories always appear alongside folders.

## Validating a Story

```bash
python scripts/validate_story.py stories/your_story.json
```

Checks schema (via the engine's own loader), reachability (BFS from `start_node`), and dead-ends (reachable nodes with empty `choices` and no `is_ending`). Accepts multiple files:

```bash
python scripts/validate_story.py stories/horror/*.json stories/sci-fi/*.json
```

Pass all of a saga's files together to check the whole saga (dangling links, cycles, exports); add `--strict` to treat a missing next chapter as an error.

Output: `WARN` for unreachable nodes, unknown keys (usually typos, with a suggested spelling), saga warnings and, outside sagas, flags a story needs but nothing sets; `ERROR` for dead-ends, schema failures (including a key written twice in the same object) and saga graph problems. Exit codes: `0` = clean, `1` = errors found, `2` = no arguments.

## Project Structure

```
main.py                    Entry point — story picker, wires components
src/engine.py              Game loop, navigation, save triggers, ending detection
src/story.py               Data models (Story, Node, Choice, Overlay, Inset), loader, validation
src/save.py                Persistent save state — read/write/delete per story
src/gallery.py             Ending gallery — tracks found endings across runs
src/display.py             All rich rendering — nothing else imports rich
src/config.py              Loads settings.json, merges with defaults
src/saga.py                Chapter graph (sagas) — pure logic, no I/O
src/corruption.py          Resolves {corrupt} spans and node corruption baselines
scripts/validate_story.py  Story validator: schema, reachability, dead-ends, saga checks
scripts/sync_stories.py    Regenerates web/stories.json manifest from stories/
scripts/build_tokens.py    Generates web/themes/ and godot/themes/ from web/tokens.json
index.html                 GitHub Pages entrypoint for browser play
web/app.js                 Browser play mode: rendering, screen state, UI logic
web/engine.js              Browser engine: pure game logic (no DOM)
web/saga.js                Browser port of src/saga.py
web/storage.js             Browser storage: save/gallery/seeds via localStorage
web/typewriter.js          Browser typewriter: animation and settings
web/showcase.js            Home showcase logic (curated in web/showcase.json)
web/tokens.json            Design tokens, source for web/themes/*.css
web/style.css              Browser play mode styling (token variables only)
web/stories.json           Static manifest of bundled stories (generated)
godot/themes/              Generated Godot Theme stubs (experimental)
tests/                     pytest suite; web tests run web/*.js through Node
education/                 One feature guide per example story, plus feature-reference.md
accessibility/             WCAG 2.1 AA docs: implementation guide, screen reader test scripts, renderer patterns
docs/projectmanagement/    Architecture, backlog, runbook, release process

/stories             Drop .json story files here, auto-discovered at startup (subfolders supported)
/saves               Auto-generated: .save.json, .gallery.json and saga .handoff.json files per story
settings.example.json  Committed template with every setting and its default
```

For engine internals, the full story format and design constraints, see [`CLAUDE.md`](CLAUDE.md) and [`docs/projectmanagement/Architecture.md`](docs/projectmanagement/Architecture.md).

## Running Tests

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest
```

This is what CI runs. Node.js must be on your `PATH` for the web engine tests. `tests/test_web.py` drives the web player in Chromium through Playwright against a throwaway local server that serves your checkout, so it catches local web regressions. Set `CM_WEB_URL` to point it at another address, for example the deployed GitHub Pages site. Without Playwright installed that file is skipped (on CI it fails instead); `python -m pytest --ignore tests/test_web.py` is the fast run without a browser (about 5 s).

If you edit `web/tokens.json`, regenerate the themes with `python scripts/build_tokens.py` (`--check` fails when output is stale).

## Contributing

Suggestions, bug reports, and code contributions are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the full guide.

The short version:
- **Feature idea** → open a GitHub Issue with the `suggestion` label, or PR [`SUGGESTIONS.md`](SUGGESTIONS.md) directly using the template at the bottom of that file
- **Bug** → open a GitHub Issue with steps to reproduce
- **Code PR** → check that the feature is accepted in `SUGGESTIONS.md` first, include tests, keep it focused

<details>
<summary>AI use disclosure</summary>

This project was built in close collaboration with [Claude](https://claude.ai) (Anthropic). The engine, story format, and tooling were developed using Claude Code as a coding assistant. Most story content was written by Claude under human direction — concept, structure, curation, and all design decisions are the author's own. Commits co-authored by AI include a `Co-Authored-By: Claude` trailer in the commit message.

</details>
