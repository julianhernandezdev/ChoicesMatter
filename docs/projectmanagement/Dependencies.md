# Dependencies

Everything this project relies on outside its own code, and why. Update when a dependency is added, removed, upgraded with behavior implications, or a version floor changes.

---

## Python (CLI engine)

| Dependency | Declared in | Purpose | Pinning |
|---|---|---|---|
| `rich` | `requirements.txt` | All terminal rendering — panels, styled text, `Live` for the typewriter effect. Isolated entirely to `src/display.py`; see Architecture.md principle 2. | Unpinned (no version pin in `requirements.txt`) |
| `pytest` | `requirements.txt` | Test runner for the full Python suite, including the JS-parity tests (see below). | Unpinned |

No other third-party Python packages. Standard library only for everything else, including `scripts/audit_skill_tokens.py` (explicitly stdlib-only by design — see the internal decision log 2026-07-09).

**Interpreter:** CI (`.github/workflows/tests.yml`) runs the suite on Python 3.12, 3.13 and 3.14 across Linux, Windows and macOS, so 3.12 is the tested floor. There is no `python_requires` declaration (no `pyproject.toml`); if a hard floor is ever decided, record it here.

---

## JavaScript (Web player)

**Zero npm dependencies.** `web/` is vanilla JS (ES modules), HTML, and CSS: no bundler, no `package.json`. The only generated web files are the theme sheets (`scripts/build_tokens.py`, from `web/tokens.json`) and the story manifest (`scripts/sync_stories.py`); both are committed, so serving the repo root needs no build. `index.html` loads `web/app.js` directly as a module; the browser resolves the rest via native `import`.

This is a deliberate simplicity choice, not an oversight — see Architecture.md. Introducing any JS dependency (a framework, a bundler) would be a significant architectural shift and should get a decision-log entry, not a quiet `npm install`.

---

## Dev / Test Tooling

| Tool | Purpose | Required for |
|---|---|---|
| Node.js | `tests/test_web_engine.py`, `tests/test_web_saga.py` and other `test_web_*` tests shell out to `node` to exercise the pure JS modules directly, so Python's `pytest` run exercises JS logic too. Must be on `PATH`. CI uses Node 22. | Running the full test suite (`pytest`) |
| GitHub Actions | `.github/workflows/tests.yml` installs `requirements-dev.txt` (adds `pytest-playwright`) and Chromium, then runs `pytest` on every pull request and push to `main`. `tests/test_web.py` runs against a local server on the checkout. | CI |
| `git` | Version control. | Everything |
| A local HTTP server (any) | The web player is static files; opening `index.html` via `file://` breaks ES module imports (CORS). Any static server (`python -m http.server`, etc.) works for local dev. | Local web player testing |

No linter, formatter, or type-checker is currently configured for either Python or JS. (Worth a RISKS.md entry if this becomes a pain point — not yet.)

---

## External Network Dependencies

| Dependency | Where | Purpose | Failure mode if unavailable |
|---|---|---|---|
| None at runtime | `web/fonts/` | IBM Plex Mono and Newsreader are self-hosted WOFF2 files (latin subset, SIL OFL, licences alongside). `index.html` sets a CSP that allows fonts, scripts and fetches from `'self'` only. | N/A. Glyphs outside the subset fall back to the next family in each `--cm-font-*` stack. |
| GitHub Pages | Hosts the deployed web player at `https://julianhernandezdev.github.io/ChoicesMatter/` | Static hosting for `index.html` + `web/` + `stories/`. | N/A for local dev; affects only the public deploy. The only workflow in `.github/workflows/` is `tests.yml`, which does not deploy, so the Pages deploy is most likely the built-in branch deploy (repo Settings → Pages) [inferred: the Pages setting is not visible from the checkout]. |

No database, no backend service, no API keys, no third-party SDKs anywhere in the project.

---

## Story Content

Not a "dependency" in the software sense, but the story JSON files under `/stories/` are the one thing every part of the system depends on being well-formed. The CLI's `StoryLoader` validates each one when it is selected; the web player does not validate, so a story must pass `StoryLoader` before it is committed (see Architecture.md Data Flow). `scripts/validate_story.py` is the standalone tool for checking this outside of running the game; see RUNBOOK.md.
