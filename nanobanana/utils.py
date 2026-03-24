"""Utility helpers for the package."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re


def slugify(text: str, max_len: int = 50) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "_", text)
    text = text.strip("_")
    return text[:max_len] or "image"


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_dirs(output_dir: str, session_dir: str) -> None:
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    Path(session_dir).mkdir(parents=True, exist_ok=True)


def file_size(path: str) -> int | None:
    try:
        return os.path.getsize(path)
    except OSError:
        return None
