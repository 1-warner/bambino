"""The three tiers, in one place.

Tier 1 - "Bambino"  : say what you want, it happens.
Tier 2 - "Preteen"  : say what you want, see the command, confirm it yourself.
Tier 3 - "Adult"    : do it yourself, get a nudge when you want one.

Two things live here: the wording sent to the model for each tier, and the
policy the front end applies to a verdict once the checker has produced one.
The checker itself knows nothing about tiers -- it answers the same way every
time, and the tier only decides how much of that answer the user has to touch.
"""

from __future__ import annotations

from .state import TIER_NAMES  # noqa: F401  (re-exported for convenience)

BAMBINO = 1
PRETEEN = 2
ADULT = 3

TIER_INSTRUCTIONS = {
    BAMBINO: (
        "Current tier: 1 (Bambino). The user is not expected to know any commands. "
        "Give the command with ACTION: run and keep WHY to one friendly sentence."
    ),
    PRETEEN: (
        "Current tier: 2 (Preteen). The user is learning the commands and will "
        "confirm each one. Give the command with ACTION: show, and let WHY teach "
        "a little: name the command and say what its main option does."
    ),
    ADULT: (
        "Current tier: 3 (Adult). The user is working on their own. Do NOT give a "
        "finished command. Use ACTION: hint and point at the right tool, option or "
        "man page so they can work it out. Only answer a factual question directly."
    ),
}

TIER_BLURBS = {
    BAMBINO: "you describe what you want, Bambino does it",
    PRETEEN: "Bambino shows you the command, you confirm it",
    ADULT: "you drive, Bambino only nudges",
}


def instructions_for(tier: int) -> str:
    return TIER_INSTRUCTIONS.get(tier, TIER_INSTRUCTIONS[BAMBINO])


def blurb_for(tier: int) -> str:
    return TIER_BLURBS.get(tier, TIER_BLURBS[BAMBINO])


def auto_executes(tier: int) -> bool:
    """Only Tier 1 ever runs a model-proposed command without the user acting."""
    return tier == BAMBINO


def gives_commands(tier: int) -> bool:
    """Tier 3 withholds the finished command on purpose."""
    return tier in (BAMBINO, PRETEEN)
