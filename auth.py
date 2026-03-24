"""Authentication module — handles Google login and session persistence.

Tries system-installed browsers (Edge, Chrome) before falling back to
Playwright's bundled Chromium with a persistent user-data directory.
Google blocks Playwright's default Chromium with "This browser or app may
not be secure", so using a real browser channel or a persistent profile
is required for sign-in.
"""

import os
import sys

from playwright.async_api import BrowserContext, Page, Playwright

from config import GEMINI_URL, SESSION_CHECK_TIMEOUT, SESSION_DIR, STATE_FILE


# Extra launch arguments to look less like an automated browser
_STEALTH_ARGS = [
    "--disable-blink-features=AutomationControlled",
]

# Persistent user-data dir for fallback Chromium (makes it look like a
# regular browser to Google).
_USER_DATA_DIR = os.path.join(SESSION_DIR, "browser_profile")


async def _wait_for_manual_login(page: Page) -> None:
    """Navigate to Gemini and wait for the user to log in manually."""
    await page.goto(GEMINI_URL, wait_until="domcontentloaded")
    print("\n" + "=" * 60)
    print("  A browser window has opened.")
    print("  Please log in to your Google account in the browser.")
    print("  Once you see the Gemini chat interface, come back here")
    print("  and press ENTER to continue...")
    print("=" * 60 + "\n")

    # Read from stdin in a thread so we don't block the event loop
    import asyncio
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, sys.stdin.readline)


async def _is_session_valid(page: Page) -> bool:
    """Check whether the saved session is still valid by looking for the chat input."""
    try:
        await page.goto(GEMINI_URL, wait_until="domcontentloaded")
        await page.wait_for_selector(
            "[contenteditable='true']",
            timeout=SESSION_CHECK_TIMEOUT,
        )
        return True
    except Exception:
        return False


async def _launch_browser(playwright: Playwright, *, headless: bool = False):
    """Try system browsers (msedge, chrome) then fall back to bundled Chromium."""
    # Preferred channels — Edge is pre-installed on Windows
    for channel in ("msedge", "chrome"):
        try:
            browser = await playwright.chromium.launch(
                channel=channel,
                headless=headless,
                args=_STEALTH_ARGS,
            )
            print(f"[auth] Using browser channel: {channel}")
            return browser, None  # (browser, persistent_context=None)
        except Exception:
            continue

    # Fallback: bundled Chromium with a persistent user-data directory.
    # A persistent context keeps its own profile on disk, which makes
    # Google treat it like a real browser rather than an automation tool.
    print("[auth] No system browser found — using persistent Chromium profile.")
    os.makedirs(_USER_DATA_DIR, exist_ok=True)
    context = await playwright.chromium.launch_persistent_context(
        _USER_DATA_DIR,
        headless=headless,
        args=_STEALTH_ARGS,
    )
    return None, context  # (browser=None, persistent_context)


async def get_authenticated_context(
    playwright: Playwright,
    *,
    force_login: bool = False,
    headless: bool = False,
) -> tuple[BrowserContext, Page]:
    """Return an authenticated browser context and page.

    On first run (or when *force_login* is True) the browser opens headed so
    the user can log in.  The session is then persisted to disk and reused on
    subsequent runs.
    """

    browser, persistent_ctx = await _launch_browser(
        playwright, headless=False if force_login else headless
    )

    # --- Persistent-context path (bundled Chromium fallback) ---
    if persistent_ctx is not None:
        # Persistent contexts manage their own storage; no separate state file.
        page = persistent_ctx.pages[0] if persistent_ctx.pages else await persistent_ctx.new_page()

        if not force_login:
            if await _is_session_valid(page):
                print("[auth] Persistent session is valid — skipping login.")
                return persistent_ctx, page

        await _wait_for_manual_login(page)
        # State is auto-persisted in the user-data dir; also save to state.json
        # so _is_session_valid works with the regular flow too.
        await persistent_ctx.storage_state(path=STATE_FILE)
        print(f"[auth] Session saved to {STATE_FILE}")
        return persistent_ctx, page

    # --- Standard browser-channel path (Edge / Chrome) ---
    if not force_login and os.path.exists(STATE_FILE):
        print("[auth] Loading saved session...")
        context = await browser.new_context(storage_state=STATE_FILE)
        page = await context.new_page()

        if await _is_session_valid(page):
            print("[auth] Session is valid — skipping login.")
            return context, page

        print("[auth] Saved session expired — need to log in again.")
        await context.close()
        await browser.close()
        # Relaunch headed for manual login
        browser, _ = await _launch_browser(playwright, headless=False)

    context = await browser.new_context()
    page = await context.new_page()
    await _wait_for_manual_login(page)

    # Save session
    await context.storage_state(path=STATE_FILE)
    print(f"[auth] Session saved to {STATE_FILE}")

    return context, page
