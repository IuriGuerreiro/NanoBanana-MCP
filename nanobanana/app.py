"""Shared application service for CLI and MCP."""

from __future__ import annotations

import asyncio

from playwright.async_api import async_playwright

from .auth import AuthRequiredError, open_authenticated_session
from .config import AppConfig, resolve_config, with_overrides
from .doctor import run_doctor
from .models import DoctorResult, GenerateImageRequest, GenerateImageResult, LoginResult
from .scraper import generate_and_download
from .utils import ensure_dirs, file_size


class AppService:
    def __init__(self, base_config: AppConfig):
        self.base_config = base_config
        self._lock = asyncio.Lock()

    def resolve_runtime_config(
        self,
        *,
        output_dir: str | None = None,
        model: str | None = None,
        tool: str | None | object = ...,
        headless: bool | None = None,
        debug: bool | None = None,
    ) -> AppConfig:
        updates = {}
        if output_dir is not None:
            updates["output_dir"] = output_dir
        if model is not None:
            updates["model"] = model
        if tool is not ...:
            updates["tool"] = tool
        if headless is not None:
            updates["headless"] = headless
        if debug is not None:
            updates["debug"] = debug
        return with_overrides(self.base_config, **updates)

    async def login(self, *, force: bool = False, headless: bool = False) -> LoginResult:
        async with self._lock:
            config = self.resolve_runtime_config(headless=headless)
            ensure_dirs(config.output_dir, config.session_dir)
            async with async_playwright() as playwright:
                session = await open_authenticated_session(
                    playwright,
                    config,
                    force_login=force,
                    allow_interactive_login=True,
                    headless=False,
                )
                try:
                    return {
                        "ok": True,
                        "session_path": config.state_file,
                        "message": "Login complete. Saved session is ready for CLI and MCP use.",
                    }
                finally:
                    await session.context.close()

    async def generate_image(self, request: GenerateImageRequest) -> GenerateImageResult:
        prompt = request.get("prompt", "").strip()
        if not prompt:
            return {
                "ok": False,
                "prompt": "",
                "model": self.base_config.model,
                "tool": self.base_config.tool,
                "output_dir": self.base_config.output_dir,
                "files": [],
                "image_count": 0,
                "used_saved_session": None,
                "message": "Prompt is required.",
                "error_code": "VALIDATION_ERROR",
            }

        tool_value = ...
        if "tool" in request:
            tool_value = request.get("tool")

        config = self.resolve_runtime_config(
            output_dir=request.get("output_dir"),
            model=request.get("model"),
            tool=tool_value,
            headless=request.get("headless"),
            debug=request.get("debug"),
        )

        async with self._lock:
            ensure_dirs(config.output_dir, config.session_dir)
            try:
                async with async_playwright() as playwright:
                    session = await open_authenticated_session(
                        playwright,
                        config,
                        force_login=False,
                        allow_interactive_login=False,
                    )
                    try:
                        saved_paths = await generate_and_download(
                            session.page,
                            config,
                            prompt,
                            output_dir=config.output_dir,
                            debug=config.debug,
                        )
                        used_saved_session = session.used_saved_session
                    finally:
                        await session.context.close()
            except AuthRequiredError as exc:
                return {
                    "ok": False,
                    "prompt": prompt,
                    "model": config.model,
                    "tool": config.tool,
                    "output_dir": config.output_dir,
                    "files": [],
                    "image_count": 0,
                    "used_saved_session": None,
                    "message": str(exc),
                    "error_code": "AUTH_REQUIRED",
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "prompt": prompt,
                    "model": config.model,
                    "tool": config.tool,
                    "output_dir": config.output_dir,
                    "files": [],
                    "image_count": 0,
                    "used_saved_session": None,
                    "message": str(exc),
                    "error_code": "SCRAPE_ERROR",
                }

        files = [
            {"path": path, "filename": path.split("\\")[-1].split("/")[-1], "bytes": file_size(path)}
            for path in saved_paths
        ]
        return {
            "ok": True,
            "prompt": prompt,
            "model": config.model,
            "tool": config.tool,
            "output_dir": config.output_dir,
            "files": files,
            "image_count": len(files),
            "used_saved_session": used_saved_session,
            "message": f"Saved {len(files)} image(s)." if files else "No images were saved.",
        }

    async def doctor(self) -> DoctorResult:
        async with self._lock:
            return await run_doctor(self.base_config)


def create_app_service(
    *,
    settings_path: str | None = None,
    output_dir: str | None = None,
    model: str | None = None,
    tool: str | None | object = ...,
    headless: bool | None = None,
    debug: bool | None = None,
) -> AppService:
    config = resolve_config(
        settings_path=settings_path,
        output_dir=output_dir,
        model=model,
        tool=tool,
        headless=headless,
        debug=debug,
    )
    return AppService(config)
