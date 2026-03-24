"""Utility helpers for the Nano Banana Web Scrapper."""

import os
import re
from datetime import datetime

from config import OUTPUT_DIR, SESSION_DIR


def slugify(text: str, max_len: int = 50) -> str:
    """Convert text to a filesystem-safe slug."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    text = text.strip("_")
    return text[:max_len]


def timestamp() -> str:
    """Return a formatted timestamp string for filenames."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_dirs(output_dir: str | None = None) -> None:
    """Create output/ and session/ directories if they don't exist."""
    os.makedirs(output_dir or OUTPUT_DIR, exist_ok=True)
    os.makedirs(SESSION_DIR, exist_ok=True)
