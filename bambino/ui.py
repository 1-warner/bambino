"""Everything the user sees.

Kept in one place so the terminal keeps looking like a terminal: no boxes, no
banners mid-session, no spinner theatre. Bambino should be quiet enough that
you forget it is there until you ask it something.
"""

from __future__ import annotations

import os
import sys

_COLOUR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None

RESET = "\033[0m" if _COLOUR else ""
DIM = "\033[2m" if _COLOUR else ""
BOLD = "\033[1m" if _COLOUR else ""
GREEN = "\033[32m" if _COLOUR else ""
YELLOW = "\033[33m" if _COLOUR else ""
RED = "\033[31m" if _COLOUR else ""
CYAN = "\033[36m" if _COLOUR else ""


def say(message: str = "") -> None:
    print(message)


def dim(message: str) -> None:
    print(f"{DIM}{message}{RESET}")


def note(message: str) -> None:
    print(f"{CYAN}bambino{RESET} {message}")


def warn(message: str) -> None:
    print(f"{YELLOW}bambino{RESET} {message}")


def refuse(message: str) -> None:
    print(f"{RED}bambino{RESET} {message}")


def command_line(command: str) -> None:
    """Show a command the way a tutorial would, so it can be read and copied."""
    print(f"  {BOLD}{command}{RESET}")


def thinking(on: bool) -> None:
    if not _COLOUR:
        return
    if on:
        sys.stdout.write(f"{DIM}thinking...{RESET}")
        sys.stdout.flush()
    else:
        sys.stdout.write("\r" + " " * 12 + "\r")
        sys.stdout.flush()


def ask_yes_no(question: str, default_no: bool = True) -> bool:
    """A plain yes/no question. Anything that is not a clear yes means no."""
    suffix = "[y/N]" if default_no else "[Y/n]"
    try:
        answer = input(f"{CYAN}bambino{RESET} {question} {suffix} ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    if not answer:
        return not default_no
    return answer in ("y", "yes")


def ask_line(prompt: str) -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        return ""
