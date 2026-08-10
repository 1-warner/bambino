"""The middle of Bambino: question in, checked action out.

The path a request takes is always the same, and always in this order:

    user's words
        -> model (proposes; decides nothing)
        -> proposal parser (structure, never trust prose)
        -> safety checker (deterministic; the only authority)
        -> tier policy (how much the user has to touch it)
        -> shell (only if the two steps above agreed)

There is no shortcut around the checker, and nothing here asks the model what
it thinks about safety.
"""

from __future__ import annotations

from . import proposal as proposal_parser
from . import tiers, ui
from .config import Settings
from .executor import Shell
from .runtime import ModelRuntime, ModelUnavailable
from .safety.checker import Checker, Decision, Verdict


class Engine:
    def __init__(self, settings: Settings, runtime: ModelRuntime, checker: Checker,
                 shell: Shell, system_prompt: str):
        self.settings = settings
        self.runtime = runtime
        self.checker = checker
        self.shell = shell
        self.system_prompt = system_prompt

    # --- the two ways in ------------------------------------------------------

    def handle_request(self, text: str, tier: int) -> None:
        """A plain-English request: ask the model, then check what it proposes."""
        try:
            reply = self._ask_model(text, tier)
        except ModelUnavailable as exc:
            ui.warn(f"{exc}")
            ui.dim("  You can keep using this terminal normally in the meantime.")
            return

        prop = proposal_parser.parse(reply)

        if prop.action == proposal_parser.ANSWER:
            ui.note(prop.text or "I am not sure about that one.")
            return

        if prop.action == proposal_parser.HINT or not tiers.gives_commands(tier):
            self._give_hint(prop)
            return

        if not prop.has_command:
            ui.note(prop.text or "I am not sure about that one.")
            return

        verdict = self.checker.check(prop.command)
        self._act(verdict, prop.why, tier)

    def handle_typed_command(self, command: str) -> None:
        """Something the user typed themselves. Hard blocks still apply."""
        verdict = self.checker.check_typed(command)

        if verdict.blocked:
            self._explain_block(verdict)
            return

        if verdict.decision == Decision.CONFIRM:
            if not ui.ask_yes_no(f"that will {verdict.reason}. Go ahead?"):
                ui.dim("  Nothing was run.")
                return

        self.shell.run(command)

    # --- model ----------------------------------------------------------------

    def _ask_model(self, text: str, tier: int) -> str:
        system = f"{self.system_prompt}\n\n{tiers.instructions_for(tier)}"
        ui.thinking(True)
        try:
            return self.runtime.ask(system, text)
        finally:
            ui.thinking(False)

    # --- tier policy ----------------------------------------------------------

    def _act(self, verdict: Verdict, why: str, tier: int) -> None:
        if verdict.blocked:
            self._explain_block(verdict)
            return

        if verdict.decision == Decision.CONFIRM:
            self._confirm_destructive(verdict, why)
            return

        if verdict.decision == Decision.ALLOW and tiers.auto_executes(tier):
            if why:
                ui.note(why)
            ui.dim(f"  {verdict.command}")
            self.shell.run(verdict.command)
            return

        # Tier 2, or a Tier 1 action that fell off the allowlist: show it and
        # let the user be the one who says go.
        self._show_and_confirm(verdict, why, tier)

    def _confirm_destructive(self, verdict: Verdict, why: str) -> None:
        """The one interrupt that applies in every tier, Tier 1 included."""
        if why:
            ui.note(why)
        ui.command_line(verdict.command)
        if ui.ask_yes_no(f"this will {verdict.reason}. Should I go ahead?"):
            self.shell.run(verdict.command)
        else:
            ui.dim("  Left alone.")

    def _show_and_confirm(self, verdict: Verdict, why: str, tier: int) -> None:
        if why:
            ui.note(why)
        else:
            ui.note("here is the command for that:")
        ui.command_line(verdict.command)

        if verdict.decision == Decision.SHOW and tier == tiers.BAMBINO:
            ui.dim(f"  Checking with you first: {verdict.reason}.")

        typed = ui.ask_line(
            f"{ui.DIM}  type it yourself to run it, or press y to confirm "
            f"(anything else cancels): {ui.RESET}"
        ).strip()

        if typed in ("y", "yes") or typed == verdict.command.strip():
            self.shell.run(verdict.command)
        else:
            ui.dim("  Nothing was run.")

    def _give_hint(self, prop) -> None:
        if prop.text:
            ui.note(prop.text)
            return
        if prop.command:
            # The model handed over a full command in a tier that does not give
            # them out. Keep the nudge, drop the answer.
            first_word = prop.command.split()[0]
            if first_word == "sudo" and len(prop.command.split()) > 1:
                first_word = prop.command.split()[1]
            ui.note(f"the command you want starts with '{first_word}'. Try 'man {first_word}'.")
            return
        ui.note("have a go first -- ask me again if you get stuck.")

    def _explain_block(self, verdict: Verdict) -> None:
        ui.refuse(f"no. That is {verdict.reason}.")
        ui.dim(f"  Blocked by rule '{verdict.rule_id}'. This one cannot be turned off.")
