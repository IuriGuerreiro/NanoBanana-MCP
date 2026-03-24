"""Authentication module — handles Google login and session persistence."""

import os
import sys

from playwright.async_api import BrowserContext, Page, Playwright

from config import GEMINI_URL, SESSION_CHECK_TIMEOUT, STATE_FILE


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
        # Wait a bit for the page to settle, then look for a contenteditable element
        # which indicates we're on the authenticated chat page.
        await page.wait_for_selector(
            "[contenteditable='true']",
            timeout=SESSION_CHECK_TIMEOUT,
        )
        return True
    except Exception:
        return False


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

    browser = await playwright.chromium.launch(
        headless=False if force_login else headless,
    )

    # --- Try reusing saved session ---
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
        browser = await playwright.chromium.launch(headless=False)

    # --- Manual login flow ---
    context = await browser.new_context()
    page = await context.new_page()
    await _wait_for_manual_login(page)

    # Save session
    await context.storage_state(path=STATE_FILE)
    print(f"[auth] Session saved to {STATE_FILE}")

    return context, page
