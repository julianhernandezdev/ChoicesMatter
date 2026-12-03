"""
Playwright tests for the Choices Matter web player.

By default they run against a local server that serves this checkout, so they
catch regressions before they ship. To check the deployed site instead, set
CM_WEB_URL (for example the GitHub Pages address below).

Needs a real browser: pip install -r requirements-dev.txt, then
python -m playwright install chromium. Without Playwright the module is
skipped (but not on CI).
"""
import functools
import http.server
import os
import re
import threading
from pathlib import Path

import pytest

# Skip when Playwright is missing, except on CI, where a missing install must fail loudly.
if not os.environ.get("CI"):
    pytest.importorskip("playwright.sync_api")
from playwright.sync_api import Page, expect  # noqa: E402

DEPLOYED_URL = "https://julianhernandezdev.github.io/ChoicesMatter/"
REPO_ROOT = Path(__file__).resolve().parent.parent


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def web_url():
    """CM_WEB_URL if set, else a throwaway local server on the repo root."""
    override = os.environ.get("CM_WEB_URL")
    if override:
        yield override if override.endswith("/") else override + "/"
        return
    handler = functools.partial(_QuietHandler, directory=str(REPO_ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    """Clear localStorage before each test session."""
    return {**browser_context_args, "storage_state": None}


# The library fetches every story file at boot; a cold Windows runner can take
# well over the 10 s default.
LOAD_TIMEOUT = 45000


def open_library(page: Page, web_url: str) -> None:
    """Load the library with empty localStorage.

    Waits for the first load to finish before clearing and reloading, so the
    reload does not abort the boot fetches half way.
    """
    page.goto(web_url)
    page.wait_for_selector(".terminal-title-box", timeout=LOAD_TIMEOUT)
    page.evaluate("localStorage.clear()")
    page.reload()
    page.wait_for_selector(".terminal-title-box", timeout=LOAD_TIMEOUT)


@pytest.fixture
def page_fresh(page: Page, web_url):
    """Navigate to the app with localStorage cleared."""
    open_library(page, web_url)
    return page


@pytest.fixture
def page_mobile(browser, web_url):
    """Mobile page with touch/coarse-pointer emulation for mobile-only UI tests."""
    context = browser.new_context(
        viewport={"width": 390, "height": 844},
        has_touch=True,
        is_mobile=True,
    )
    page = context.new_page()
    open_library(page, web_url)
    yield page
    context.close()


def show_folders(page: Page):
    """Page through the library until a folder row is visible.

    The showcase takes the first page's numbers, so folders may sit on a later page.
    """
    for _ in range(10):
        if page.locator("[data-action='open-folder']").count():
            return
        page.keyboard.press("ArrowDown")
        page.wait_for_timeout(200)
    raise AssertionError("no folder row found on any library page")


def enter_first_story(page: Page):
    """Typewriter off, open the first folder, start its first story, and get to a choice.

    Answers the protagonist name prompt (Enter takes the prefilled name), the
    content warning and the resume prompt, whichever of them the story shows.
    """
    page.keyboard.press("t")
    page.keyboard.press("Enter")
    show_folders(page)
    page.locator("[data-action='open-folder']").first.click()
    page.wait_for_selector("[data-action='pick-story']", timeout=5000)
    page.keyboard.press("1")
    page.keyboard.press("Enter")
    for _ in range(6):
        if page.locator(".terminal-choice").count():
            return
        page.wait_for_timeout(500)
        body = page.locator("body").inner_text()
        if page.locator(".warning-panel").count():
            page.keyboard.press("y")
            page.keyboard.press("Enter")
        elif "A save was found" in body:
            page.keyboard.press("n")
            page.keyboard.press("Enter")
        elif "Name [" in body:
            page.keyboard.press("Enter")
    page.wait_for_selector(".terminal-choice", timeout=8000)


# ---------------------------------------------------------------------------
# 1. Page load
# ---------------------------------------------------------------------------

class TestPageLoad:
    def test_title_in_browser_tab(self, page_fresh: Page):
        expect(page_fresh).to_have_title("Choices Matter")

    def test_library_header_visible(self, page_fresh: Page):
        expect(page_fresh.locator(".terminal-title-box")).to_have_text("Choices Matter")

    def test_story_list_rendered(self, page_fresh: Page):
        items = page_fresh.locator(".terminal-list-item")
        assert items.count() > 0, "Expected at least one item in the library"

    def test_footer_hint_visible(self, page_fresh: Page):
        expect(page_fresh.locator(".footer-hint")).to_be_visible()

    def test_prompt_cursor_visible(self, page_fresh: Page):
        expect(page_fresh.locator(".terminal-cursor")).to_be_visible()

    def test_typewriter_toggle_label_visible(self, page_fresh: Page):
        expect(page_fresh.locator(".footer-typewriter")).to_be_visible()

    def test_folders_present(self, page_fresh: Page):
        """At least one folder entry (📁) should exist."""
        show_folders(page_fresh)
        folders = page_fresh.locator("[data-action='open-folder']")
        assert folders.count() > 0, "Expected at least one folder in the library"


# ---------------------------------------------------------------------------
# 2. Folder navigation
# ---------------------------------------------------------------------------

class TestFolderNavigation:
    def _open_first_folder(self, page: Page):
        show_folders(page)
        folder = page.locator("[data-action='open-folder']").first
        folder_name = folder.get_attribute("data-folder")
        folder.click()
        page.wait_for_selector(".terminal-list-item[data-action='pick-story']", timeout=5000)
        return folder_name

    def test_click_folder_shows_stories(self, page_fresh: Page):
        self._open_first_folder(page_fresh)
        stories = page_fresh.locator("[data-action='pick-story']")
        assert stories.count() > 0

    def test_folder_screen_shows_back_hint(self, page_fresh: Page):
        self._open_first_folder(page_fresh)
        hint = page_fresh.locator(".footer-hint")
        expect(hint).to_contain_text("back")

    def test_b_key_returns_to_library(self, page_fresh: Page):
        self._open_first_folder(page_fresh)
        page_fresh.keyboard.press("b")
        page_fresh.keyboard.press("Enter")
        page_fresh.wait_for_selector(".terminal-title-box", timeout=5000)
        expect(page_fresh.locator(".terminal-title-box")).to_be_visible()

    def test_keyboard_number_enters_folder(self, page_fresh: Page):
        """Typing '1' + Enter should open the first item (folder or story)."""
        page_fresh.keyboard.press("1")
        page_fresh.keyboard.press("Enter")
        # Should navigate somewhere (folder or story screen)
        page_fresh.wait_for_timeout(1000)
        # Prompt should still be visible
        expect(page_fresh.locator(".terminal-cursor")).to_be_visible()


# ---------------------------------------------------------------------------
# 3. Settings screen
# ---------------------------------------------------------------------------

class TestSettings:
    def _open_settings(self, page: Page):
        page.keyboard.press("s")
        page.keyboard.press("Enter")
        page.wait_for_selector(".terminal-settings-row", timeout=5000)

    def test_settings_opens_with_s_key(self, page_fresh: Page):
        self._open_settings(page_fresh)
        rows = page_fresh.locator(".terminal-settings-row")
        assert rows.count() > 0

    def _open_typewriter_section(self, page: Page):
        self._open_settings(page)
        page.keyboard.press("1")
        page.keyboard.press("Enter")
        page.wait_for_selector(".terminal-settings-row", timeout=5000)

    def test_settings_has_enabled_row(self, page_fresh: Page):
        self._open_typewriter_section(page_fresh)
        text = page_fresh.locator(".terminal-list").inner_text()
        assert "Enabled" in text

    def test_settings_has_speed_row(self, page_fresh: Page):
        self._open_typewriter_section(page_fresh)
        text = page_fresh.locator(".terminal-list").inner_text()
        assert "Speed" in text

    def test_settings_has_page_size_row(self, page_fresh: Page):
        self._open_settings(page_fresh)
        text = page_fresh.locator(".terminal-list").inner_text()
        assert "Stories per page" in text

    def test_discard_returns_to_library(self, page_fresh: Page):
        self._open_settings(page_fresh)
        page_fresh.keyboard.press("x")
        page_fresh.keyboard.press("Enter")
        page_fresh.wait_for_selector(".terminal-title-box", timeout=5000)
        expect(page_fresh.locator(".terminal-title-box")).to_be_visible()


# ---------------------------------------------------------------------------
# 4. Typewriter toggle
# ---------------------------------------------------------------------------

class TestTypewriterToggle:
    def _get_tw_state(self, page: Page) -> str:
        el = page.locator(".tw-state-on, .tw-state-off").first
        return el.inner_text()

    def test_t_key_toggles_typewriter(self, page_fresh: Page):
        state_before = self._get_tw_state(page_fresh)
        page_fresh.keyboard.press("t")
        page_fresh.keyboard.press("Enter")
        state_after = self._get_tw_state(page_fresh)
        assert state_before != state_after, f"Expected typewriter to toggle; was '{state_before}' → '{state_after}'"

    def test_t_key_toggles_back(self, page_fresh: Page):
        state_original = self._get_tw_state(page_fresh)
        page_fresh.keyboard.press("t")
        page_fresh.keyboard.press("Enter")
        page_fresh.keyboard.press("t")
        page_fresh.keyboard.press("Enter")
        state_after = self._get_tw_state(page_fresh)
        assert state_after == state_original


# ---------------------------------------------------------------------------
# 5. Gameplay — entering and playing a story
# ---------------------------------------------------------------------------

class TestGameplay:
    def _enter_first_story_in_folder(self, page: Page):
        enter_first_story(page)

    def test_story_panel_appears(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        expect(page_fresh.locator(".terminal-panel")).to_be_visible()

    def test_prose_text_is_not_empty(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        prose = page_fresh.locator(".terminal-prose").first
        assert len(prose.inner_text().strip()) > 0

    def test_choices_are_visible(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        choices = page_fresh.locator(".terminal-choice")
        assert choices.count() > 0

    def test_choice_numbers_rendered(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        first_num = page_fresh.locator(".choice-num").first
        assert re.match(r"^\d+\.$", first_num.inner_text().strip())

    def test_prompt_shows_game_hint(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        prompt = page_fresh.locator(".terminal-prompt-line")
        expect(prompt).to_contain_text("choice")

    def test_click_choice_advances_story(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        prose_before = page_fresh.locator(".terminal-prose").first.inner_text()
        page_fresh.locator(".terminal-choice").first.click()
        page_fresh.wait_for_timeout(500)
        prose_after = page_fresh.locator(".terminal-prose").first.inner_text()
        # Either the prose changed or we hit an ending
        advanced = (prose_before != prose_after) or page_fresh.locator(".terminal-ending-label").count() > 0
        assert advanced, "Clicking a choice should advance the story or reach an ending"

    def test_keyboard_choice_advances_story(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        prose_before = page_fresh.locator(".terminal-prose").first.inner_text()
        page_fresh.keyboard.press("1")
        page_fresh.keyboard.press("Enter")
        page_fresh.wait_for_timeout(500)
        prose_after = page_fresh.locator(".terminal-prose").first.inner_text()
        advanced = (prose_before != prose_after) or page_fresh.locator(".terminal-ending-label").count() > 0
        assert advanced

    def test_q_returns_to_library(self, page_fresh: Page):
        self._enter_first_story_in_folder(page_fresh)
        page_fresh.keyboard.press("q")
        page_fresh.keyboard.press("Enter")
        page_fresh.wait_for_selector(".terminal-title-box", timeout=5000)
        expect(page_fresh.locator(".terminal-title-box")).to_be_visible()


# ---------------------------------------------------------------------------
# 6. Mobile keyboard button
# ---------------------------------------------------------------------------

class TestMobileKeyboard:
    def test_mobile_keyboard_button_visible(self, page_mobile: Page):
        expect(page_mobile.locator(".mobile-keyboard-btn").first).to_be_visible()


# ---------------------------------------------------------------------------
# 7. Keyboard — arrow key pagination
# ---------------------------------------------------------------------------

class TestPagination:
    def test_arrow_down_does_not_crash(self, page_fresh: Page):
        """ArrowDown should either paginate or do nothing, but not crash."""
        page_fresh.keyboard.press("ArrowDown")
        page_fresh.wait_for_timeout(300)
        expect(page_fresh.locator(".terminal-cursor")).to_be_visible()

    def test_arrow_up_does_not_crash(self, page_fresh: Page):
        page_fresh.keyboard.press("ArrowUp")
        page_fresh.wait_for_timeout(300)
        expect(page_fresh.locator(".terminal-cursor")).to_be_visible()


# ---------------------------------------------------------------------------
# 8. Content Security Policy / no console errors
# ---------------------------------------------------------------------------

class TestNoBrokenAssets:
    def test_no_404_errors(self, page: Page, web_url):
        failed_urls = []

        def on_response(response):
            if response.status == 404:
                failed_urls.append(response.url)

        page.on("response", on_response)
        page.goto(web_url)
        page.wait_for_selector(".terminal-title-box", timeout=LOAD_TIMEOUT)
        assert not failed_urls, f"404 responses for: {failed_urls}"

    def test_no_js_errors_on_load(self, page: Page, web_url):
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(web_url)
        page.wait_for_selector(".terminal-title-box", timeout=LOAD_TIMEOUT)
        assert not errors, f"JavaScript errors on load: {errors}"


# ---------------------------------------------------------------------------
# Debug mode
# ---------------------------------------------------------------------------

class TestDebugMode:
    """
    Tests for the - key debug mode toggle.
        """

    def _navigate_to_game(self, page: Page) -> None:
        enter_first_story(page)

    def test_debug_panel_hidden_by_default(self, page_fresh: Page):
        self._navigate_to_game(page_fresh)
        expect(page_fresh.locator(".debug-panel")).to_have_count(0)

    def test_dash_shows_debug_panel(self, page_fresh: Page):
        self._navigate_to_game(page_fresh)
        page_fresh.keyboard.press("-")
        expect(page_fresh.locator(".debug-panel")).to_be_visible()

    def test_dash_cycles_through_three_states(self, page_fresh: Page):
        self._navigate_to_game(page_fresh)
        # State 1: author mode — panel visible
        page_fresh.keyboard.press("-")
        expect(page_fresh.locator(".debug-panel")).to_be_visible()
        # State 2: all mode — panel still visible
        page_fresh.keyboard.press("-")
        expect(page_fresh.locator(".debug-panel")).to_be_visible()
        # State 3: off — panel gone
        page_fresh.keyboard.press("-")
        expect(page_fresh.locator(".debug-panel")).to_have_count(0)

    def test_dash_ignored_on_library_screen(self, page_fresh: Page):
        # On library screen, - should not open a debug panel
        page_fresh.keyboard.press("-")
        expect(page_fresh.locator(".debug-panel")).to_have_count(0)
