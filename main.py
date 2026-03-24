#!/usr/bin/env python3
"""Nano Banana Web Scrapper — CLI entry point.

Usage:
    python main.py "a futuristic city at sunset"
    python main.py --login                          # force re-login
    python main.py --headless "a cat on a rocket"   # run headless (needs valid session)
    python main.py --debug "test prompt"            # pause at key steps for inspection
    python main.py --model Pro "a dragon"           # use a specific model
    python main.py --no-tool "just chat text"       # skip auto-selecting Create image
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from config import GEMINI_MODEL, GEMINI_TOOL, OUTPUT_DIR


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate images via Google Gemini (Nano Banana) and save them locally.",
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        default=None,
        help="The image-generation prompt to send to Gemini.",
    )
    parser.add_argument(
        "--login",
        action="store_true",
        help="Force a manual Google login (opens a headed browser).",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run the browser in headless mode (requires a valid saved session).",
    )
    parser.add_argument(
        "--output-dir",
        default=OUTPUT_DIR,
        help=f"Directory to save downloaded images (default: {OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--model",
        default=GEMINI_MODEL,
        choices=["Fast", "Thinking", "Pro"],
        help=f"Gemini model to use (default: {GEMINI_MODEL}, set in settings.json).",
    )
    parser.add_argument(
        "--tool",
        default=GEMINI_TOOL,
        help=f"Gemini tool to activate (default: '{GEMINI_TOOL}', set in settings.json).",
    )
    parser.add_argument(
        "--no-tool",
        action="store_true",
        help="Skip auto-selecting a tool (e.g. for text-only prompts).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Pause at key steps for manual DOM inspection.",
    )
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    # Late imports so --help is fast
    import config
    from playwright.async_api import async_playwright

    from auth import get_authenticated_context
    from scraper import generate_and_download
    from utils import ensure_dirs

    # Apply CLI overrides to the global config so scraper picks them up
    config.GEMINI_MODEL = args.model
    config.GEMINI_TOOL = "" if args.no_tool else args.tool

    ensure_dirs(args.output_dir)

    async with async_playwright() as pw:
        context, page = await get_authenticated_context(
            pw,
            force_login=args.login,
            headless=args.headless,
        )

        try:
            if args.prompt:
                print(f"\n[main] Prompt: {args.prompt}")
                print(f"[main] Model: {args.model} | Tool: {args.tool if not args.no_tool else '(none)'}\n")
                saved = await generate_and_download(
                    page,
                    args.prompt,
                    output_dir=args.output_dir,
                    debug=args.debug,
                )

                if saved:
                    print(f"\n[main] Done! {len(saved)} image(s) saved:")
                    for path in saved:
                        print(f"  → {path}")
                else:
                    print("\n[main] No images were saved.")
            elif args.login:
                print("[main] Login complete — session saved. You can now run with a prompt.")
            else:
                print("Error: Please provide a prompt or use --login.")
                print("Example: python main.py \"a cat riding a skateboard\"")
                sys.exit(1)
        finally:
            await context.close()


def main() -> None:
    args = parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
