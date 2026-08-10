"""The one-time setup screen.

The only moment Bambino looks like anything other than a terminal. It runs once,
straight after install, and then never again unless the user asks for it with
`bambino setup`.
"""

from __future__ import annotations

from . import ui
from .state import State

_SCREEN = """
  Bambino
  A Linux helper that runs entirely on this computer.

  Nothing you type here leaves this machine. There is no account, no cloud and
  no way in from outside. You can change any of this later.

  How much help would you like?

    1  Bambino   You say what you want in plain English, and it happens.
                 Good if you have never used a terminal before.

    2  Preteen   You say what you want, Bambino shows you the exact command,
                 and you confirm it. Good if you want to learn as you go.

    3  Adult     You type real commands yourself. Bambino only nudges you in
                 the right direction. Good once you are finding your feet.

  You can switch at any time by typing:  tier 1, tier 2 or tier 3
"""


def run(state: State) -> State:
    ui.say(_SCREEN)

    choice = ""
    while choice not in ("1", "2", "3"):
        choice = ui.ask_line("  Choose 1, 2 or 3: ").strip()
        if choice == "":
            choice = "1"
            break
        if choice not in ("1", "2", "3"):
            ui.say("  Just the number, please.")

    state.tier = int(choice)
    state.setup_done = True
    state.save()

    ui.say("")
    ui.say(f"  Set to tier {state.tier} ({state.name}). Opening your terminal now.")
    ui.say("  Type 'bambino help' at any time if you forget how something works.")
    ui.say("")
    return state
