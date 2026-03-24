"""Core scraping logic for Gemini image generation."""

from __future__ import annotations

import asyncio
import base64
import os
import time
from urllib.parse import urlparse

from playwright.async_api import Page

from .config import AppConfig, SELECTORS
from .utils import ensure_dirs, slugify, timestamp


_MIN_WAIT_BEFORE_GIVING_UP = 30


async def _find_element(page: Page, selector_list: list[str], timeout: int = 10_000):
    for sel in selector_list:
        try:
            el = await page.wait_for_selector(sel, timeout=timeout)
            if el:
                return el
        except Exception:
            continue
    return None


async def _find_all(page: Page, selector_list: list[str]):
    for sel in selector_list:
        try:
            elements = await page.query_selector_all(sel)
            if elements:
                return elements
        except Exception:
            continue
    return []


async def _select_model(page: Page, model: str) -> None:
    try:
        model_btn = page.locator("button").filter(has_text="Fast").or_(
            page.locator("button").filter(has_text="Thinking")
        ).or_(
            page.locator("button").filter(has_text="Pro")
        ).first
        await model_btn.click(timeout=5_000)
        await asyncio.sleep(0.8)
        await page.get_by_text(model, exact=True).first.click(timeout=3_000)
        await asyncio.sleep(0.5)
    except Exception:
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass


async def _select_tool(page: Page, tool: str) -> None:
    try:
        await page.get_by_text("Tools", exact=True).first.click(timeout=5_000)
        await asyncio.sleep(0.8)
        await page.get_by_text(tool, exact=True).first.click(timeout=3_000)
        await asyncio.sleep(0.5)
    except Exception:
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass


async def _ensure_on_gemini(page: Page, config: AppConfig) -> None:
    if config.gemini_url not in (page.url or ""):
        await page.goto(config.gemini_url, wait_until="domcontentloaded")
    await page.wait_for_load_state("domcontentloaded")


async def _setup_gemini(page: Page, config: AppConfig, debug: bool = False) -> None:
    await asyncio.sleep(2)
    if config.model:
        await _select_model(page, config.model)
    if config.tool:
        await _select_tool(page, config.tool)
    if debug:
        await page.pause()


async def _send_prompt(page: Page, config: AppConfig, prompt: str, debug: bool = False) -> None:
    input_el = await _find_element(page, SELECTORS["chat_input"], timeout=config.page_load_timeout)
    if not input_el:
        if debug:
            await page.pause()
        raise RuntimeError("Could not locate the Gemini chat input element.")

    await input_el.click()
    await page.keyboard.type(prompt, delay=20)
    await asyncio.sleep(0.5)
    if debug:
        await page.pause()

    send_btn = await _find_element(page, SELECTORS["send_button"], timeout=3_000)
    if send_btn:
        await send_btn.click()
    else:
        await page.keyboard.press("Enter")


async def _expand_collapsed_sections(page: Page) -> None:
    try:
        expanded = await page.evaluate(
            """() => {
                let clicked = 0;
                const selectors = [
                    'model-response [role="button"]',
                    'model-response button',
                    'model-response details summary',
                    'model-response [aria-expanded="false"]',
                    'mat-expansion-panel-header',
                    'model-response .expandable',
                    'model-response .response-header',
                ];
                for (const sel of selectors) {
                    document.querySelectorAll(sel).forEach(el => {
                        const text = (el.textContent || '').trim().toLowerCase();
                        if (text.length > 5 && !text.includes('copy') &&
                            !text.includes('share') && !text.includes('report')) {
                            el.click();
                            clicked++;
                        }
                    });
                }
                return clicked;
            }"""
        )
        if expanded:
            await asyncio.sleep(2)
    except Exception:
        pass


async def _find_images_js(page: Page) -> list:
    try:
        img_info = await page.evaluate(
            """() => {
                const responses = document.querySelectorAll('model-response');
                if (responses.length === 0) return [];
                const last = responses[responses.length - 1];
                const imgs = last.querySelectorAll('img');
                const results = [];
                for (const img of imgs) {
                    const src = img.src || '';
                    const width = img.naturalWidth || img.width || 0;
                    const height = img.naturalHeight || img.height || 0;
                    if (width > 0 && width < 50) continue;
                    if (height > 0 && height < 50) continue;
                    if (src.startsWith('data:image/svg')) continue;
                    if (!src) continue;
                    if (src.startsWith('data:') || src.startsWith('blob:') || src.startsWith('http')) {
                        results.push({ src, width, height });
                    }
                }
                return results;
            }"""
        )
        if img_info:
            return await page.query_selector_all("model-response:last-of-type img")
    except Exception:
        pass
    return []


async def _wait_for_images(page: Page, config: AppConfig, debug: bool = False) -> list:
    start = time.time()
    images = []
    saw_loading = False
    expanded_sections = False
    timeout_s = config.image_gen_timeout_ms // 1000

    while (time.time() - start) < timeout_s:
        elapsed = time.time() - start
        if not expanded_sections and elapsed > 10:
            await _expand_collapsed_sections(page)
            expanded_sections = True

        images = await _find_all(page, SELECTORS["response_images"])
        if not images:
            images = await _find_images_js(page)
        if not images:
            try:
                images = await page.query_selector_all("model-response img[src]:not([src=''])")
            except Exception:
                pass

        if images:
            real_images = []
            for img in images:
                try:
                    src = await img.get_attribute("src") or ""
                    if src.startswith("data:image/svg"):
                        continue
                    if len(src) > 100 or src.startswith("blob:") or src.startswith("http"):
                        real_images.append(img)
                except Exception:
                    continue
            if real_images:
                return real_images

        loading = await _find_element(page, SELECTORS["loading_indicator"], timeout=1_500)
        if loading:
            saw_loading = True
            await asyncio.sleep(3)
            continue

        if elapsed < _MIN_WAIT_BEFORE_GIVING_UP:
            await asyncio.sleep(3)
            continue

        if expanded_sections and elapsed > 40:
            await _expand_collapsed_sections(page)
            expanded_sections = False
            images = await _find_images_js(page)
            if images:
                return images

        try:
            text = await page.evaluate(
                """() => {
                    const responses = document.querySelectorAll('model-response');
                    if (responses.length === 0) return '';
                    return responses[responses.length - 1].innerText || '';
                }"""
            )
            if text and len(text.strip()) > 50:
                lower = text.strip().lower()
                if any(kw in lower for kw in ("depicting", "creating", "generating", "drawing")):
                    await asyncio.sleep(5)
                    continue
                break
        except Exception:
            pass

        if saw_loading:
            await asyncio.sleep(15)
            await _expand_collapsed_sections(page)
            images = await _find_images_js(page)
            if not images:
                images = await _find_all(page, SELECTORS["response_images"])
            if images:
                return images
            break

        await asyncio.sleep(3)

    if not images:
        screenshot_path = os.path.join(config.output_dir, f"debug_screenshot_{timestamp()}.png")
        ensure_dirs(config.output_dir, config.session_dir)
        try:
            await page.screenshot(path=screenshot_path, full_page=True)
        except Exception:
            pass
        if debug:
            await page.pause()

    return images


async def _download_image(page: Page, img_element, save_path: str) -> bool:
    src = await img_element.get_attribute("src")
    if not src:
        return False

    try:
        if src.startswith("data:"):
            _, b64data = src.split(",", 1)
            img_bytes = base64.b64decode(b64data)
        elif src.startswith("blob:"):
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
            _, b64data = b64_result.split(",", 1)
            img_bytes = base64.b64decode(b64data)
        else:
            response = await page.request.get(src)
            if response.status != 200:
                return False
            img_bytes = await response.body()
    except Exception:
        return False

    if len(img_bytes) < 5_000:
        return False

    ext = ".png"
    if src.startswith("data:"):
        mime = src.split(";")[0].split(":")[1] if ";" in src else ""
        ext = {"image/jpeg": ".jpg", "image/webp": ".webp", "image/gif": ".gif"}.get(mime, ".png")
    elif not src.startswith("blob:"):
        _, found_ext = os.path.splitext(urlparse(src).path)
        if found_ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            ext = found_ext

    base, _ = os.path.splitext(save_path)
    final_path = base + ext
    with open(final_path, "wb") as file_handle:
        file_handle.write(img_bytes)
    return True


async def generate_and_download(
    page: Page,
    config: AppConfig,
    prompt: str,
    *,
    output_dir: str | None = None,
    debug: bool = False,
) -> list[str]:
    target_output_dir = output_dir or config.output_dir
    ensure_dirs(target_output_dir, config.session_dir)
    saved_files: list[str] = []
    last_error: Exception | None = None

    for attempt in range(1, config.max_retries + 1):
        try:
            await _ensure_on_gemini(page, config)
            if attempt == 1:
                await _setup_gemini(page, config, debug=debug)
            await _send_prompt(page, config, prompt, debug=debug)
            images = await _wait_for_images(page, config, debug=debug)
            if not images:
                return saved_files

            ts = timestamp()
            slug = slugify(prompt)
            for idx, img in enumerate(images):
                filename = f"{ts}_{slug}_{idx}.png"
                save_path = os.path.join(target_output_dir, filename)
                if await _download_image(page, img, save_path):
                    saved_files.append(save_path)
            return saved_files
        except Exception as exc:
            last_error = exc
            if attempt < config.max_retries:
                wait = config.retry_backoff_base ** attempt
                await asyncio.sleep(wait)
                try:
                    await page.goto(config.gemini_url, wait_until="domcontentloaded")
                except Exception:
                    raise last_error
            else:
                raise last_error

    return saved_files
