# 22 — Protagonist Name Prompt

**Feature:** An optional pre-game name input screen. The player's name is stored as the reserved `player_name` flag and available as `{player_name}` throughout the story via Variable Text Substitution.

## What the story does

The story declares `name_prompt` and `name_default` in its `meta`. Before the first node loads, the player is asked for their name. That name is then woven into every node: the innkeeper greets them by name, the room inset shows their name on the reservation, the key is engraved with it, and both endings use it — including one ending where the name appears as a standalone overlay text before the ending panel.

## Meta fields

```json
{
  "meta": {
    "name_prompt": "What is your name?",
    "name_default": "the stranger"
  }
}
```

| Field | Required | Notes |
|---|---|---|
| `name_prompt` | No | Non-empty string. Triggers the name prompt screen. The string is shown as the prompt label. |
| `name_default` | No | Non-empty string. Used when the player submits empty input and has not chosen a name in Settings. Requires `name_prompt` to also be set. |

## Launch flow

The prompt fires **whenever a fresh run starts**: on first launch with no save, on **New game** at the "Continue saved game?" prompt, and on **Play again** after an ending. It fires **after content warnings and before the first node**. On save resume, `player_name` is already in the saved state — the prompt is skipped and the saved name is used directly. Because the resume question comes first, a player with a save sees "Continue saved game?" before any name prompt.

### Fallback priority chain

| Condition | `player_name` value used |
|---|---|
| Player submits a non-empty name | Entered name |
| Player submits empty + a name is saved in Settings | Settings `player_name` value |
| Player submits empty + no saved name + story has `name_default` | `meta.name_default` |
| Player submits empty + no saved name + no story default | Built-in `"Felix"` |
| Player presses Q | Return to picker; story not launched |

The saved Settings `player_name` defaults to `""`, which means the player has not chosen a name, so a story's `name_default` applies. A saved name always wins, even one that happens to be `"Felix"`. To clear a saved name, type `-` on the Player name row in Settings. The prompt's hint (`Enter name [X]`) shows the name a bare Enter gives. The same rule is in `main.py` (`_resolve_player_name`) and `web/engine.js` (`resolvePlayerName`).

## `{player_name}` in story text

`{player_name}` is a standard Variable Text Substitution placeholder (see example 21). No special syntax — it resolves the same way as any other `{key}`.

```json
"text": "The innkeeper calls you {player_name}."
```

Works in: node text, insets, overlays. Does **not** work in choice `label` fields — those are excluded from VTS.

## Using `{player_name}` without `name_prompt`

`player_name` is always seeded from settings before the engine starts, even for stories that don't declare `name_prompt`. A story can use `{player_name}` with no prompt — the player's globally saved name appears automatically, or `"Felix"` if none is saved.

## Engine code path

**Provider wiring in `main.py`**:

```python
settings_name = load_settings().get("player_name", "")  # "" = not chosen
initial_state: dict[str, bool | int | str] = {"player_name": _resolve_player_name("", "", settings_name)}
fresh_run_state = (
    (lambda: _prompt_name_state(story, display, settings_name))
    if story.name_prompt
    else None
)
Engine(
    story, save_manager, display, gallery_manager,
    initial_state=initial_state, fresh_run_state=fresh_run_state,
).run()
```

`_prompt_name_state()` runs the prompt and the fallback chain above. It returns `{"player_name": name}`, or `None` if the player pressed Q — the run then aborts back to the picker and any existing save is left untouched.

**`Engine.__init__` `initial_state` parameter** (`src/engine.py:23`):

```python
def __init__(self, ..., initial_state: dict[str, bool | int | str] | None = None) -> None:
    self._initial_state = dict(initial_state) if initial_state else {}
```

**`_resolve_start()` and `_reset()`** — both seed `_state` from `_initial_state`:

```python
self._state = dict(self._initial_state)
```

`_resolve_start()` (new game) and `_reset()` (play again) both go through `_begin_fresh()`, which calls the `fresh_run_state` provider if one was supplied and seeds `_state` from the result; otherwise it seeds from `initial_state`. `player_name` is present from the very first node, and a replay asks for the name again.

**`Story.name_prompt` / `Story.name_default`** (`src/story.py:74–75`) — parsed by `StoryLoader.load()`. Validation rules:
- `name_prompt` if present: must be a non-empty string
- `name_default` if present: must be a non-empty string AND `name_prompt` must also be set

## Display layer

`Display.prompt_protagonist_name(prompt_text, prefill)` renders the prompt label (from `meta.name_prompt`) and a pre-filled text input. Returns the entered string (including empty string) or `None` on Q.

The web player has `renderNamePrompt()` and `renderAccessibleNamePrompt()` in `web/app.js`. The accessible renderer adds `reader-mode` class and focuses the input immediately after rendering (no `startTypewriter` call).

## Settings

`Settings → Player name` (row 9 in both CLI and web settings screens) stores a persistent default under the top-level `"player_name"` key in `settings.json`. This is the first **client variable** — a player-provided value that persists across all stories.

## Key references

| Symbol | Location |
|---|---|
| `Story.name_prompt` / `name_default` fields | `src/story.py:74–75` |
| Validation in `StoryLoader.load()` | `src/story.py:243–280` |
| `_launch_story()` wiring | `main.py` |
| `_prompt_name_state()` | `main.py` |
| `Engine.__init__` `initial_state` / `fresh_run_state` params | `src/engine.py` |
| `_resolve_start()` / `_reset()` seeding | `src/engine.py` |
| `Display.prompt_protagonist_name()` | `src/display.py` |
| `renderNamePrompt()` / `renderAccessibleNamePrompt()` | `web/app.js` |
| `player_name` in `TYPEWRITER_DEFAULTS` | `web/typewriter.js` |
| `createRun` `initialState` param | `web/engine.js` |
| Unit tests | `tests/test_story.py`, `tests/test_config.py`, `tests/test_engine.py`, `tests/test_display.py` |
| JS parity tests | `tests/test_web_engine.py` |
