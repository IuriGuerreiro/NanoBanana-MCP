"""Typed data models for CLI and MCP surfaces."""

from __future__ import annotations

from typing import Literal, NotRequired, TypedDict


ModelName = Literal["Fast", "Thinking", "Pro"]


class GenerateImageRequest(TypedDict, total=False):
    prompt: str
    output_dir: str | None
    model: ModelName | None
    tool: str | None
    headless: bool | None
    debug: bool | None


class GeneratedFile(TypedDict):
    path: str
    filename: str
    bytes: int | None


class GenerateImageResult(TypedDict):
    ok: bool
    prompt: str
    model: str
    tool: str | None
    output_dir: str
    files: list[GeneratedFile]
    image_count: int
    used_saved_session: bool | None
    message: str
    error_code: NotRequired[str | None]


class LoginResult(TypedDict):
    ok: bool
    session_path: str
    message: str
    error_code: NotRequired[str | None]


class DoctorCheck(TypedDict):
    name: str
    ok: bool
    status: str
    detail: str


class DoctorResult(TypedDict):
    ok: bool
    checks: list[DoctorCheck]
    message: str
    error_code: NotRequired[str | None]

