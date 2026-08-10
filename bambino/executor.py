"""Running a command, once something else has decided it may run.

This module has no opinion about safety. It is called only after the checker
has returned a verdict, and it never checks anything itself -- keeping the two
apart is the point of the whole design.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


class Shell:
    """A working directory plus a way to run commands in it.

    `cd` is handled here rather than by the shell, because each command runs in
    its own process and a child process cannot change its parent's directory.
    """

    def __init__(self, cwd: Path | None = None):
        self.cwd = cwd or Path.cwd()

    # --- built-ins ------------------------------------------------------------

    def is_cd(self, command: str) -> bool:
        return command.strip() == "cd" or command.strip().startswith("cd ")

    def change_directory(self, command: str) -> tuple:
        """Returns (ok, message)."""
        target = command.strip()[2:].strip() or "~"
        path = Path(os.path.expanduser(target))
        if not path.is_absolute():
            path = self.cwd / path
        try:
            resolved = path.resolve()
        except OSError as exc:
            return False, str(exc)
        if not resolved.is_dir():
            return False, f"cd: {target}: no such directory"
        self.cwd = resolved
        return True, ""

    # --- everything else ------------------------------------------------------

    def run(self, command: str) -> int:
        """Run a command, letting its output go straight to the terminal.

        Output is deliberately not captured: apt's progress bars, sudo's
        password prompt and a long clamscan all need the real terminal.
        """
        if self.is_cd(command):
            ok, message = self.change_directory(command)
            if not ok:
                print(message)
                return 1
            return 0

        try:
            done = subprocess.run(command, shell=True, cwd=str(self.cwd), check=False)
            return done.returncode
        except KeyboardInterrupt:
            print()
            return 130
        except OSError as exc:
            print(f"could not run that: {exc}")
            return 1

    def prompt(self) -> str:
        """A prompt that looks like the one bash would have drawn."""
        user = os.environ.get("USER") or os.environ.get("LOGNAME") or "user"
        host = os.uname().nodename.split(".")[0] if hasattr(os, "uname") else "linux"
        home = str(Path.home())
        cwd = str(self.cwd)
        if cwd == home:
            cwd = "~"
        elif cwd.startswith(home + "/"):
            cwd = "~" + cwd[len(home):]
        return f"{user}@{host}:{cwd}$ "
