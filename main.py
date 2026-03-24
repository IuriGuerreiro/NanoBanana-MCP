#!/usr/bin/env python3
"""Backward-compatible CLI shim."""

from __future__ import annotations

import sys

from nanobanana.cli import main as cli_main


def main() -> None:
    argv = sys.argv[1:]
    known_commands = {"login", "generate", "mcp", "doctor"}
    if not argv:
        argv = ["generate"]
    elif argv[0] not in known_commands:
        non_flag_args = [arg for arg in argv if not arg.startswith("-")]
        if "--login" in argv and not non_flag_args:
            argv = ["login", *(arg for arg in argv if arg != "--login")]
        else:
            argv = ["generate", *argv]
    cli_main(argv)


if __name__ == "__main__":
    main()
