"""Environment diagnostics."""

from __future__ import annotations

from pathlib import Path

from playwright.async_api import async_playwright

from .browser import launch_browser
from .config import AppConfig
from .models import DoctorCheck, DoctorResult
from .utils import ensure_dirs


async def run_doctor(config: AppConfig) -> DoctorResult:
    checks: list[DoctorCheck] = []
    ensure_dirs(config.output_dir, config.session_dir)

    settings_path = Path(config.settings_path)
    state_path = Path(config.state_file)
    session_dir = Path(config.session_dir)
    output_dir = Path(config.output_dir)

    checks.append(
        {
            "name": "settings_file",
            "ok": settings_path.exists(),
            "status": "ok" if settings_path.exists() else "missing",
            "detail": str(settings_path),
        }
    )
    checks.append(
        {
            "name": "session_dir",
            "ok": session_dir.is_dir(),
            "status": "ok" if session_dir.is_dir() else "missing",
            "detail": str(session_dir),
        }
    )
    checks.append(
        {
            "name": "output_dir",
            "ok": output_dir.is_dir(),
            "status": "ok" if output_dir.is_dir() else "missing",
            "detail": str(output_dir),
        }
    )
    checks.append(
        {
            "name": "saved_session_state",
            "ok": state_path.exists(),
            "status": "present" if state_path.exists() else "missing",
            "detail": str(state_path),
        }
    )

    try:
        async with async_playwright() as playwright:
            handle = await launch_browser(playwright, config, headless=True)
            if handle.persistent_context is not None:
                await handle.persistent_context.close()
            elif handle.browser is not None:
                await handle.browser.close()
        checks.append(
            {
                "name": "browser_launch",
                "ok": True,
                "status": "ok",
                "detail": "Playwright browser launch succeeded.",
            }
        )
    except Exception as exc:
        checks.append(
            {
                "name": "browser_launch",
                "ok": False,
                "status": "failed",
                "detail": str(exc),
            }
        )

    overall_ok = all(check["ok"] or check["name"] in {"saved_session_state", "settings_file"} for check in checks)
    message = "Environment looks ready." if overall_ok else "Environment has one or more blocking issues."
    return {"ok": overall_ok, "checks": checks, "message": message}

