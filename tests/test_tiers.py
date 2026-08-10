"""Tests for the tier system and for reading the model's replies.

These cover the two other places where being wrong would matter: the state that
decides which tier is active, and the parser that decides whether a reply from
the model contains a command at all.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bambino import proposal, tiers  # noqa: E402
from bambino.state import State, parse_tier  # noqa: E402


class TierSwitching(unittest.TestCase):
    def test_every_name_for_every_tier(self):
        for word in ("1", "bambino", "baby"):
            self.assertEqual(parse_tier(word), 1)
        for word in ("2", "preteen"):
            self.assertEqual(parse_tier(word), 2)
        for word in ("3", "adult"):
            self.assertEqual(parse_tier(word), 3)
        self.assertIsNone(parse_tier("teenager"))

    def test_case_and_spacing_do_not_matter(self):
        self.assertEqual(parse_tier("  Adult "), 3)
        self.assertEqual(parse_tier("PRETEEN"), 2)

    def test_only_tier_one_runs_things_by_itself(self):
        self.assertTrue(tiers.auto_executes(1))
        self.assertFalse(tiers.auto_executes(2))
        self.assertFalse(tiers.auto_executes(3))

    def test_tier_three_withholds_the_command(self):
        self.assertTrue(tiers.gives_commands(1))
        self.assertTrue(tiers.gives_commands(2))
        self.assertFalse(tiers.gives_commands(3))

    def test_each_tier_tells_the_model_something_different(self):
        instructions = {tiers.instructions_for(t) for t in (1, 2, 3)}
        self.assertEqual(len(instructions), 3)


class StateSurvivesRestarts(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "state.json"

    def tearDown(self):
        self._dir.cleanup()

    def test_switching_tier_is_remembered(self):
        state = State()
        state.tier = 2
        state.save(self.path)
        self.assertEqual(State.load(self.path).tier, 2)

    def test_pause_is_remembered(self):
        state = State(tier=3, paused=True, setup_done=True)
        state.save(self.path)
        reloaded = State.load(self.path)
        self.assertTrue(reloaded.paused)
        self.assertTrue(reloaded.setup_done)
        self.assertEqual(reloaded.tier, 3)

    def test_a_missing_or_broken_file_falls_back_to_tier_one(self):
        self.assertEqual(State.load(self.path).tier, 1)
        self.path.write_text("this is not json", encoding="utf-8")
        self.assertEqual(State.load(self.path).tier, 1)
        self.assertFalse(State.load(self.path).setup_done)

    def test_nonsense_tiers_are_refused(self):
        with self.assertRaises(ValueError):
            State().set_tier(9)


class ReadingTheModelsReply(unittest.TestCase):
    def test_a_well_formed_proposal(self):
        parsed = proposal.parse(
            "ACTION: run\nCOMMAND: sudo apt install -y vlc\nWHY: Installs VLC."
        )
        self.assertEqual(parsed.action, proposal.RUN)
        self.assertEqual(parsed.command, "sudo apt install -y vlc")
        self.assertEqual(parsed.why, "Installs VLC.")

    def test_code_fences_and_prompts_are_stripped(self):
        parsed = proposal.parse("ACTION: show\n```\nCOMMAND: `$ df -h`\n```\nWHY: Disk space.")
        self.assertEqual(parsed.command, "df -h")

    def test_a_hint_carries_no_command(self):
        parsed = proposal.parse("ACTION: hint\nHINT: Look at the df command.")
        self.assertEqual(parsed.action, proposal.HINT)
        self.assertFalse(parsed.has_command)

    def test_prose_never_becomes_a_command(self):
        parsed = proposal.parse("Sure! I have installed VLC for you already.")
        self.assertEqual(parsed.action, proposal.ANSWER)
        self.assertEqual(parsed.command, "")
        self.assertFalse(parsed.has_command)

    def test_an_action_with_no_command_is_downgraded_to_an_answer(self):
        parsed = proposal.parse("ACTION: run\nWHY: I would install something.")
        self.assertEqual(parsed.action, proposal.ANSWER)

    def test_an_unknown_action_never_runs_by_itself(self):
        parsed = proposal.parse("ACTION: execute-now\nCOMMAND: rm -rf /\nWHY: no")
        self.assertEqual(parsed.action, proposal.SHOW)

    def test_a_multi_line_command_is_dropped(self):
        parsed = proposal.parse("ACTION: run\nCOMMAND: line one\nCOMMAND: line two")
        self.assertEqual(parsed.command, "line two")

    def test_empty_input(self):
        parsed = proposal.parse("")
        self.assertEqual(parsed.action, proposal.ANSWER)
        self.assertFalse(parsed.has_command)


if __name__ == "__main__":
    unittest.main()
