"""The weekly look around: notice things, say them quietly, change nothing.

Once a week Bambino checks two things that a beginner would not think to check
and would not know how to check:

  * are software updates waiting?
  * if there is a virus scanner installed, is it in a fit state?

Three rules govern everything in this file, and they are worth stating plainly
because they are what keep the promises made in the README:

  1. **Nothing here uses the network.** The update count is read from the
     package lists already sitting on the disk -- the same ones `apt` itself
     reads. Mint, Ubuntu and Debian all refresh those on their own daily
     timers. Bambino does not refresh them, does not ask apt to, and makes no
     connection of any kind. `apt-get upgrade -s` is a simulation: it decides
     nothing, downloads nothing and installs nothing.

  2. **Nothing here fixes anything.** A finding is a sentence shown to the
     user. Acting on it means asking Bambino for it in the ordinary way, which
     means going through the safety checker like every other command.

  3. **Nothing here is built from user or model input.** The commands are the
     constants below, run as argument lists with no shell involved, so there
     is no string for anything to be injected into. They are all on the Tier 1
     allowlist anyway, and a test in tests/test_health.py holds them to that.

There is no daemon and no timer. The check runs as a one-off process that
lives for about a second, started by whichever terminal notices that a week
has gone by, and its findings are read by the *next* terminal to open. That is
what makes it passive: nothing ever interrupts what you are doing to tell you.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import config

# --- what gets checked -------------------------------------------------------

# A simulated upgrade. Reads the package lists on disk; no network, no sudo, no
# lock taken, nothing changed. The subcommand comes before the flag so that the
# safety checker -- which reads the first argument as the subcommand -- sees
# `apt-get upgrade` and recognises it.
UPDATE_CHECK = ("apt-get", "upgrade", "-s")

# Every command this module will ever run. The test that walks this list past
# the safety checker is the thing stopping it growing something heavier later.
COMMANDS = (UPDATE_CHECK,)

# Where ClamAV keeps its virus definitions. `.cvd` is a full download, `.cld`
# an incrementally patched one; whichever is newer is the one in use.
CLAMAV_DEFINITIONS = ("/var/lib/clamav/daily.cvd", "/var/lib/clamav/daily.cld")

DEFINITIONS_STALE_DAYS = 7
SCAN_OVERDUE_DAYS = 30

DAY = 86400.0

# At most this many findings are mentioned at once. Two lines is a note; five
# is a lecture, and a lecture every Monday is how people learn to ignore things.
MAX_REPORTED = 2


@dataclass(frozen=True)
class Finding:
    """One thing worth mentioning, already written the way the user will read it."""

    kind: str
    message: str

    def as_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message}


# --- the checks --------------------------------------------------------------


def check_updates() -> Finding | None:
    """How many updates are waiting, according to the lists already on disk."""
    output = _run(UPDATE_CHECK)
    if output is None:
        return None

    waiting = 0
    security = 0
    for line in output.splitlines():
        if not line.startswith("Inst "):
            continue
        waiting += 1
        if _is_security_upgrade(line):
            security += 1

    if waiting == 0:
        return None

    if waiting == 1:
        sentence = "1 update is waiting"
    else:
        sentence = f"{waiting} updates are waiting"
    if security == 1:
        sentence += ", 1 of them a security one"
    elif security > 1:
        sentence += f", {security} of them security ones"

    return Finding(
        "updates",
        f"{sentence}. Say 'update everything' when you have a moment.",
    )


def check_scanner(last_scan: float | None, now: float | None = None) -> Finding | None:
    """The state of the virus scanner -- but only if there is one.

    Deliberately silent when ClamAV is not installed. Most Linux machines do
    not need a virus scanner, and a weekly nag to install software the user has
    not asked for is exactly the kind of thing Bambino is supposed not to be.
    """
    now = time.time() if now is None else now

    if shutil.which("clamscan") is None and shutil.which("clamdscan") is None:
        return None

    updated = _definitions_updated_at()
    if updated is None:
        return Finding(
            "definitions",
            "your virus scanner has no virus definitions yet. "
            "Say 'update the virus definitions' to fetch them.",
        )

    age_days = int((now - updated) // DAY)
    if age_days >= DEFINITIONS_STALE_DAYS:
        return Finding(
            "definitions",
            f"your virus scanner's definitions are {age_days} days old. "
            "Say 'update the virus definitions' to refresh them.",
        )

    if last_scan is None:
        return Finding(
            "scan",
            "your virus scanner has not been run yet. "
            "Say 'scan my home folder' when you like -- it takes a while.",
        )

    since_days = int((now - last_scan) // DAY)
    if since_days >= SCAN_OVERDUE_DAYS:
        return Finding(
            "scan",
            f"the last virus scan was {since_days} days ago. "
            "Say 'scan my home folder' when you like -- it takes a while.",
        )

    return None


def run_checks(last_scan: float | None = None, now: float | None = None) -> list:
    """Every check, in the order they would be mentioned."""
    findings = []
    for finding in (check_updates(), check_scanner(last_scan, now)):
        if finding is not None:
            findings.append(finding)
    return findings


# --- the file ----------------------------------------------------------------
#
# Machine facts only: a date, a count, a scanner's state. Nothing about what
# the user typed, asked for or ran.


def health_file() -> Path:
    return config.data_dir() / "health.json"


def load(path: Path | None = None) -> dict:
    """Read the health file. Anything unreadable reads as 'nothing known yet'."""
    path = path or health_file()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _blank()
    if not isinstance(raw, dict):
        return _blank()

    data = _blank()
    data["last_run"] = _as_float(raw.get("last_run"))
    data["last_scan"] = _as_float(raw.get("last_scan"))
    data["reported"] = bool(raw.get("reported", True))
    data["findings"] = [
        {"kind": str(item.get("kind", "")), "message": str(item.get("message", ""))}
        for item in raw.get("findings", [])
        if isinstance(item, dict) and item.get("message")
    ]
    return data


def save(data: dict, path: Path | None = None) -> None:
    """Write the health file in one step, so a half-written one cannot be read."""
    path = path or health_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".new")
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        # A health check is a nicety. It never gets to break the terminal.
        pass


def _blank() -> dict:
    return {"last_run": None, "last_scan": None, "reported": True, "findings": []}


# --- scheduling --------------------------------------------------------------


def is_due(data: dict, interval_days: int = 7, now: float | None = None) -> bool:
    """Has it been long enough? Never having run counts as long enough."""
    now = time.time() if now is None else now
    last_run = data.get("last_run")
    if not last_run:
        return True
    if last_run > now:
        # The clock moved backwards. Better to check again than to wait years.
        return True
    return (now - last_run) >= interval_days * DAY


def claim(data: dict, now: float | None = None, path: Path | None = None) -> dict:
    """Mark the check as started, before starting it.

    Two terminals opened at the same moment would otherwise both decide a week
    had passed and both spawn a check. Whoever gets here first takes the slot.
    """
    data["last_run"] = time.time() if now is None else now
    save(data, path)
    return data


def record(findings: list, now: float | None = None, path: Path | None = None) -> None:
    """Store what the check found, unread, for the next terminal to pick up.

    This is also what stamps `last_run`. The slot is claimed before the check
    starts so two terminals cannot both fire, but the time that matters
    afterwards is when the looking actually finished.
    """
    data = load(path)
    data["last_run"] = time.time() if now is None else now
    data["findings"] = [finding.as_dict() for finding in findings]
    data["reported"] = not findings
    save(data, path)


def take_report(path: Path | None = None) -> list:
    """The findings that have not been shown yet -- once, and then not again."""
    data = load(path)
    if data["reported"] or not data["findings"]:
        return []
    data["reported"] = True
    save(data, path)
    return [item["message"] for item in data["findings"][:MAX_REPORTED]]


def note_scan(when: float | None = None, path: Path | None = None) -> None:
    """Remember that a virus scan finished. One date; not a history."""
    data = load(path)
    data["last_scan"] = time.time() if when is None else when
    save(data, path)


# --- running the check in the background -------------------------------------


def start_background_run() -> bool:
    """Start the check as a detached one-off process and do not wait for it.

    Not a daemon: it does its reading, writes the file and exits, all inside a
    second or so. Nothing listens, nothing stays resident, and the terminal
    that started it is not slowed down or blocked by it.
    """
    try:
        with open(os.devnull, "r+b") as quiet:
            subprocess.Popen(
                [sys.executable, "-m", "bambino", "_health-run"],
                stdin=quiet,
                stdout=quiet,
                stderr=quiet,
                # Where the package itself lives: the repo root when Bambino is
                # being run straight out of a clone, site-packages when it has
                # been installed. Either way `-m bambino` resolves. Not the
                # user's current directory, which the child has no business
                # holding open, and not $HOME, where a clone would not import.
                cwd=str(config.REPO_ROOT),
                start_new_session=True,
            )
        return True
    except (OSError, ValueError):
        return False


def run_and_record(path: Path | None = None) -> list:
    """What the background process does: check, write down, exit."""
    data = load(path)
    findings = run_checks(last_scan=data.get("last_scan"))
    record(findings, path=path)
    return findings


def describe(data: dict, enabled: bool, interval_days: int = 7) -> list:
    """Lines for `bambino health`, in the same shape as `bambino status`."""
    lines = [f"  checks    {'on' if enabled else 'off'}, every {interval_days} days"]
    lines.append(f"  last run  {_ago(data.get('last_run'))}")
    lines.append(f"  last scan {_ago(data.get('last_scan'))}")
    lines.append("  privacy   reads package lists already on this disk; no network")
    if data.get("findings"):
        lines.append("  found")
        for item in data["findings"]:
            lines.append(f"    {item['message']}")
    return lines


# --- small helpers -----------------------------------------------------------


def _run(command) -> str | None:
    """Run one of the fixed commands above. No shell, no arguments from anywhere."""
    environment = dict(os.environ, LC_ALL="C", LANG="C")
    try:
        done = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env=environment,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout


def _is_security_upgrade(line: str) -> bool:
    """Does this `Inst` line name a security archive?

    Only the bracketed origin at the end is looked at, so a package that simply
    has "security" in its name is not miscounted.
    """
    _, _, origin = line.rpartition("(")
    return "security" in origin.lower()


def _definitions_updated_at() -> float | None:
    """When the virus definitions were last written, or None if there are none."""
    newest = None
    for candidate in CLAMAV_DEFINITIONS:
        try:
            stamp = os.stat(candidate).st_mtime
        except OSError:
            continue
        if newest is None or stamp > newest:
            newest = stamp
    return newest


def _as_float(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _ago(stamp: float | None, now: float | None = None) -> str:
    if not stamp:
        return "never"
    now = time.time() if now is None else now
    days = int((now - stamp) // DAY)
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    return f"{days} days ago"
