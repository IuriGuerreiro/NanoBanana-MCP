"""Configuration constants for the Nano Banana Web Scrapper."""

import os

# URLs
GEMINI_URL = "https://gemini.google.com/app"

# Directories
SESSION_DIR = "session"
STATE_FILE = os.path.join(SESSION_DIR, "state.json")
OUTPUT_DIR = "output"

# Timeouts (milliseconds)
PAGE_LOAD_TIMEOUT = 30_000
IMAGE_GEN_TIMEOUT = 90_000
SESSION_CHECK_TIMEOUT = 10_000

# Retry settings
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2  # seconds

# --- DOM Selectors (centralized for easy updates when Gemini UI changes) ---

# The chat input area — Gemini uses a rich-textarea web component with a
# contenteditable paragraph inside it, or sometimes a plain contenteditable div.
SELECTORS = {
    # Input area: try these in order
    "chat_input": [
        "rich-textarea .ql-editor[contenteditable='true']",
        "rich-textarea [contenteditable='true']",
        ".ql-editor[contenteditable='true']",
        "[contenteditable='true'][aria-label*='prompt']",
        "[contenteditable='true'][aria-label*='Enter']",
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
}
