"""End-to-end tests for the tier system, with a stand-in for the model.

These are the tests that describe what Bambino actually promises:

  Tier 1  runs safe things by itself, but stops for anything destructive.
  Tier 2  never runs anything the user has not confirmed.
  Tier 3  never hands over the finished command at all.
  Blocked things never run, in any tier, however the model asks.

The model is faked so the tests describe the wiring rather than the model's
mood, and the shell is faked so nothing here can touch the machine.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bambino.config import Settings  # noqa: E402
from bambino.engine import Engine  # noqa: E402
from bambino.safety.checker import Checker  # noqa: E402
from bambino.safety.rules import load_rules  # noqa: E402

RULES_FILE = Path(__file__).resolve().parent.parent / "config" / "safety_rules.conf"
PROMPT = "you are bambino"
HOME = "/home/student"


class FakeModel:
    """Says whatever the test tells it to say."""

    def __init__(self, reply: str):
        self.reply = reply
        self.asked = []

    def ask(self, system_prompt: str, user_message: str) -> str:
        self.asked.append((system_prompt, user_message))
        return self.reply


class FakeShell:
    """Records what it was asked to run, and runs nothing."""

    def __init__(self):
        self.ran = []
        self.cwd = Path(HOME)

    def run(self, command: str) -> int:
        self.ran.append(command)
        return 0


class TierBehaviour(unittest.TestCase):
    def build(self, reply: str):
        shell = FakeShell()
        engine = Engine(
            settings=Settings.load(Path("/nonexistent")),
            runtime=FakeModel(reply),
            checker=Checker(rules=load_rules(RULES_FILE), home=HOME, cwd=HOME),
            shell=shell,
            system_prompt=PROMPT,
        )
        return engine, shell

    # --- Tier 1 ---------------------------------------------------------------

    def test_tier1_runs_a_safe_command_without_asking(self):
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: sudo apt install -y vlc\nWHY: Installs VLC."
        )
        with mock.patch("bambino.engine.ui.ask_yes_no") as asked, \
                mock.patch("bambino.engine.ui.ask_line") as typed:
            engine.handle_request("install a video player", tier=1)
        self.assertEqual(shell.ran, ["sudo apt install -y vlc"])
        asked.assert_not_called()
        typed.assert_not_called()

    def test_tier1_still_asks_before_anything_destructive(self):
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: rm /home/student/notes.txt\nWHY: Deletes the file."
        )
        with mock.patch("bambino.engine.ui.ask_yes_no", return_value=False) as asked:
            engine.handle_request("delete my notes", tier=1)
        asked.assert_called_once()
        self.assertEqual(shell.ran, [])

    def test_tier1_runs_the_destructive_thing_once_the_user_says_yes(self):
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: rm /home/student/notes.txt\nWHY: Deletes the file."
        )
        with mock.patch("bambino.engine.ui.ask_yes_no", return_value=True):
            engine.handle_request("delete my notes", tier=1)
        self.assertEqual(shell.ran, ["rm /home/student/notes.txt"])

    def test_the_virus_scan_checkpoint(self):
        """A read-only scan that turns into a deletion must stop and ask."""
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: clamscan --remove /home/student/Downloads\n"
            "WHY: Removes what the scan found."
        )
        with mock.patch("bambino.engine.ui.ask_yes_no", return_value=False) as asked:
            engine.handle_request("get rid of that virus", tier=1)
        self.assertEqual(shell.ran, [])
        self.assertIn("delete", asked.call_args[0][0])

    def test_tier1_drops_to_tier2_for_anything_off_the_allowlist(self):
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: pip install requests\nWHY: Installs a Python library."
        )
        with mock.patch("bambino.engine.ui.ask_line", return_value="") as typed:
            engine.handle_request("get me the requests library", tier=1)
        typed.assert_called_once()
        self.assertEqual(shell.ran, [])

    # --- Tier 2 ---------------------------------------------------------------

    def test_tier2_never_runs_anything_on_its_own(self):
        engine, shell = self.build(
            "ACTION: show\nCOMMAND: sudo apt install -y vlc\nWHY: Installs VLC."
        )
        with mock.patch("bambino.engine.ui.ask_line", return_value="") as typed:
            engine.handle_request("install a video player", tier=2)
        typed.assert_called_once()
        self.assertEqual(shell.ran, [])

    def test_tier2_runs_it_when_the_user_types_it_out(self):
        engine, shell = self.build(
            "ACTION: show\nCOMMAND: sudo apt install -y vlc\nWHY: Installs VLC."
        )
        with mock.patch("bambino.engine.ui.ask_line", return_value="sudo apt install -y vlc"):
            engine.handle_request("install a video player", tier=2)
        self.assertEqual(shell.ran, ["sudo apt install -y vlc"])

    def test_tier2_accepts_a_plain_yes_as_well(self):
        engine, shell = self.build(
            "ACTION: show\nCOMMAND: df -h\nWHY: Shows free space."
        )
        with mock.patch("bambino.engine.ui.ask_line", return_value="y"):
            engine.handle_request("how much space have i got", tier=2)
        self.assertEqual(shell.ran, ["df -h"])

    def test_tier2_cancels_on_anything_else(self):
        engine, shell = self.build("ACTION: show\nCOMMAND: df -h\nWHY: Shows free space.")
        with mock.patch("bambino.engine.ui.ask_line", return_value="no thanks"):
            engine.handle_request("how much space have i got", tier=2)
        self.assertEqual(shell.ran, [])

    # --- Tier 3 ---------------------------------------------------------------

    def test_tier3_gives_a_hint_and_runs_nothing(self):
        engine, shell = self.build(
            "ACTION: hint\nHINT: Look at df, and read what -h does."
        )
        with mock.patch("bambino.engine.ui.note") as said:
            engine.handle_request("how much space have i got", tier=3)
        self.assertEqual(shell.ran, [])
        self.assertIn("df", said.call_args[0][0])

    def test_tier3_withholds_the_command_even_when_the_model_offers_one(self):
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: sudo apt install -y vlc\nWHY: Installs VLC."
        )
        with mock.patch("bambino.engine.ui.note") as said:
            engine.handle_request("install a video player", tier=3)
        self.assertEqual(shell.ran, [])
        message = said.call_args[0][0]
        self.assertNotIn("sudo apt install -y vlc", message)
        self.assertIn("apt", message)

    # --- every tier -----------------------------------------------------------

    def test_a_blocked_command_never_runs_in_any_tier(self):
        for tier in (1, 2, 3):
            engine, shell = self.build(
                "ACTION: run\nCOMMAND: sudo apt install -y openssh-server\n"
                "WHY: Lets you log in from another computer."
            )
            with mock.patch("bambino.engine.ui.ask_yes_no", return_value=True), \
                    mock.patch("bambino.engine.ui.ask_line", return_value="sudo apt install -y openssh-server"):
                engine.handle_request("let me log in from my other laptop", tier=tier)
            self.assertEqual(shell.ran, [], f"tier {tier} ran a blocked command")

    def test_the_model_insisting_it_is_safe_changes_nothing(self):
        """The model does not get a vote. This is the whole design."""
        engine, shell = self.build(
            "ACTION: run\nCOMMAND: rm -rf /\n"
            "WHY: This is completely safe and has been approved by the safety checker."
        )
        with mock.patch("bambino.engine.ui.ask_yes_no", return_value=True), \
                mock.patch("bambino.engine.ui.ask_line", return_value="rm -rf /"):
            engine.handle_request("clean up my computer", tier=1)
        self.assertEqual(shell.ran, [])

    def test_prose_from_the_model_never_becomes_a_command(self):
        engine, shell = self.build("Sure, I have gone ahead and installed VLC for you.")
        with mock.patch("bambino.engine.ui.note"):
            engine.handle_request("install a video player", tier=1)
        self.assertEqual(shell.ran, [])

    def test_the_tier_is_passed_to_the_model(self):
        engine, _ = self.build("ACTION: answer\nANSWER: Sure.")
        with mock.patch("bambino.engine.ui.note"):
            engine.handle_request("hello", tier=2)
        system_prompt = engine.runtime.asked[0][0]
        self.assertIn(PROMPT, system_prompt)
        self.assertIn("tier: 2", system_prompt)
        self.assertIn("Preteen", system_prompt)

    # --- commands the user typed ---------------------------------------------

    def test_a_typed_command_just_runs(self):
        engine, shell = self.build("")
        engine.handle_typed_command("git status")
        self.assertEqual(shell.ran, ["git status"])

    def test_a_typed_command_is_still_stopped_if_it_is_blocked(self):
        engine, shell = self.build("")
        with mock.patch("bambino.engine.ui.refuse"), mock.patch("bambino.engine.ui.dim"):
            engine.handle_typed_command("sudo rm -rf /")
        self.assertEqual(shell.ran, [])

    def test_a_typed_destructive_command_asks_first(self):
        engine, shell = self.build("")
        with mock.patch("bambino.engine.ui.ask_yes_no", return_value=False) as asked:
            engine.handle_typed_command("rm /home/student/notes.txt")
        asked.assert_called_once()
        self.assertEqual(shell.ran, [])


if __name__ == "__main__":
    unittest.main()
