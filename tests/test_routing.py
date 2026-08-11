"""Tests for the one guess Bambino makes: command, or sentence?

Getting this wrong is not dangerous -- everything still goes through the safety
layer either way -- but getting it wrong is irritating, and Linux is full of
programs whose names are also ordinary English words.

The list of "programs that exist" is faked here so the answers do not depend on
what happens to be installed on the machine running the tests.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bambino.cli import _looks_like_a_command  # noqa: E402

# Real programs on a stock Debian, Mint or Ubuntu machine, including the ones
# whose names are also everyday words.
INSTALLED = {
    "ls", "cat", "grep", "find", "install", "test", "time", "free", "who",
    "make", "git", "df", "du", "ps", "apt", "sudo", "date", "file", "clear",
    "python3", "vlc", "sort", "head", "tail", "kill", "top", "man",
}


def is_command(text: str) -> bool:
    return _looks_like_a_command(text, is_program=lambda name: name in INSTALLED)


class CommandsGoToTheShell(unittest.TestCase):
    def test_plain_commands(self):
        for text in ["ls", "clear", "df -h", "ls -la", "git status", "make",
                     "ps aux", "sudo apt update", "python3 script.py"]:
            self.assertTrue(is_command(text), text)

    def test_paths_and_builtins(self):
        for text in ["./configure", "/usr/bin/vlc", "~/scripts/run.sh",
                     "cd Documents", "export EDITOR=nano", "source ~/.bashrc"]:
            self.assertTrue(is_command(text), text)

    def test_pipes_and_redirection(self):
        for text in ["ps aux | grep it", "ls > listing.txt", "cat *.txt"]:
            self.assertTrue(is_command(text), text)

    def test_words_that_are_also_programs(self):
        """`find . -name x` is a command even though `find` starts sentences."""
        for text in ["find . -name '*.log'", "time make", "free -h",
                     "test -f notes.txt", "file report.pdf"]:
            self.assertTrue(is_command(text), text)


class SentencesGoToTheHelper(unittest.TestCase):
    def test_plain_requests(self):
        for text in ["how much space is left on my disk",
                     "why is my laptop so slow",
                     "scan my downloads folder for viruses",
                     "what does chmod mean"]:
            self.assertFalse(is_command(text), text)

    def test_sentences_that_start_with_a_program_name(self):
        """The bug that made this function more than one line."""
        for text in ["install a video player",
                     "find my photos folder",
                     "free up some space",
                     "make it stop beeping",
                     "kill the program that is frozen",
                     "test if my internet is working"]:
            self.assertFalse(is_command(text), text)

    def test_long_requests_without_obvious_english(self):
        self.assertFalse(is_command("install vlc media player audio codecs pack"))

    def test_typos_reach_the_helper_rather_than_a_wall(self):
        self.assertFalse(is_command("sl -l"))
        self.assertFalse(is_command("intsall vlc"))


if __name__ == "__main__":
    unittest.main()
