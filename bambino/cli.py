"""The terminal-facing front end.

Thin on purpose. It reads a line, works out whether it is a command, a request
or one of Bambino's own words, and hands it on. All the judgement lives in
bambino/safety, all the model handling in bambino/runtime and bambino/engine.

From the user's side this is just their terminal. Same prompt, same commands,
same output -- with the option of describing what they want instead.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from . import __version__, config, firstrun, health, tiers, ui
from .config import Settings
from .engine import Engine
from .executor import Shell
from .runtime import ModelRuntime, ModelUnavailable
from .safety.checker import Checker, Decision
from .safety.rules import load_rules
from .state import State, parse_tier

# Words the shell handles itself, which `which` will never find.
SHELL_BUILTINS = {
    "cd", "export", "source", ".", "alias", "unalias", "set", "unset", "umask",
    "exit", "logout", "jobs", "fg", "bg", "wait", "times", "trap", "eval",
    "exec", "shift", "read", "readonly", "local", "declare", "let", "test",
}

# Little words that turn up in sentences and essentially never in a command.
# Only function words: a noun like "file" or "date" is a program name too.
SENTENCE_WORDS = {
    "a", "an", "the", "my", "me", "mine", "i", "you", "your", "please",
    "how", "what", "why", "when", "where", "which", "who", "whose",
    "is", "are", "was", "be", "am", "do", "does", "did", "can", "could",
    "should", "would", "will", "want", "wants", "need", "needs", "like",
    "to", "for", "of", "with", "from", "about", "into", "some", "any",
    "this", "that", "these", "those", "it", "and", "or", "but", "not",
    "up", "down", "out", "off", "again", "here", "there", "all",
    "something", "anything", "everything", "nothing",
}

HELP = """
  Bambino -- your terminal, with a helper underneath.

  Just use the terminal as normal. When you do not know the command, type what
  you want in plain English instead:

      install a program for playing videos
      how much space is left on my disk
      scan my downloads folder for viruses

  Switching how much help you get:
      tier 1   or  bambino    you say it, Bambino does it
      tier 2   or  preteen    Bambino shows the command, you confirm it
      tier 3   or  adult      you type the commands, Bambino only nudges

  Freeing up memory:
      bambino pause           unloads the helper completely
      bambino resume          loads it again

  The weekly look around:
      bambino health          what it last found, and when it last looked
      bambino health on/off   turn the weekly check on or off
      bambino health now      look right now, and say what it finds

  Other things:
      bambino status          what is running, and which tier you are in
      bambino check "<cmd>"   ask the safety layer what it thinks of a command
      bambino setup           show the first-run screen again
      bambino help            this text
      exit                    leave Bambino (your terminal stays open)

  Forcing one or the other:
      ! ls -l                 always run as a command
      ? what does ls -l do    always send to the helper
"""


class App:
    def __init__(self):
        self.settings = Settings.load()
        self.state = State.load()
        self.shell = Shell()
        self.runtime = ModelRuntime(self.settings)
        self.checker = Checker(rules=load_rules(), home=str(Path.home()),
                               cwd=str(self.shell.cwd))
        self.engine = Engine(
            settings=self.settings,
            runtime=self.runtime,
            checker=self.checker,
            shell=self.shell,
            system_prompt=_read_system_prompt(),
            on_scan_complete=health.note_scan,
        )

    # --- session --------------------------------------------------------------

    def run_session(self) -> int:
        if not self.state.setup_done:
            self.state = firstrun.run(self.state)

        self._greet()
        self._health_on_open()

        if self.settings.bool("load_on_start", True) and not self.state.paused:
            self._preload()

        while True:
            self.checker.cwd = str(self.shell.cwd)
            try:
                line = input(self.shell.prompt())
            except EOFError:
                print()
                return 0
            except KeyboardInterrupt:
                print()
                continue

            if not line.strip():
                continue

            if self._handle_line(line):
                return 0

    def _greet(self) -> None:
        ui.dim(
            f"bambino {__version__} -- tier {self.state.tier} ({self.state.name}): "
            f"{tiers.blurb_for(self.state.tier)}. Type 'bambino help' for more."
        )

    def _preload(self) -> None:
        """Load the model once, now, so the first question is not the slow one."""
        if not self.runtime.available:
            ui.dim("bambino: the helper model is not installed yet; running as a plain terminal.")
            return
        try:
            self.runtime.load()
        except ModelUnavailable as exc:
            ui.dim(f"bambino: {exc}")

    # --- the weekly look around -----------------------------------------------

    def _health_on_open(self) -> None:
        """Say what last week's check found, then start this week's if it is due.

        In that order, and never the other way round: the check runs in its own
        short-lived process and its findings are read by the *next* terminal, so
        nothing here waits on anything and nothing interrupts the user.
        """
        if not self.state.health_checks:
            return

        for message in health.take_report():
            ui.note(message)

        data = health.load()
        if health.is_due(data, self._health_interval()):
            health.claim(data)
            health.start_background_run()

    def _health_interval(self) -> int:
        days = self.settings.int("health_check_days", 7)
        return days if days > 0 else 7

    def health(self, word: str = "") -> None:
        word = word.strip().lower()

        if word in ("on", "off"):
            self.state.set_health_checks(word == "on")
            if word == "on":
                ui.note(f"I will look around once every {self._health_interval()} days "
                        f"and mention anything worth knowing.")
            else:
                ui.note("I will stop looking around. Nothing else changes.")
            return

        if word == "now":
            ui.dim("  looking...")
            findings = health.run_and_record()
            health.take_report()  # shown here, so do not show them again later
            if not findings:
                # Deliberately not "everything is up to date": a check that
                # could not run also finds nothing, and Bambino does not give
                # all-clears it has not earned.
                ui.note("nothing worth mentioning.")
                return
            for finding in findings:
                ui.note(finding.message)
            return

        if word:
            ui.warn(f"I do not know 'bambino health {word}'. "
                    f"Try 'bambino health' with on, off or now.")
            return

        for line in health.describe(health.load(), bool(self.state.health_checks),
                                    self._health_interval()):
            ui.say(line)

    # --- routing --------------------------------------------------------------

    def _handle_line(self, line: str) -> bool:
        """Deal with one line. Returns True when the session should end."""
        text = line.strip()
        # State is re-read every time, so `tier 2` in another terminal applies here.
        self.state = State.load()

        if text in ("exit", "quit", "logout"):
            return True

        if self._handle_builtin(text):
            return False

        ai_prefix = self.settings.get("ai_prefix", "?")
        shell_prefix = self.settings.get("shell_prefix", "!")

        if ai_prefix and text.startswith(ai_prefix):
            self._ask(text[len(ai_prefix):].strip())
            return False

        if shell_prefix and text.startswith(shell_prefix):
            self.engine.handle_typed_command(text[len(shell_prefix):].strip())
            return False

        if _looks_like_a_command(text):
            self.engine.handle_typed_command(text)
        else:
            self._ask(text)
        return False

    def _ask(self, text: str) -> None:
        if not text:
            return
        if self.state.paused:
            ui.warn("I am paused to save memory. Type 'bambino resume' to wake me up.")
            return
        self.engine.handle_request(text, self.state.tier)

    # --- Bambino's own words --------------------------------------------------

    def _handle_builtin(self, text: str) -> bool:
        words = text.split()
        first = words[0].lower()

        if first == "tier":
            self.switch_tier(words[1] if len(words) > 1 else "")
            return True

        # `bambino`, `preteen`, `adult` on their own are tier switches;
        # `bambino <something>` is a sub-command.
        if first in ("bambino", "preteen", "adult", "baby"):
            if len(words) == 1:
                self.switch_tier(first)
                return True
            if first == "bambino":
                return self._subcommand(words[1].lower(), words[2:])

        if first == "help" and len(words) == 1:
            ui.say(HELP)
            return True

        return False

    def _subcommand(self, name: str, args: list) -> bool:
        if name == "pause":
            self.pause()
        elif name == "resume":
            self.resume()
        elif name == "status":
            self.status()
        elif name == "help":
            ui.say(HELP)
        elif name == "setup":
            self.state = firstrun.run(self.state)
        elif name == "check":
            self.check(" ".join(args))
        elif name == "health":
            self.health(args[0] if args else "")
        elif name in ("tier", "1", "2", "3"):
            self.switch_tier(args[0] if name == "tier" and args else name)
        elif name == "version":
            ui.say(f"bambino {__version__}")
        else:
            ui.warn(f"I do not know 'bambino {name}'. Try 'bambino help'.")
        return True

    def switch_tier(self, word: str) -> None:
        tier = parse_tier(word)
        if tier is None:
            ui.warn("tiers are 1 (bambino), 2 (preteen) and 3 (adult). Try 'tier 2'.")
            return
        self.state.set_tier(tier)
        ui.note(f"tier {tier} ({self.state.name}): {tiers.blurb_for(tier)}.")

    # --- sub-commands ---------------------------------------------------------

    def pause(self) -> None:
        self.runtime.unload()
        self.state.set_paused(True)
        ui.note("paused. The helper is out of memory; your terminal works as normal.")

    def resume(self) -> None:
        self.state.set_paused(False)
        ui.note("waking up...")
        try:
            self.runtime.load()
            ui.note("ready.")
        except ModelUnavailable as exc:
            ui.warn(str(exc))

    def status(self) -> None:
        ui.say(f"  tier      {self.state.tier} ({self.state.name}) -- "
               f"{tiers.blurb_for(self.state.tier)}")
        ui.say(f"  helper    {'paused' if self.state.paused else 'ready'}"
               f"{' (loaded)' if self.runtime.loaded else ' (not loaded)'}")
        ui.say(f"  model     {self.settings.get('model_name')}")
        ui.say(f"  rules     {self.checker.rules.source}")
        ui.say(f"  checks    "
               f"{f'every {self._health_interval()} days' if self.state.health_checks else 'off'}"
               f" ('bambino health' for what they found)")
        ui.say(f"  privacy   offline only; nothing is sent anywhere")

    def check(self, command: str) -> None:
        """Ask the safety layer what it would do, without running anything."""
        command = command.strip().strip('"').strip("'")
        if not command:
            ui.warn('give me a command to check, like: bambino check "rm -rf /"')
            return
        verdict = self.checker.check(command)
        wording = {
            Decision.ALLOW: "runs on its own in tier 1",
            Decision.CONFIRM: "always asks you first, in every tier",
            Decision.SHOW: "is shown to you to confirm, in every tier",
            Decision.BLOCK: "is blocked, in every tier, with no way to override",
        }[verdict.decision]
        ui.say(f"  {command}")
        ui.say(f"  -> {wording}")
        ui.say(f"     because {verdict.reason}  [rule: {verdict.rule_id}]")


def _read_system_prompt() -> str:
    path = config.system_prompt_file()
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return "You are Bambino, a friendly offline Linux assistant."


def _looks_like_a_command(text: str, is_program=None) -> bool:
    """Is this a shell command, or a sentence?

    Mostly it is enough to ask whether the first word is a program that exists
    on this machine. The catch is that plenty of ordinary English words are
    also programs on Linux -- `install`, `find`, `test`, `time`, `free`, `who`
    -- so "install a video player" would be read as a command to `install`.

    So once the first word is known to be a program, a few tie-breakers run:
    flags, paths and shell operators mean a command; the little words that only
    ever turn up in sentences mean a sentence.

    `!` and `?` exist for the times this still guesses wrong.
    """
    is_program = is_program or shutil.which
    words = text.split()
    first = words[0]

    if first.startswith(("/", "./", "../", "~")):
        return True
    if any(char in first for char in "=$'\""):
        return True

    # Shell built-ins count as programs here rather than as a certainty: `test`
    # and `let` are built-ins, and also words people start sentences with.
    if not (first in SHELL_BUILTINS or is_program(first)):
        return False

    if len(words) == 1:
        return True
    if any(char in text for char in "|;&<>*"):
        return True
    for word in words[1:]:
        if word.startswith("-") or "/" in word:
            return True
    if any(word.lower().strip(",.?!") in SENTENCE_WORDS for word in words):
        return False
    return len(words) < 5


# --- entry point -------------------------------------------------------------

def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # The weekly check, running as its own short-lived process. Handled before
    # anything else is built because it needs none of it -- no model, no rules,
    # no terminal -- and because it must never be able to print anything.
    if argv and argv[0] == "_health-run":
        health.run_and_record()
        return 0

    try:
        app = App()
    except FileNotFoundError as exc:
        # Missing safety rules. Bambino does not run without them.
        print(f"bambino: {exc}", file=sys.stderr)
        return 2

    if not argv:
        try:
            return app.run_session()
        except KeyboardInterrupt:
            print()
            return 130

    command = argv[0].lower()

    if command in ("help", "-h", "--help"):
        ui.say(HELP)
        return 0
    if command in ("version", "-v", "--version"):
        ui.say(f"bambino {__version__}")
        return 0
    if command == "setup":
        firstrun.run(app.state)
        return 0
    if command == "pause":
        app.state.set_paused(True)
        ui.note("paused. The helper will not load in new terminals until you resume.")
        return 0
    if command == "resume":
        app.state.set_paused(False)
        ui.note("resumed. The helper loads again in new terminals.")
        return 0
    if command == "status":
        app.status()
        return 0
    if command == "check":
        app.check(" ".join(argv[1:]))
        return 0
    if command == "health":
        app.health(argv[1] if len(argv) > 1 else "")
        return 0
    if command == "tier":
        app.switch_tier(argv[1] if len(argv) > 1 else "")
        return 0
    if command in ("bambino", "preteen", "adult"):
        app.switch_tier(command)
        return 0

    ui.warn(f"I do not know 'bambino {command}'. Try 'bambino help'.")
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
