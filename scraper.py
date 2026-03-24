"""Core scraping logic — send a prompt, wait for images, download them."""

from __future__ import annotations

import asyncio
import base64
import os
import time
from urllib.parse import urlparse

from playwright.async_api import Page, TimeoutError as PwTimeout

import config
from config import (
    GEMINI_URL,
    IMAGE_GEN_TIMEOUT,
    MAX_RETRIES,
    PAGE_LOAD_TIMEOUT,
    RETRY_BACKOFF_BASE,
    SELECTORS,
)
from utils import ensure_dirs, slugify, timestamp


# ---------------------------------------------------------------------------
# Selector helpers
# ---------------------------------------------------------------------------

async def _find_element(page: Page, selector_list: list[str], timeout: int = 10_000):
    """Try each selector in *selector_list* and return the first match."""
    for sel in selector_list:
        try:
            el = await page.wait_for_selector(sel, timeout=timeout)
            if el:
                return el
        except PwTimeout:
            continue
    return None


async def _find_all(page: Page, selector_list: list[str]):
    """Return all matching elements for the first selector that hits."""
    for sel in selector_list:
        elements = await page.query_selector_all(sel)
        if elements:
            return elements
    return []


async def _click_by_text(page: Page, text: str, timeout: int = 5_000) -> bool:
    """Click the first visible element whose text content matches *text*."""
    try:
        locator = page.get_by_text(text, exact=True)
        await locator.first.click(timeout=timeout)
        return True
    except Exception:
        pass
    # Fallback: partial match
    try:
        locator = page.get_by_text(text)
        await locator.first.click(timeout=timeout)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Model & Tool selection
# ---------------------------------------------------------------------------

async def _select_model(page: Page, model: str, debug: bool = False) -> None:
    """Select the desired Gemini model (Fast, Thinking, Pro) from the dropdown."""
    print(f"[scraper] Selecting model: {model}")

    # Click the model dropdown button — it shows the current model name
    dropdown = await _find_element(page, SELECTORS["model_dropdown_button"], timeout=5_000)
    if dropdown:
        await dropdown.click()
        await asyncio.sleep(0.5)
    else:
        # Try clicking by known model names as button text
        for name in ("Fast", "Thinking", "Pro"):
            try:
                btn = page.locator(f"button:has-text('{name}')").first
                if await btn.is_visible(timeout=1_000):
                    await btn.click()
                    await asyncio.sleep(0.5)
                    break
            except Exception:
                continue
        else:
            print(f"[scraper] Could not find model dropdown — skipping model selection.")
            return

    # Now click the desired model option in the opened dropdown/menu
    clicked = await _click_by_text(page, model, timeout=3_000)
    if clicked:
        print(f"[scraper] Model '{model}' selected.")
    else:
        print(f"[scraper] Could not find model option '{model}' — it may already be selected.")

    await asyncio.sleep(0.5)


async def _select_tool(page: Page, tool: str, debug: bool = False) -> None:
    """Open the Tools menu and click the desired tool (e.g. 'Create image')."""
    print(f"[scraper] Selecting tool: {tool}")

    # Click the "Tools" button
    tools_btn = await _find_element(page, SELECTORS["tools_button"], timeout=5_000)
    if tools_btn:
        await tools_btn.click()
        await asyncio.sleep(0.5)
    else:
        # Fallback: click by text
        clicked = await _click_by_text(page, "Tools", timeout=3_000)
        if not clicked:
            print(f"[scraper] Could not find Tools button — skipping tool selection.")
            return
        await asyncio.sleep(0.5)

    # Click the specific tool (e.g. "Create image")
    clicked = await _click_by_text(page, tool, timeout=3_000)
    if clicked:
        print(f"[scraper] Tool '{tool}' selected.")
    else:
        print(f"[scraper] Could not find tool option '{tool}'.")

    await asyncio.sleep(0.5)


# ---------------------------------------------------------------------------
# Core flow
# ---------------------------------------------------------------------------

async def _ensure_on_gemini(page: Page) -> None:
    """Make sure we're on the Gemini chat page."""
    if GEMINI_URL not in (page.url or ""):
        await page.goto(GEMINI_URL, wait_until="domcontentloaded")
    await page.wait_for_load_state("domcontentloaded")


async def _setup_gemini(page: Page, debug: bool = False) -> None:
    """Select the configured model and tool before sending a prompt."""
    # Wait for the page to be fully interactive
    await asyncio.sleep(1)

    # Read at runtime so CLI overrides (set in main.py) take effect
    model = config.GEMINI_MODEL
    tool = config.GEMINI_TOOL

    # Select model
    if model:
        await _select_model(page, model, debug=debug)

    # Select tool (e.g. "Create image")
    if tool:
        await _select_tool(page, tool, debug=debug)


async def _send_prompt(page: Page, prompt: str, debug: bool = False) -> None:
    """Type the prompt and press Send."""
    print(f"[scraper] Looking for chat input...")

    input_el = await _find_element(
        page, SELECTORS["chat_input"], timeout=PAGE_LOAD_TIMEOUT
    )
    if not input_el:
        if debug:
            print("[debug] Could not find chat input. Pausing for inspection...")
            await page.pause()
        raise RuntimeError(
            "Could not locate the chat input element. "
            "The Gemini UI may have changed — update SELECTORS in config.py "
            "or run with --debug."
        )

    # Click to focus, then type
    await input_el.click()
    await page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.3)

    if debug:
        print("[debug] Prompt typed. Pausing before send...")
        await page.pause()

    # Try the send button first; fall back to pressing Enter
    send_btn = await _find_element(page, SELECTORS["send_button"], timeout=3_000)
    if send_btn:
        await send_btn.click()
        print("[scraper] Clicked send button.")
    else:
        await page.keyboard.press("Enter")
        print("[scraper] Pressed Enter to send.")


async def _wait_for_images(page: Page, debug: bool = False) -> list:
    """Wait until the model finishes generating and return image elements."""
    print(f"[scraper] Waiting for image generation (up to {IMAGE_GEN_TIMEOUT // 1000}s)...")

    start = time.time()
    images = []

    while (time.time() - start) * 1000 < IMAGE_GEN_TIMEOUT:
        # Check if loading indicator is present — if so, still generating
        loading = await _find_element(page, SELECTORS["loading_indicator"], timeout=2_000)

        if loading is None:
            # Loading done — look for images
            images = await _find_all(page, SELECTORS["response_images"])
            if images:
                print(f"[scraper] Found {len(images)} image(s).")
                break

            # No images and no loader — check for text-only response (possible refusal)
            response_el = await _find_element(
                page, SELECTORS["response_container"], timeout=2_000
            )
            if response_el:
                text = (await response_el.inner_text()).strip()
                if text and len(text) > 20:
                    # There's a substantial text response but no images
                    print(f"[scraper] Got text response but no images.")
                    print(f"[scraper] Response preview: {text[:200]}...")
                    break

        await asyncio.sleep(3)

    if not images:
        elapsed = int(time.time() - start)
        # Save a debug screenshot
        screenshot_path = f"output/debug_screenshot_{timestamp()}.png"
        ensure_dirs()
        await page.screenshot(path=screenshot_path, full_page=True)
        print(f"[scraper] No images found after {elapsed}s. Debug screenshot saved to {screenshot_path}")

        if debug:
            print("[debug] Pausing for manual inspection...")
            await page.pause()

    return images


async def _download_image(page: Page, img_element, save_path: str) -> bool:
    """Download a single image element and save it to *save_path*."""
    src = await img_element.get_attribute("src")
    if not src:
        print(f"[scraper] Image element has no src attribute, skipping.")
        return False

    try:
        if src.startswith("data:"):
            # Base64 data URI
            header, b64data = src.split(",", 1)
            img_bytes = base64.b64decode(b64data)

        elif src.startswith("blob:"):
            # Blob URL — fetch inside browser and convert to base64
            b64_result = await page.evaluate(
                """async (blobUrl) => {
                    const resp = await fetch(blobUrl);
                    const blob = await resp.blob();
                    return new Promise((resolve, reject) => {
                        const reader = new FileReader();
                        reader.onloadend = () => resolve(reader.result);
                        reader.onerror = reject;
                        reader.readAsDataURL(blob);
                    });
                }""",
                src,
            )
            header, b64data = b64_result.split(",", 1)
            img_bytes = base64.b64decode(b64data)

        else:
            # Regular URL — download via the page's request context
            response = await page.request.get(src)
            if response.status != 200:
                print(f"[scraper] HTTP {response.status} downloading {src[:80]}...")
                return False
            img_bytes = await response.body()

    except Exception as exc:
        print(f"[scraper] Error downloading image: {exc}")
        return False

    # Determine file extension from src or default to .png
    ext = ".png"
    if src.startswith("data:"):
        mime = src.split(";")[0].split(":")[1] if ";" in src else ""
        ext = {"image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}.get(
            mime, ".png"
        )
    elif not src.startswith("blob:"):
        path = urlparse(src).path
        _, found_ext = os.path.splitext(path)
        if found_ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            ext = found_ext

    # Adjust save_path extension
    base, _ = os.path.splitext(save_path)
    save_path = base + ext

    with open(save_path, "wb") as f:
        f.write(img_bytes)

    print(f"[scraper] Saved: {save_path} ({len(img_bytes):,} bytes)")
    return True


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def generate_and_download(
    page: Page,
    prompt: str,
    output_dir: str = "output",
    debug: bool = False,
) -> list[str]:
    """Send *prompt* to Gemini, wait for images, download them.

    Returns a list of saved file paths.
    """
    ensure_dirs(output_dir)

    saved_files: list[str] = []
    last_error: Exception | None = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            await _ensure_on_gemini(page)

            # Select model & tool before first prompt
            if attempt == 1:
                await _setup_gemini(page, debug=debug)

            await _send_prompt(page, prompt, debug=debug)
            images = await _wait_for_images(page, debug=debug)

            if not images:
                print("[scraper] No images were generated.")
                return saved_files

            ts = timestamp()
            slug = slugify(prompt)

            for idx, img in enumerate(images):
                filename = f"{ts}_{slug}_{idx}.png"
                save_path = os.path.join(output_dir, filename)
                ok = await _download_image(page, img, save_path)
                if ok:
                    saved_files.append(save_path)

            return saved_files

        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                wait = RETRY_BACKOFF_BASE ** attempt
                print(f"[scraper] Attempt {attempt} failed: {exc}")
                print(f"[scraper] Retrying in {wait}s...")
                await asyncio.sleep(wait)
                # Reload the page for a fresh state
                await page.goto(GEMINI_URL, wait_until="domcontentloaded")
            else:
                print(f"[scraper] All {MAX_RETRIES} attempts failed.")
                raise last_error

    return saved_files
