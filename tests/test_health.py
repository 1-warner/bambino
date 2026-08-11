"""Tests for the weekly look around.

Two things are being pinned down here.

The first is ordinary: parsing, arithmetic and a file that must survive being
corrupted. The second matters more -- the health check runs commands, and
Bambino's whole argument is that everything it runs has been past the safety
checker. These commands come from neither the model nor the user, so they never
reach the checker at runtime; test_every_health_command_is_allowed is what stops
that being a loophole. Add something heavier to health.COMMANDS and it fails.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bambino import health  # noqa: E402
from bambino.safety.checker import Checker, Decision  # noqa: E402
from bambino.safety.rules import load_rules  # noqa: E402

RULES_FILE = Path(__file__).resolve().parent.parent / "config" / "safety_rules.conf"
HOME = "/home/student"

DAY = 86400.0

# Real `apt-get upgrade -s` output, trimmed. The bracketed part at the end of an
# Inst line is what says whether an update is a security one.
APT_OUTPUT = """NOTE: This is only a simulation!
      apt-get needs root privileges for real execution.
Reading package lists...
Building dependency tree...
Inst libc6 [2.35-0ubuntu3.1] (2.35-0ubuntu3.4 Ubuntu:22.04/jammy-security [amd64])
Inst firefox [115.0] (116.0 Ubuntu:22.04/jammy-updates [amd64])
Inst tzdata [2023c] (2023d Ubuntu:22.04/jammy-security [all])
Conf libc6 (2.35-0ubuntu3.4 Ubuntu:22.04/jammy-security [amd64])
"""


class CheckingForUpdates(unittest.TestCase):
    def parse(self, output: str):
        with mock.patch("bambino.health._run", return_value=output):
            return health.check_updates()

    def test_counts_the_updates_and_the_security_ones(self):
        finding = self.parse(APT_OUTPUT)
        self.assertEqual(finding.kind, "updates")
        self.assertIn("3 updates are waiting", finding.message)
        self.assertIn("2 of them security ones", finding.message)

    def test_says_nothing_when_nothing_is_waiting(self):
        self.assertIsNone(self.parse("Reading package lists...\nDone\n"))

    def test_one_update_reads_as_one_update(self):
        finding = self.parse(
            "Inst firefox [115.0] (116.0 Ubuntu:22.04/jammy-updates [amd64])\n"
        )
        self.assertIn("1 update is waiting", finding.message)
        self.assertNotIn("security", finding.message)

    def test_a_package_named_security_is_not_counted_as_one(self):
        """Only the archive at the end of the line decides this."""
        finding = self.parse(
            "Inst libapache2-mod-security2 [2.9] (2.9.1 Debian:12/stable [amd64])\n"
        )
        self.assertNotIn("security one", finding.message)

    def test_debian_security_archives_are_recognised(self):
        finding = self.parse(
            "Inst libc6 [2.36-9] (2.36-9+deb12u3 Debian-Security:12/stable [amd64])\n"
        )
        self.assertIn("1 of them a security one", finding.message)

    def test_apt_failing_is_not_a_finding(self):
        with mock.patch("bambino.health._run", return_value=None):
            self.assertIsNone(health.check_updates())

    def test_nonsense_output_is_not_a_finding(self):
        self.assertIsNone(self.parse("\x00 not apt output at all \n\n"))


class CheckingTheScanner(unittest.TestCase):
    """The scanner checks read the filesystem, so every path here is faked."""

    def check(self, *, installed=True, definitions=None, last_scan=None, now=1_000_000.0):
        which = (lambda name: "/usr/bin/clamscan") if installed else (lambda name: None)
        with mock.patch("bambino.health.shutil.which", side_effect=which), \
                mock.patch("bambino.health._definitions_updated_at",
                           return_value=definitions):
            return health.check_scanner(last_scan, now=now)

    def test_silent_when_there_is_no_scanner_installed(self):
        """Bambino does not nag people into installing antivirus they may not need."""
        self.assertIsNone(self.check(installed=False, definitions=None))

    def test_missing_definitions_are_worth_saying(self):
        finding = self.check(definitions=None)
        self.assertEqual(finding.kind, "definitions")
        self.assertIn("no virus definitions", finding.message)

    def test_definitions_are_stale_at_exactly_seven_days(self):
        now = 1_000_000.0
        finding = self.check(definitions=now - 7 * DAY, now=now)
        self.assertEqual(finding.kind, "definitions")
        self.assertIn("7 days old", finding.message)

    def test_definitions_are_fine_just_under_seven_days(self):
        now = 1_000_000.0
        fresh = now - (7 * DAY - 60)
        self.assertIsNone(self.check(definitions=fresh, last_scan=now, now=now))

    def test_a_scan_that_has_never_run_is_worth_saying(self):
        now = 1_000_000.0
        finding = self.check(definitions=now, last_scan=None, now=now)
        self.assertEqual(finding.kind, "scan")
        self.assertIn("not been run yet", finding.message)

    def test_an_old_scan_is_worth_saying(self):
        now = 1_000_000.0
        finding = self.check(definitions=now, last_scan=now - 40 * DAY, now=now)
        self.assertEqual(finding.kind, "scan")
        self.assertIn("40 days ago", finding.message)

    def test_a_recent_scan_says_nothing(self):
        now = 1_000_000.0
        self.assertIsNone(self.check(definitions=now, last_scan=now - 2 * DAY, now=now))

    def test_stale_definitions_are_mentioned_before_an_old_scan(self):
        """One thing at a time, and the fixable one first."""
        now = 1_000_000.0
        finding = self.check(definitions=now - 30 * DAY, last_scan=now - 90 * DAY, now=now)
        self.assertEqual(finding.kind, "definitions")


class Scheduling(unittest.TestCase):
    def test_never_having_run_is_due(self):
        self.assertTrue(health.is_due({"last_run": None}, 7, now=1_000_000.0))

    def test_not_due_before_the_week_is_up(self):
        now = 1_000_000.0
        self.assertFalse(health.is_due({"last_run": now - 6 * DAY}, 7, now=now))

    def test_due_on_the_seventh_day(self):
        now = 1_000_000.0
        self.assertTrue(health.is_due({"last_run": now - 7 * DAY}, 7, now=now))

    def test_a_clock_that_moved_backwards_does_not_stall_it_forever(self):
        now = 1_000_000.0
        self.assertTrue(health.is_due({"last_run": now + 400 * DAY}, 7, now=now))

    def test_the_interval_is_configurable(self):
        now = 1_000_000.0
        self.assertTrue(health.is_due({"last_run": now - 2 * DAY}, 1, now=now))
        self.assertFalse(health.is_due({"last_run": now - 2 * DAY}, 30, now=now))


class TheHealthFile(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "health.json"

    def test_a_missing_file_reads_as_nothing_known(self):
        data = health.load(self.path)
        self.assertIsNone(data["last_run"])
        self.assertEqual(data["findings"], [])

    def test_a_corrupt_file_reads_as_nothing_known_rather_than_crashing(self):
        self.path.write_text("{ this is not json", encoding="utf-8")
        self.assertEqual(health.load(self.path)["findings"], [])

    def test_a_file_of_the_wrong_shape_reads_as_nothing_known(self):
        self.path.write_text('["a list, not an object"]', encoding="utf-8")
        self.assertEqual(health.load(self.path)["findings"], [])

    def test_rubbish_in_the_fields_does_not_crash_it(self):
        self.path.write_text(
            json.dumps({"last_run": "soon", "findings": ["not a dict", {}]}),
            encoding="utf-8",
        )
        data = health.load(self.path)
        self.assertIsNone(data["last_run"])
        self.assertEqual(data["findings"], [])

    def test_findings_are_written_and_read_back(self):
        health.record([health.Finding("updates", "3 updates are waiting.")], path=self.path)
        self.assertEqual(health.load(self.path)["findings"][0]["kind"], "updates")

    def test_findings_are_reported_once_and_then_not_again(self):
        health.record([health.Finding("updates", "3 updates are waiting.")], path=self.path)
        self.assertEqual(health.take_report(self.path), ["3 updates are waiting."])
        self.assertEqual(health.take_report(self.path), [])

    def test_at_most_two_findings_are_mentioned_at_a_time(self):
        health.record(
            [health.Finding("a", "one."), health.Finding("b", "two."),
             health.Finding("c", "three.")],
            path=self.path,
        )
        self.assertEqual(len(health.take_report(self.path)), health.MAX_REPORTED)

    def test_finishing_a_check_stamps_when_it_finished(self):
        health.record([], now=1_000_000.0, path=self.path)
        self.assertEqual(health.load(self.path)["last_run"], 1_000_000.0)

    def test_a_quiet_check_leaves_nothing_to_report(self):
        health.record([], now=1_000_000.0, path=self.path)
        self.assertTrue(health.load(self.path)["reported"])
        self.assertEqual(health.take_report(self.path), [])

    def test_claiming_the_slot_survives_a_reread(self):
        """Two terminals opening together must not both start a check."""
        data = health.load(self.path)
        health.claim(data, now=1_000_000.0, path=self.path)
        self.assertFalse(health.is_due(health.load(self.path), 7, now=1_000_000.0))

    def test_a_scan_is_remembered_as_one_date(self):
        health.note_scan(when=1_000_000.0, path=self.path)
        stored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(stored["last_scan"], 1_000_000.0)
        self.assertNotIn("history", stored)

    def test_an_unwritable_location_is_survivable(self):
        """A health check is a nicety. It never gets to break the terminal."""
        health.save({"last_run": 1.0}, Path(self.directory.name) / "no" / "such" / "dir" / "h.json")

    def test_nothing_about_the_user_is_written_down(self):
        health.record([health.Finding("updates", "3 updates are waiting.")], path=self.path)
        health.note_scan(when=1_000_000.0, path=self.path)
        stored = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(
            set(stored), {"last_run", "last_scan", "reported", "findings"}
        )


class TheSafetyLine(unittest.TestCase):
    """The health check does not get a private route past the checker."""

    def test_every_health_command_is_allowed(self):
        checker = Checker(rules=load_rules(RULES_FILE), home=HOME, cwd=HOME)
        for command in health.COMMANDS:
            text = " ".join(command)
            with self.subTest(command=text):
                verdict = checker.check(text)
                self.assertEqual(
                    verdict.decision,
                    Decision.ALLOW,
                    f"{text} is not on the Tier 1 allowlist ({verdict.reason})",
                )

    def test_no_health_command_asks_for_root(self):
        for command in health.COMMANDS:
            self.assertNotIn("sudo", command)

    def test_the_update_check_only_simulates(self):
        self.assertIn("-s", health.UPDATE_CHECK)

    def test_commands_are_argument_lists_not_strings(self):
        """Nothing is ever handed to a shell, so there is nothing to inject into."""
        for command in health.COMMANDS:
            self.assertIsInstance(command, tuple)
            self.assertTrue(all(isinstance(word, str) for word in command))


class TheBackgroundRun(unittest.TestCase):
    def test_the_child_starts_somewhere_it_can_import_bambino_from(self):
        """It failed silently once, from $HOME, when run out of a clone."""
        from bambino import config

        self.assertTrue((Path(config.REPO_ROOT) / "bambino" / "__init__.py").is_file())

    def test_the_child_is_told_to_say_nothing(self):
        captured = {}

        class FakePopen:
            def __init__(self, argv, **kwargs):
                captured["argv"] = argv
                captured["kwargs"] = kwargs

        with mock.patch("bambino.health.subprocess.Popen", FakePopen):
            self.assertTrue(health.start_background_run())

        self.assertEqual(captured["argv"][1:], ["-m", "bambino", "_health-run"])
        for stream in ("stdout", "stderr"):
            self.assertIsNotNone(captured["kwargs"][stream])
        self.assertTrue(captured["kwargs"]["start_new_session"])

    def test_a_machine_that_will_not_spawn_is_survivable(self):
        with mock.patch("bambino.health.subprocess.Popen", side_effect=OSError("nope")):
            self.assertFalse(health.start_background_run())


class RunningTheChecks(unittest.TestCase):
    def test_findings_come_back_in_a_sensible_order(self):
        with mock.patch("bambino.health.check_updates",
                        return_value=health.Finding("updates", "u")), \
                mock.patch("bambino.health.check_scanner",
                           return_value=health.Finding("scan", "s")):
            kinds = [finding.kind for finding in health.run_checks()]
        self.assertEqual(kinds, ["updates", "scan"])

    def test_a_quiet_week_produces_nothing(self):
        with mock.patch("bambino.health.check_updates", return_value=None), \
                mock.patch("bambino.health.check_scanner", return_value=None):
            self.assertEqual(health.run_checks(), [])


class HowItReads(unittest.TestCase):
    def test_ago_wording(self):
        now = 1_000_000.0
        self.assertEqual(health._ago(None, now), "never")
        self.assertEqual(health._ago(now - 3600, now), "today")
        self.assertEqual(health._ago(now - 1 * DAY, now), "yesterday")
        self.assertEqual(health._ago(now - 9 * DAY, now), "9 days ago")

    def test_describe_says_whether_it_is_on(self):
        lines = " ".join(health.describe(health._blank(), enabled=False))
        self.assertIn("off", lines)
        self.assertIn("no network", lines)


if __name__ == "__main__":
    unittest.main()
