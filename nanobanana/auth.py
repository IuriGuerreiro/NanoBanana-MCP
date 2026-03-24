"""Authentication and session persistence."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
import sys

from playwright.async_api import BrowserContext, Page, Playwright

from .browser import launch_browser
from .config import AppConfig


class AuthError(RuntimeError):
    """Base auth error."""


class AuthRequiredError(AuthError):
    """Raised when a valid saved session does not exist."""


@dataclass
class AuthSession:
    context: BrowserContext
    page: Page
    used_saved_session: bool


async def _wait_for_manual_login(page: Page, config: AppConfig) -> None:
    await page.goto(config.gemini_url, wait_until="domcontentloaded")
    print("\n" + "=" * 60)
    print("  A browser window has opened.")
    print("  Please log in to your Google account in the browser.")
    print("  Once you see the Gemini chat interface, come back here")
    print("  and press ENTER to continue...")
    print("=" * 60 + "\n")
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, sys.stdin.readline)


async def _is_session_valid(page: Page, config: AppConfig) -> bool:
    try:
        await page.goto(config.gemini_url, wait_until="domcontentloaded")
        await page.wait_for_selector(
            "[contenteditable='true']",
            timeout=config.session_check_timeout,
        )
        return True
    except Exception:
        return False


async def open_authenticated_session(
    playwright: Playwright,
    config: AppConfig,
    *,
    force_login: bool = False,
    allow_interactive_login: bool = False,
    headless: bool | None = None,
) -> AuthSession:
    effective_headless = config.headless if headless is None else headless
    launch_headless = False if (force_login or allow_interactive_login) else effective_headless
    handle = await launch_browser(playwright, config, headless=launch_headless)

    if handle.persistent_context is not None:
        context = handle.persistent_context
        page = context.pages[0] if context.pages else await context.new_page()
        if not force_login and await _is_session_valid(page, config):
            return AuthSession(context=context, page=page, used_saved_session=True)

        if not allow_interactive_login:
            raise AuthRequiredError(
                "Saved session is missing or expired. Run `nanobanana login` or use the MCP `login` tool."
            )

        await _wait_for_manual_login(page, config)
        await context.storage_state(path=config.state_file)
        return AuthSession(context=context, page=page, used_saved_session=False)

    browser = handle.browser
    assert browser is not None

    if not force_login and Path(config.state_file).exists():
        context = await browser.new_context(storage_state=config.state_file)
        page = await context.new_page()
        if await _is_session_valid(page, config):
            return AuthSession(context=context, page=page, used_saved_session=True)
        await context.close()

    if not allow_interactive_login:
        await browser.close()
        raise AuthRequiredError(
            "Saved session is missing or expired. Run `nanobanana login` or use the MCP `login` tool."
        )

    interactive_handle = await launch_browser(playwright, config, headless=False)
    if interactive_handle.persistent_context is not None:
        context = interactive_handle.persistent_context
        page = context.pages[0] if context.pages else await context.new_page()
    else:
        interactive_browser = interactive_handle.browser
        assert interactive_browser is not None
        context = await interactive_browser.new_context()
        page = await context.new_page()

    await _wait_for_manual_login(page, config)
    await context.storage_state(path=config.state_file)
    return AuthSession(context=context, page=page, used_saved_session=False)
