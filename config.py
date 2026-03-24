"""Configuration constants for the Nano Banana Web Scrapper.

User-facing settings are loaded from settings.json (model, tool, timeout, etc.).
"""

import json
import os

# --- Load user settings from settings.json ---
_SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "settings.json")

def _load_settings() -> dict:
    try:
        with open(_SETTINGS_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

SETTINGS = _load_settings()

# URLs
GEMINI_URL = "https://gemini.google.com/app"

# Directories
SESSION_DIR = "session"
STATE_FILE = os.path.join(SESSION_DIR, "state.json")
OUTPUT_DIR = SETTINGS.get("output_dir", "output")

# User-configurable: which Gemini model to select (Fast, Thinking, Pro)
GEMINI_MODEL = SETTINGS.get("model", "Fast")

# User-configurable: which tool to activate (e.g. "Create image")
GEMINI_TOOL = SETTINGS.get("tool", "Create image")

# Timeouts (milliseconds)
PAGE_LOAD_TIMEOUT = 30_000
IMAGE_GEN_TIMEOUT = SETTINGS.get("image_gen_timeout_seconds", 120) * 1000
SESSION_CHECK_TIMEOUT = 10_000

# Retry settings
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2  # seconds

# --- DOM Selectors (centralized for easy updates when Gemini UI changes) ---

SELECTORS = {
    # Input area: try these in order
    "chat_input": [
        "rich-textarea .ql-editor[contenteditable='true']",
        "rich-textarea [contenteditable='true']",
        ".ql-editor[contenteditable='true']",
        "[contenteditable='true'][aria-label*='prompt']",
        "[contenteditable='true'][aria-label*='Enter']",
        "[contenteditable='true'][aria-label*='Ask']",
        "textarea[aria-label*='prompt']",
    ],
    # Send / submit button
    "send_button": [
        "button[aria-label='Send message']",
        "button[aria-label='Send']",
        "button.send-button",
        "[data-mat-icon-name='send']",
        "button mat-icon[data-mat-icon-name='send']",
    ],
    # Response container — the most recent model turn
    "response_container": [
        "model-response message-content",
        "model-response .response-container",
        ".model-response-text",
        "message-content",
    ],
    # Images inside a response
    "response_images": [
        "model-response message-content img",
        "model-response img",
        "message-content img",
        ".response-container img",
    ],
    # Loading / thinking indicator (present while generating)
    "loading_indicator": [
        "model-response mat-progress-bar",
        "model-response .loading",
        ".thinking-indicator",
        "mat-progress-bar",
    ],

    # --- Model & Tool selection UI ---

    # The model dropdown button (shows "Fast v", "Pro v", etc.)
    "model_dropdown_button": [
        "button[aria-label*='model']",
        "button:has-text('Fast')",
        "button:has-text('Thinking')",
        "button:has-text('Pro')",
        ".model-selector button",
        "[data-test-id='model-selector']",
    ],
    # Individual model option in the dropdown menu
    "model_menu": [
        "[role='listbox']",
        "[role='menu']",
        ".model-menu",
        "mat-option",
    ],
    # The "Tools" button
    "tools_button": [
        "button[aria-label='Tools']",
        "button:has-text('Tools')",
        "[data-test-id='tools-button']",
    ],
    # Individual tool options inside the tools menu
    "tools_menu": [
        "[role='menu']",
        "[role='listbox']",
        ".tools-menu",
    ],
}
