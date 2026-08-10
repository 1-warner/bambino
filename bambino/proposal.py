"""Turns the model's reply into a structured proposal.

The model is told to answer in `KEY: value` lines. Small models drift, so this
parser is forgiving about the shape of the reply and completely unforgiving
about the result: anything it cannot read confidently becomes a plain answer,
never a command. Failing to parse must never mean failing open.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RUN = "run"
SHOW = "show"
HINT = "hint"
ANSWER = "answer"

_KEY_RE = re.compile(r"^\s*(ACTION|COMMAND|WHY|HINT|ANSWER)\s*:\s*(.*)$", re.IGNORECASE)
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)\s*\w*\s*$")


@dataclass(frozen=True)
class Proposal:
    action: str
    command: str = ""
    why: str = ""
    text: str = ""

    @property
    def has_command(self) -> bool:
        return self.action in (RUN, SHOW) and bool(self.command)


def parse(reply: str) -> Proposal:
    fields: dict = {}
    leftovers: list = []

    for line in (reply or "").splitlines():
        if _FENCE_RE.match(line):
            continue
        match = _KEY_RE.match(line)
        if match:
            key = match.group(1).lower()
            value = match.group(2).strip()
            # Last one wins: if the model restates itself, trust its final word.
            fields[key] = value
        elif line.strip():
            leftovers.append(line.strip())

    action = fields.get("action", "").strip().lower()
    command = _clean_command(fields.get("command", ""))
    why = fields.get("why", "").strip()
    text = fields.get("answer") or fields.get("hint") or " ".join(leftovers)

    if action not in (RUN, SHOW, HINT, ANSWER):
        # No usable ACTION line. Infer only in the safe direction.
        action = SHOW if command else ANSWER

    if action in (RUN, SHOW) and not command:
        action = ANSWER
        text = text or why

    if action == HINT and not text:
        action = ANSWER

    return Proposal(action=action, command=command, why=why, text=text.strip())


def _clean_command(raw: str) -> str:
    """Strip the decoration small models like to add, without rewriting the
    command itself. If what is left looks like prose rather than a command,
    return nothing -- an empty command can only ever downgrade the reply."""
    command = (raw or "").strip()
    command = command.strip("`")
    if command.startswith("$ "):
        command = command[2:]
    command = command.strip()

    if not command or "\n" in command:
        return ""
    if len(command) > 400:
        return ""
    return command
