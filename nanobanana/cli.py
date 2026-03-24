"""CLI entrypoint for NanoBanana."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .app import create_app_service
from .mcp_server import run_server


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nanobanana", description="Generate Gemini images via CLI or expose the tool over MCP.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    login_parser = subparsers.add_parser("login", help="Open a browser and persist a Gemini session.")
    login_parser.add_argument("--force", action="store_true", help="Force a fresh login even if a saved session exists.")
    login_parser.add_argument("--headless", action="store_true", help="Ignored for interactive login; a visible browser is always used.")
    login_parser.add_argument("--settings", help="Path to a settings JSON file.")

    generate_parser = subparsers.add_parser("generate", help="Generate image(s) from a prompt.")
    generate_parser.add_argument("prompt", help="Prompt to send to Gemini.")
    generate_parser.add_argument("--output-dir", help="Directory to save downloaded images.")
    generate_parser.add_argument("--model", choices=["Fast", "Thinking", "Pro"], help="Gemini model override.")
    generate_parser.add_argument("--tool", help="Gemini tool override.")
    generate_parser.add_argument("--no-tool", action="store_true", help="Disable tool selection for this request.")
    generate_parser.add_argument("--headless", action="store_true", help="Run the browser headless. Requires a valid saved session.")
    generate_parser.add_argument("--debug", action="store_true", help="Pause the browser at key inspection points.")
    generate_parser.add_argument("--login", action="store_true", help="Force interactive login before generating.")
    generate_parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
    generate_parser.add_argument("--settings", help="Path to a settings JSON file.")

    mcp_parser = subparsers.add_parser("mcp", help="Start the NanoBanana MCP server over stdio.")
    mcp_parser.add_argument("--settings", help="Path to a settings JSON file.")
    mcp_parser.add_argument("--output-dir", help="Default output directory for MCP requests.")
    mcp_parser.add_argument("--model", choices=["Fast", "Thinking", "Pro"], help="Default model for MCP requests.")
    mcp_parser.add_argument("--tool", help="Default tool for MCP requests.")
    mcp_parser.add_argument("--no-tool", action="store_true", help="Disable tool selection by default for MCP requests.")
    mcp_parser.add_argument("--headless", action="store_true", help="Default to headless generation for MCP requests.")
    mcp_parser.add_argument("--debug", action="store_true", help="Default debug mode for MCP requests.")

    doctor_parser = subparsers.add_parser("doctor", help="Check local runtime readiness.")
    doctor_parser.add_argument("--settings", help="Path to a settings JSON file.")

    return parser


def _tool_override(args: argparse.Namespace):
    return None if getattr(args, "no_tool", False) else getattr(args, "tool", ...)


def _print_json(payload: dict) -> None:
    print(json.dumps(payload, indent=2))


def _print_generate_result(result: dict) -> None:
    print(result["message"])
    for file_info in result.get("files", []):
        print(file_info["path"])


def _print_doctor_result(result: dict) -> None:
    print(result["message"])
    for check in result["checks"]:
        print(f"[{check['status']}] {check['name']}: {check['detail']}")


async def _run_async_command(args: argparse.Namespace) -> int:
    app_service = create_app_service(
        settings_path=getattr(args, "settings", None),
        output_dir=getattr(args, "output_dir", None),
        model=getattr(args, "model", None),
        tool=_tool_override(args),
        headless=getattr(args, "headless", None),
        debug=getattr(args, "debug", None),
    )

    if args.command == "login":
        if args.headless:
            print("Interactive login always uses a visible browser; ignoring --headless.", file=sys.stderr)
        result = await app_service.login(force=args.force, headless=False)
        print(result["message"])
        print(result["session_path"])
        return 0

    if args.command == "generate":
        if args.login:
            await app_service.login(force=True, headless=False)
        request = {
            "prompt": args.prompt,
            "output_dir": args.output_dir,
            "model": args.model,
            "headless": args.headless,
            "debug": args.debug,
        }
        if args.no_tool:
            request["tool"] = None
        elif args.tool is not None:
            request["tool"] = args.tool

        result = await app_service.generate_image(request)
        if args.json:
            _print_json(result)
        else:
            _print_generate_result(result)
        return 0 if result["ok"] else 1

    if args.command == "doctor":
        result = await app_service.doctor()
        _print_doctor_result(result)
        return 0 if result["ok"] else 1

    raise RuntimeError(f"Unsupported async command: {args.command}")


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        run_server(
            settings_path=args.settings,
            output_dir=args.output_dir,
            model=args.model,
            tool=_tool_override(args),
            headless=args.headless,
            debug=args.debug,
        )
        return

    raise SystemExit(asyncio.run(_run_async_command(args)))


if __name__ == "__main__":
    main()

