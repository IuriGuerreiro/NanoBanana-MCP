"""Browser launch helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import Browser, BrowserContext, Playwright

from .config import AppConfig


_STEALTH_ARGS = ["--disable-blink-features=AutomationControlled"]


@dataclass
class BrowserHandle:
    browser: Browser | None
    persistent_context: BrowserContext | None
    channel: str


async def launch_browser(playwright: Playwright, config: AppConfig, *, headless: bool) -> BrowserHandle:
    for channel in ("msedge", "chrome"):
        try:
            browser = await playwright.chromium.launch(
                channel=channel,
                headless=headless,
                args=_STEALTH_ARGS,
            )
            return BrowserHandle(browser=browser, persistent_context=None, channel=channel)
        except Exception:
            continue

    user_data_dir = Path(config.session_dir) / "browser_profile"
    user_data_dir.mkdir(parents=True, exist_ok=True)
    persistent_context = await playwright.chromium.launch_persistent_context(
        str(user_data_dir),
        headless=headless,
        args=_STEALTH_ARGS,
    )
    return BrowserHandle(browser=None, persistent_context=persistent_context, channel="persistent-chromium")

