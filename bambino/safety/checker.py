"""The deterministic checker: the only thing in Bambino that decides what runs.

The language model proposes. This module disposes. It contains no model calls,
no randomness and no natural language understanding -- just string matching
against config/safety_rules.conf, in a fixed order, with the same answer every
time for the same input.

Order of decision, highest priority first:

    1. hard-blocked pattern                     -> BLOCK   (all tiers, no override)
    2. destructive pattern aimed at a system path -> BLOCK
    3. more than one command, or a redirection   -> SHOW    (user reads it first)
    4. destructive pattern                       -> CONFIRM (yes/no, all tiers)
    5. on the Tier 1 allowlist, aimed at user space -> ALLOW
    6. everything else                           -> SHOW

SHOW is the important one: it is not a refusal. It is "this drops to Tier 2
behaviour for this single action", which is what the brief asks for.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .rules import RuleSet, load_rules

# Anything that turns one command into several, or writes somewhere the plain
# argument list does not reveal. A proposal containing these is never
# auto-executed, whatever else it looks like.
_SHELL_OPERATORS = re.compile(r"[;&|`\n]|\$\(|>|<|\{|\}")


class Decision:
    """Deliberately plain constants rather than an enum, so that a verdict can
    be logged, compared and read by a human without importing anything."""

    ALLOW = "allow"      # may run unsupervised in Tier 1
    CONFIRM = "confirm"  # yes/no question first, in every tier
    SHOW = "show"        # show the command, user confirms or types it
    BLOCK = "block"      # never runs


@dataclass(frozen=True)
class Verdict:
    decision: str
    rule_id: str
    reason: str
    command: str

    @property
    def blocked(self) -> bool:
        return self.decision == Decision.BLOCK

    @property
    def needs_confirmation(self) -> bool:
        return self.decision in (Decision.CONFIRM, Decision.SHOW)


class Checker:
    """Checks a single proposed command against the rules.

    `home` and `cwd` are passed in rather than read from the environment so the
    checker can be tested exhaustively on any machine.
    """

    def __init__(self, rules: RuleSet | None = None, home: str | None = None,
                 cwd: str | None = None):
        self.rules = rules if rules is not None else load_rules()
        self.home = (home or str(Path.home())).rstrip("/") or "/"
        self.cwd = cwd or self.home

    # --- the public entry points --------------------------------------------

    def check(self, command: str) -> Verdict:
        """Judge a command the model proposed."""
        command = (command or "").strip()
        if not command:
            return Verdict(Decision.SHOW, "empty", "there is no command here", command)

        hard = self.rules.match_hard_block(command)
        if hard:
            return Verdict(Decision.BLOCK, hard.rule_id, hard.message, command)

        destructive = self.rules.match_destructive(command)
        protected = self._protected_path_in(command)

        if destructive and protected:
            return Verdict(
                Decision.BLOCK,
                f"{destructive.rule_id}+protected-path",
                f"it would {destructive.message} in {protected}, which the system needs",
                command,
            )

        if _SHELL_OPERATORS.search(command):
            return Verdict(
                Decision.SHOW,
                "multiple-commands",
                "it joins commands together or writes to a file, so it is worth reading first",
                command,
            )

        if destructive:
            return Verdict(
                Decision.CONFIRM, destructive.rule_id, destructive.message, command
            )

        return self._check_allowlist(command, protected)

    def check_typed(self, command: str) -> Verdict:
        """Judge a command the user typed out themselves.

        The hard blocks and the destructive confirmations still apply -- those
        hold in every tier, by anyone. But there is no point showing people
        the command they just typed, so SHOW becomes ALLOW here.
        """
        verdict = self.check(command)
        if verdict.decision == Decision.SHOW:
            return Verdict(Decision.ALLOW, "typed-by-user", "you typed it yourself", command)
        return verdict

    # --- allowlist ------------------------------------------------------------

    def _check_allowlist(self, command: str, protected: str | None) -> Verdict:
        try:
            tokens = shlex.split(command)
        except ValueError:
            return Verdict(
                Decision.SHOW, "unparseable", "the quoting in this command is uneven", command
            )

        if not tokens:
            return Verdict(Decision.SHOW, "empty", "there is no command here", command)

        used_sudo = False
        if tokens[0] == "sudo":
            used_sudo = True
            tokens = tokens[1:]
            if not tokens:
                return Verdict(Decision.SHOW, "bare-sudo", "sudo on its own does nothing", command)

        program = tokens[0]
        if "/" in program:
            return Verdict(
                Decision.SHOW,
                "program-by-path",
                "it runs a program by its full path rather than by name",
                command,
            )

        rule = self.rules.allow.get(program)
        if rule is None:
            return Verdict(
                Decision.SHOW,
                "not-on-allowlist",
                f"'{program}' is not on the list of commands that run on their own",
                command,
            )

        if used_sudo and not (rule.sudo_ok and program in self.rules.allow_sudo):
            return Verdict(
                Decision.SHOW,
                "sudo-not-allowed",
                f"'{program}' is not allowed to run with sudo unsupervised",
                command,
            )

        args = tokens[1:]
        if not rule.accepts_any_subcommand():
            subcommand = args[0] if args else ""
            if subcommand not in rule.subcommands:
                shown = f"{program} {subcommand}".strip()
                return Verdict(
                    Decision.SHOW,
                    "subcommand-not-allowed",
                    f"'{shown}' is not one of the {program} actions that run on their own",
                    command,
                )

        unsafe = self.rules.match_unsafe_args(program, command)
        if unsafe:
            return Verdict(Decision.SHOW, f"unsafe-args:{program}", unsafe.message, command)

        if protected:
            return Verdict(
                Decision.SHOW,
                "touches-system-path",
                f"it reaches into {protected}, which belongs to the system",
                command,
            )

        if program in self.rules.user_space:
            outside = self._first_path_outside_home(args)
            if outside is not None:
                return Verdict(
                    Decision.SHOW,
                    "outside-home",
                    f"'{outside}' is outside your home folder",
                    command,
                )

        return Verdict(
            Decision.ALLOW, f"allow:{program}", "this is a safe, everyday command", command
        )

    # --- path helpers ---------------------------------------------------------

    def _protected_path_in(self, command: str) -> str | None:
        """Does the command mention a system location anywhere at all?"""
        for path in self.rules.protected_paths:
            pattern = re.compile(r"(^|[\s=\"'(])" + re.escape(path) + r"(/|\s|$|[\"')])")
            if pattern.search(command):
                return path
        return None

    def _first_path_outside_home(self, args) -> str | None:
        for arg in args:
            if arg.startswith("-"):
                continue
            resolved = self._resolve(arg)
            if resolved is None:
                continue
            if resolved != self.home and not resolved.startswith(self.home + "/"):
                return arg
        return None

    def _resolve(self, arg: str) -> str | None:
        """Work out where an argument points, without touching the filesystem.

        Purely lexical: no symlinks are followed, because the answer must be
        the same on every machine and must not depend on what happens to exist.
        """
        if not arg or arg in ("*", "."):
            return None
        if arg == "~":
            arg = self.home
        elif arg.startswith("~/"):
            arg = self.home + "/" + arg[2:].lstrip("/")
        base = PurePosixPath(arg) if arg.startswith("/") else PurePosixPath(self.cwd) / arg

        parts: list = []
        for part in base.parts:
            if part == "..":
                if len(parts) > 1:
                    parts.pop()
            elif part not in (".",):
                parts.append(part)
        return str(PurePosixPath(*parts)) if parts else "/"
