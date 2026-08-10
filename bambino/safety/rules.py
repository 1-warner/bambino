"""Reads config/safety_rules.conf into plain data structures.

No cleverness lives here on purpose. If this parser ever needs to be clever,
the rules file format is wrong.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .. import config

_SECTION_RE = re.compile(r"^\[([a-z_]+)\]$")


@dataclass(frozen=True)
class Pattern:
    """One regex rule: an id, what it matches, and how to explain it."""

    rule_id: str
    regex: "re.Pattern[str]"
    message: str


@dataclass(frozen=True)
class AllowRule:
    """One allowlisted program."""

    program: str
    subcommands: frozenset  # empty set means "any"
    sudo_ok: bool

    def accepts_any_subcommand(self) -> bool:
        return not self.subcommands


@dataclass
class RuleSet:
    hard_blocks: list = field(default_factory=list)
    destructive: list = field(default_factory=list)
    allow: dict = field(default_factory=dict)
    allow_sudo: frozenset = frozenset()
    user_space: frozenset = frozenset()
    protected_paths: tuple = ()
    unsafe_args: list = field(default_factory=list)
    source: Path | None = None

    def match_hard_block(self, command: str):
        return _first_match(self.hard_blocks, command)

    def match_destructive(self, command: str):
        return _first_match(self.destructive, command)

    def match_unsafe_args(self, program: str, command: str):
        for pattern in self.unsafe_args:
            if pattern.rule_id == program and pattern.regex.search(command):
                return pattern
        return None


def _first_match(patterns, command: str):
    for pattern in patterns:
        if pattern.regex.search(command):
            return pattern
    return None


def _split_fields(line: str, limit: int = -1) -> list:
    """Split a rule line on pipes.

    `limit` matters for the pattern sections: a regex is full of pipes of its
    own, so only the first two are treated as separators and the rest of the
    line is the pattern, verbatim.
    """
    parts = line.split("|", limit) if limit >= 0 else line.split("|")
    return [part.strip() for part in parts]


def _compile(rule_id: str, raw: str, path: Path) -> "re.Pattern[str]":
    try:
        return re.compile(raw, re.IGNORECASE)
    except re.error as exc:  # pragma: no cover - a broken rules file
        raise ValueError(f"{path}: rule '{rule_id}' has a bad pattern: {exc}") from exc


def load_rules(path: Path | None = None) -> RuleSet:
    """Parse the rules file. Raises if it is missing -- Bambino must not run
    without a safety layer, and silently falling back to 'allow everything'
    would be exactly the wrong failure mode."""
    path = path or config.rules_file()
    if not path.is_file():
        raise FileNotFoundError(
            f"Bambino's safety rules are missing ({path}). Refusing to run without them."
        )

    rules = RuleSet(source=path)
    allow_sudo: set = set()
    user_space: set = set()
    protected: list = []
    section = ""

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        header = _SECTION_RE.match(line)
        if header:
            section = header.group(1)
            continue

        if section in ("hard_block", "destructive"):
            fields = _split_fields(line, 2)
            if len(fields) < 3:
                continue
            rule_id, message, pattern = fields
            entry = Pattern(rule_id, _compile(rule_id, pattern, path), message)
            (rules.hard_blocks if section == "hard_block" else rules.destructive).append(entry)

        elif section == "allow":
            fields = _split_fields(line)
            program = fields[0]
            subs_raw = fields[1] if len(fields) > 1 else "*"
            sudo_raw = fields[2] if len(fields) > 2 else ""
            subs = (
                frozenset()
                if subs_raw in ("*", "")
                else frozenset(s.strip() for s in subs_raw.split(",") if s.strip())
            )
            rules.allow[program] = AllowRule(
                program=program, subcommands=subs, sudo_ok=sudo_raw.lower() == "sudo"
            )

        elif section == "allow_sudo":
            allow_sudo.add(line)

        elif section == "user_space":
            user_space.add(line)

        elif section == "protected_paths":
            protected.append(line.rstrip("/"))

        elif section == "unsafe_args":
            fields = _split_fields(line, 2)
            if len(fields) < 3:
                continue
            program, message, pattern = fields
            rules.unsafe_args.append(
                Pattern(program, _compile(program, pattern, path), message)
            )

    rules.allow_sudo = frozenset(allow_sudo)
    rules.user_space = frozenset(user_space)
    rules.protected_paths = tuple(protected)
    return rules
