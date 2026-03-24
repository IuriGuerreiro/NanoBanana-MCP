"""Configuration resolution for the NanoBanana package."""

from __future__ import annotations

from dataclasses import dataclass, replace
import json
from pathlib import Path
from typing import Any

from .models import ModelName


PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "settings.json"

DEFAULT_GEMINI_URL = "https://gemini.google.com/app"
DEFAULT_SESSION_DIR = PROJECT_ROOT / "session"
DEFAULT_STATE_FILE = DEFAULT_SESSION_DIR / "state.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"

DEFAULT_PAGE_LOAD_TIMEOUT = 30_000
DEFAULT_IMAGE_GEN_TIMEOUT_MS = 120_000
DEFAULT_SESSION_CHECK_TIMEOUT = 10_000
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFF_BASE = 2
DEFAULT_HEADLESS = False
DEFAULT_DEBUG = False
DEFAULT_MODEL: ModelName = "Fast"
DEFAULT_TOOL = "Create image"


SELECTORS = {
    "chat_input": [
        "rich-textarea .ql-editor[contenteditable='true']",
        "rich-textarea [contenteditable='true']",
        ".ql-editor[contenteditable='true']",
        "[contenteditable='true'][aria-label*='prompt']",
        "[contenteditable='true'][aria-label*='Enter']",
        "[contenteditable='true'][aria-label*='Ask']",
        "textarea[aria-label*='prompt']",
    ],
    "send_button": [
        "button[aria-label='Send message']",
        "button[aria-label='Send']",
        "button.send-button",
        "[data-mat-icon-name='send']",
        "button mat-icon[data-mat-icon-name='send']",
    ],
    "response_container": [
        "model-response message-content",
        "model-response .response-container",
        ".model-response-text",
        "message-content",
    ],
    "response_images": [
        "model-response message-content img",
        "model-response img",
        "message-content img",
        ".response-container img",
    ],
    "loading_indicator": [
        "model-response mat-progress-bar",
        "model-response .loading",
        ".thinking-indicator",
        "mat-progress-bar",
    ],
}


@dataclass(frozen=True)
class AppConfig:
    settings_path: str
    output_dir: str
    session_dir: str
    state_file: str
    model: ModelName
    tool: str | None
    image_gen_timeout_ms: int
    headless: bool
    debug: bool
    gemini_url: str = DEFAULT_GEMINI_URL
    page_load_timeout: int = DEFAULT_PAGE_LOAD_TIMEOUT
    session_check_timeout: int = DEFAULT_SESSION_CHECK_TIMEOUT
    max_retries: int = DEFAULT_MAX_RETRIES
    retry_backoff_base: int = DEFAULT_RETRY_BACKOFF_BASE


def load_settings_file(settings_path: str | None = None) -> tuple[dict[str, Any], str]:
    path = Path(settings_path) if settings_path else DEFAULT_SETTINGS_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in settings file: {path}") from exc
    return data, str(path)


def resolve_config(
    *,
    settings_path: str | None = None,
    output_dir: str | None = None,
    model: ModelName | None = None,
    tool: str | None | object = ...,
    headless: bool | None = None,
    debug: bool | None = None,
) -> AppConfig:
    settings, resolved_settings_path = load_settings_file(settings_path)

    resolved_output_dir = str(Path(output_dir or settings.get("output_dir") or DEFAULT_OUTPUT_DIR))
    resolved_model = model or settings.get("model") or DEFAULT_MODEL

    if tool is ...:
        resolved_tool = settings.get("tool", DEFAULT_TOOL)
    else:
        resolved_tool = tool

    return AppConfig(
        settings_path=resolved_settings_path,
        output_dir=resolved_output_dir,
        session_dir=str(DEFAULT_SESSION_DIR),
        state_file=str(DEFAULT_STATE_FILE),
        model=resolved_model,
        tool=resolved_tool,
        image_gen_timeout_ms=int(settings.get("image_gen_timeout_seconds", 120) * 1000),
        headless=DEFAULT_HEADLESS if headless is None else headless,
        debug=DEFAULT_DEBUG if debug is None else debug,
    )


def with_overrides(config: AppConfig, **updates: Any) -> AppConfig:
    return replace(config, **updates)

