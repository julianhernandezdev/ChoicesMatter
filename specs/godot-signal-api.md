# Spec: Godot Signal / Event API

**Status:** Draft (spec only, no engine code)
**Roadmap:** Godot v1.0 Critical Path item 4. Normally follows Cross-Story Persistent State and the Asset Association Layer, which are not built yet.
**Confidence tags:** `[known]` read directly from the code, `[inferred]` reasoned from it, `[speculative]` a guess to be confirmed.
**Provisional marker:** sections or fields tagged **PROVISIONAL(globals)** depend on `global.*` flags and `saves/global.json`. Those tagged **PROVISIONAL(assets)** depend on `node.assets`. Neither exists yet. Everything else is written against the format and engine as of this draft (Chapters/Sagas CLI shipped on `main`).

---

## Context

The Python `Engine.run()` is a blocking loop that calls `Display` directly: `show_node`, `show_choices`, `prompt_choice`, `show_ending`, `prompt_chapter_transition`, `prompt_play_again`, `prompt_continue_or_new`, `show_save_indicator` [known, `src/engine.py`]. The web player runs the same semantics as pure functions in `web/engine.js` driven by `app.js`. Neither shape ports to Godot, where the engine must not block, UI is a scene tree, and the host game wants to react to story events (play a sound on a flag change, unlock an achievement on an ending).

This spec defines the contract between a GDScript engine (`ChoicesMatter-Godot`) and the host game: the outbound **signals**, the inbound **commands**, the **pull getters**, and the **ordering rules** that make behaviour match the Python reference. It does not define rendering, settings, or themes (`godot/themes/` is separate and experimental).

Design principles carried over from `Architecture.md`: content is data, pure logic with I/O at the edges, `Display` is passive and `Engine` is the only coordinator.

## Decision

### 1. Shape: a state machine with phases

The engine is a `RefCounted` (`CMEngine`) with an explicit phase. It emits a signal when it enters an **awaiting** phase and then goes silent until the matching command arrives. This replaces every blocking `Display.prompt_*` call.

| Phase | Entered when | Awaiting command | Python equivalent |
|---|---|---|---|
| `idle` | before `start()` / after `run_finished` | `start` | not running |
| `await_resume` | a valid save exists | `answer_resume(continue: bool)` | `prompt_continue_or_new` |
| `await_fresh_state` | fresh start and a provider is configured | `provide_fresh_state(request_id, seed \| null)` | `fresh_run_state()` callable |
| `await_choice` | a non-ending node is presented | `choose(index)` | `prompt_choice` |
| `await_chain_answer` | ending kind `chain` | `answer_chain("continue" \| "again" \| "menu")` | `prompt_chapter_transition` |
| `await_transition_ack` | ending kind `transition` | `acknowledge_transition()` | `show_chapter_transition` keypress |
| `await_play_again` | ending kind `plain`, `saga_end` or `dangling` | `answer_play_again(bool)` | `prompt_play_again` |
| `finished` | run over | none (then `idle`) | `run()` returns |

Commands sent in the wrong phase, or with a bad argument (`choose` out of range), are not exceptions. The engine emits `command_rejected(command, phase, reason)` and changes nothing.

### 2. Signals

Payloads are `Dictionary`s with documented keys, not typed classes (see Tradeoffs). Every payload carries `story_id`. Unknown keys must be ignored by hosts, which is what lets minor versions add keys.

**Run lifecycle**

| Signal | Payload | Notes |
|---|---|---|
| `run_started` | `story_id`, `mode` (`fresh` \| `resumed`), `state` (full snapshot), `node_id` | Emitted after the seed or save is resolved. The seed is not replayed as flag changes: use `state`. |
| `run_finished` | `story_id`, `outcome` | `outcome.kind` is `chain` (`next_story`, `from_story`), `quit`, `aborted` (fresh-state provider returned null), `declined_replay`, or `menu`. Python returns `ChainResult` for `chain` and `None` for the rest; the finer reasons are additive. |

**Presentation**

| Signal | Payload | Notes |
|---|---|---|
| `node_presented` | `view`, `cause` (`start` \| `resume` \| `advance`) | One per render pass. Replaces `show_node` + `show_choices`. |
| `ending_reached` | `view`, `kind` | Replaces `show_ending`. `kind` is `plain`, `saga_end`, `dangling`, `chain`. `closing` is `"End of saga"`, `"To be continued"` or absent [known, `_CLOSING_LINES`]. |
| `transition_presented` | `view` | Replaces `show_chapter_transition`. Unlike endings it carries insets, because the transition renders as a normal story panel [known]. |

`view` keys: `node_id`, `scene` (carry-forward already applied, so a node without `scene` inherits the last one [known]), `text` (segments, see Corruption), `insets_before`, `insets_after`, `overlays_before`, `overlays_after` (each item `{text: segments, style}`), `choices` (visible only, each `{index, label, color, obfuscated}` where `index` is the position in the visible list that `choose` takes, and `source_index` is the position in `node.choices`), `choice_number_color`, `ending_type` (nullable: a node with no visible choices is an ending even without `is_ending`, so `ending_type` may be absent [known]), **PROVISIONAL(assets)** `assets` (opaque dict, passed through untouched).

Ending views carry no insets on non-transition endings, matching `show_ending` [known]. See RISKS "No validator check for insets on ending nodes".

**State and flags**

| Signal | Payload | Notes |
|---|---|---|
| `choice_taken` | `from_node`, `source_index`, `next` | Emitted before any state change. For achievement and analytics hooks. |
| `flags_changed` | `changes: Array[{key, old, new, cause}]` | One batched signal per advance. `cause` is `choice_sets` or `auto_visited`. Sets first, then the `visited_<next>` flag, matching `_advance` [known]. **PROVISIONAL(globals):** each change gains `scope` (`run` \| `global`); global keys carry the `global.` prefix. |

Batched, not per-flag, so a HUD updates once per advance. A host that wants per-key signals can filter the array.

**Persistence (notifications; I/O itself goes through the store, section 4)**

| Signal | Payload |
|---|---|
| `save_written` | `story_id`, `node_id` (replaces `show_save_indicator`) |
| `save_deleted` | `story_id`, `reason` (`ending` \| `new_game` \| `reset`) |
| `gallery_updated` | `story_id`, `endings_found`, `is_new` |
| `handoff_written` | `to_story`, `from_story`, `keys` (exported flag names present, plus `player_name`) |
| `handoff_withdrawn` | `story_id` (play [A]gain at the chain prompt) |
| **PROVISIONAL(globals)** `global_state_changed` | `changes` (same shape as `flags_changed`) |

**Host-input requests**

| Signal | Payload | Answered by |
|---|---|---|
| `resume_requested` | `story_id`, `node_id`, `timestamp` | `answer_resume` |
| `fresh_state_requested` | `request_id`, `story_id` | `provide_fresh_state` |
| `chain_answer_requested` | `next_story`, `from_story` | `answer_chain` |
| `play_again_requested` | `story_id`, `ending_kind` | `answer_play_again` |

**Errors**

`command_rejected(command, phase, reason)` only. Story load and validation errors are not engine signals: `StoryLoader` runs before an engine exists and returns an error result, same as Python's fail-fast-at-load rule.

### 3. Commands and getters

Commands: `start(story, options)`, `choose(index)`, `answer_resume(bool)`, `provide_fresh_state(request_id, seed)`, `answer_chain(String)`, `acknowledge_transition()`, `answer_play_again(bool)`, `quit()`.

Getters (pull, for UI that mounts late and for a debug panel replacing `show_choices(debug_state=...)`): `get_phase()`, `get_state() -> Dictionary` (copy), `get_node_id()`, `get_history() -> Array[String]`.

### 4. Persistence goes through an injected store

The engine does no file I/O. It takes a `CMStore` with the same operations as `SaveManager` and `GalleryManager` (`load_save`, `write_save`, `delete_save`, `load_handoff`, `write_handoff`, `delete_handoff`, `record_ending`, `get_found`). The default Godot implementation writes `user://saves/` using the **same JSON shapes** as `src/save.py`, so the existing fixtures and damaged-file tests carry over [known: unreadable or wrongly typed saves load as absent]. **PROVISIONAL(globals):** the store gains `load_global` / `write_global`. Signals are notifications after the store call succeeds.

### 5. Ordering rules (normative)

These are what a conformance test asserts.

**One advance** [known, `_advance`]:
`choice_taken`, then `flags_changed` (sets, then `visited_<next>`), then history append and node pointer move, then `save_written`, then `node_presented`. The save holds the node the player is about to see.

**Ending:** all bookkeeping completes before `ending_reached` (or `transition_presented`) is emitted and before the engine awaits input: `gallery_updated`, `save_deleted(ending)`, then `handoff_written` for `chain` and `transition`. Python already does this for `transition` ("so quitting loses nothing") but records plain and chain endings after `show_ending`. Commit-before-present is safe for all kinds and removes the crash window [inferred]. See Deltas.

**Kind precedence:** `saga_end` > `dangling` > `transition` > `chain` > `plain` [known, `_ending_kind`]. `known_chapter_ids` must come from validated `meta.id` values.

**Chain prompt:** `again` withdraws the seed just written (`handoff_withdrawn`), resets, and starts a fresh run. `menu` finishes with `outcome.kind = menu`. The engine never launches the next chapter; the host chain loop does (Python: `ChainResult` and `_play_chapter` in `main.py`).

**Re-entrancy:** Godot signals run handlers synchronously. The engine emits nothing after an awaiting signal until a command arrives, and hosts should call commands via `call_deferred` from inside a handler. A command received while the engine is mid-transition is rejected, not queued [inferred].

### 6. Corruption and text

The engine resolves text exactly as Python does: `substitute_vars`, then `resolve_inline`, then `resolve_corruption` [known, `_pt` in `run`]. Corruption crosses the API as data, not animation:

- `text` is an array of plain `String` or span dicts `{text, intensity, mode, seed, resolve_style}`. `intensity`, `mode` and `resolve_style` are null when neither span nor node set them; the host then applies its own settings defaults. `resolve_style` has no global fallback [known].
- Scramble, decay and cascade timing, typewriter streaming, and the `corruption.enabled` / accessible-mode "strip to original text" decisions are **host presentation**, not engine behaviour. The Godot library ships a pure helper (`CMCorruption`) for rendering a span at a given frame, tested against golden vectors generated from `src/corruption.py`.
- Plain segments may still contain `{pause}`. `substitute_vars` leaves it alone because no `pause` flag exists [known]. The host strips it or uses it as a typewriter delay; the library ships `CMText.split_pauses`.
- Choice `label` is never templated or corrupted [known].

### 7. Layer 2: session signals (thin, host-side)

`main.py`, not `Engine`, owns the content-warning screen, the name prompt, the composed fresh-run provider, the replay confirmation and the chain loop. A Godot host game needs the same hooks, so the library exposes a small `CMSession` that ports that logic (built on a `CMSagaGraph` port of `src/saga.py`):

`content_warnings_requested(title, warnings)`, `name_prompt_requested(prompt_text, prefill)`, `replay_confirm_requested(chapter_titles)`, each answered by a command. The provider order is fixed: confirm, resolve the seed, erase downstream progress last, so aborting the name prompt erases nothing [known, `_saga_fresh_run_state`]. Saga home, picker, settings and title screens are game UI and out of scope. `CMSagaGraph` is exposed as pure queries (`reached`, `active`, `stats`, `default_chapter`, `problems`), not signals. [inferred] This layer gets its own short follow-up spec once the engine signals are agreed; it is listed here so the engine API does not paint it into a corner.

### 8. Versioning

`CMEngine.SIGNAL_API_VERSION = "0.1.0"` until v1.0. Within a major version, adding signals or payload keys is allowed and removing or renaming is not. v1.0 is declared only after the two PROVISIONAL dependencies ship and this document is re-read against them.

### 9. Provisional sections in detail

**PROVISIONAL(assets): `node.assets`.** Optional, ignored by CLI and web. The engine copies it into `view.assets` unmodified and does not validate its contents. Whether choices or `meta` also carry assets is undecided, so the API reserves no key for them. [speculative] Asset keys likely need a resolution step in the host (res:// vs user://), which is out of the engine's hands.

**PROVISIONAL(globals): `global.*`.** Collision found while writing this [known]: inline conditionals and `{key}` substitution only match `\w+`, so a flag named `global.coins` cannot be referenced inline (CLAUDE.md states dotted names are excluded). `requires` / `sets` work with any string key. The Cross-Story Persistent State design must choose between widening the inline regex (a format change in Python, JS and Godot) or making globals `requires`/`sets`-only. This spec assumes the second [speculative] and tags globals via the `scope` field so either choice fits. Also undecided: whether globals persist on every change or at endings, which decides when `global_state_changed` fires relative to `save_written`.

## Tradeoffs

| Choice | Alternative | Why this |
|---|---|---|
| Phase machine plus request/response signals | GDScript `await` on host callables (mirrors Python's `fresh_run_state` callable) | Same wire contract works from C#, GDExtension and tests, and is inspectable (`get_phase`). GDScript hosts can still wrap each pair in `await`. |
| `Dictionary` payloads with documented keys | Typed `RefCounted` classes | Maps 1:1 to the JSON and the Python/JS objects, and additive keys cost nothing. Loses static typing; thin typed accessors can be added later without a break. |
| One `node_presented` carrying choices | Separate `node_entered` and `choices_presented` | Python and JS always render both together; a resume lands on a node without "entering" it, so an `entered` event would lie. `cause` covers the distinction. |
| Batched `flags_changed` | One signal per flag | One UI refresh per advance. Per-flag is a trivial host filter. |
| Engine does no I/O (store injected) | Engine writes `user://` itself | Matches Architecture principle 4 and keeps tests free of disk. |
| Corruption as data, animation in host | Engine emits animation frames | Animation is timing and rendering. `Display` owns it in Python, and settings (speed, accessibility) are host-owned. |

## Risks

1. **Python and JS already diverge, so the Godot port must pick a side.** [known, from reading both engines]
   - `requires: {x: 0}` with `x` unset passes in Python (unset counts as 0, `0 < 0` false) and fails in JS (`Number.isInteger(undefined)` false). Same for negative thresholds.
   - Corruption seed `_text_seed` sums `ord(c)` in Python (code points) and `charCodeAt` in JS (UTF-16 units), so a span containing non-BMP characters (emoji) gets different seeds. GDScript strings are code points, so Godot would match Python [inferred].
   - `{flag}` substitution of a boolean gives `True` in Python and `true` in JS (CLAUDE.md notes this). GDScript `str(true)` gives `true` [inferred].
   - Recommendation: Python is normative for the first two, and the third needs an explicit decision before freeze (see Next steps). Fixing the JS side is outside this PR.
2. **Frozen quirk: the start node never gets `visited_<start>`.** `_begin_fresh` seeds state without it and only `_advance` sets visited flags [known]. A `requires: {visited_start: false}` on the first pass therefore reads as "never visited" even though the player is standing on it. Freeze it or fix it before v1.0; the spec documents current behaviour.
3. **"New game" at the resume prompt does not delete the old save** (CLAUDE.md caveat). In signal terms: `run_started(mode=fresh)` with no `save_deleted` until the first `save_written` overwrites. Hosts that show "saved game exists" from `save_deleted` alone will be wrong. Fix is one line in `Engine`, but it changes behaviour, so it is a Delta rather than part of this PR.
4. **Spec drift.** `tests/test_docs_drift.py` guards `CLAUDE.md` against Display and module drift, but nothing guards this spec against `Engine`. Without a conformance fixture set (CLAUDE.md: "Shared Python/JS conformance fixtures are not done yet") the third runtime multiplies hand-maintained parity. Mitigation: the first implementation task is a language-neutral trace fixture (story + command script + expected signal log) run by all three.
5. **Provisional sections may force payload changes.** Mitigated by the additive-keys rule and by keeping `scope` and `assets` as optional keys; a redesign of globals persistence timing would still change signal ordering, which is the one thing additive rules do not cover.

## Deltas the reference engines should consider (not in this PR)

- `GalleryManager.record_ending` should return whether the ending was new, to feed `gallery_updated.is_new`.
- Record the gallery and delete the save before presenting a plain or chain ending (commit-before-present, section 5).
- Emit or expose enough in `Engine` to produce the `outcome.kind` reasons (it returns `None` for five distinct cases today).
- Fix the three divergences in Risk 1 and decide Risk 2 and 3.

## Next steps

1. Julian resolves the open decisions: boolean stringification (`true` vs `True`), `requires` threshold semantics for 0 and negatives, start-node `visited_` flag (freeze or fix).
2. After Cross-Story Persistent State and Asset Association Layer are specified, re-read sections 2 and 9 and remove the PROVISIONAL tags.
3. Write the language-neutral signal trace fixtures from Python (smallest first: one linear story, one with a chain ending, one resume), run them against `web/engine.js` as a check of this spec.
4. Draft the Layer 2 `CMSession` spec (section 7).
5. Only then freeze `SIGNAL_API_VERSION = 1.0.0` and start `ChoicesMatter-Godot`.
