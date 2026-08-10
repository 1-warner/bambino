"""The one small piece of state Bambino keeps: which tier, and is it paused.

Deliberately tiny and deliberately re-read from disk before every prompt, so
that `tier 2` typed in one terminal takes effect in every terminal, with no
restart and no daemon.

This file holds no history and no personal data. Nothing about what the user
typed is ever written down.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import config

VALID_TIERS = (1, 2, 3)

TIER_NAMES = {1: "Bambino", 2: "Preteen", 3: "Adult"}

TIER_ALIASES = {
    "bambino": 1,
    "baby": 1,
    "1": 1,
    "preteen": 2,
    "2": 2,
    "adult": 3,
    "3": 3,
}


def tier_name(tier: int) -> str:
    return TIER_NAMES.get(tier, "Bambino")


class State:
    def __init__(self, tier: int = 1, paused: bool = False, setup_done: bool = False):
        self.tier = tier if tier in VALID_TIERS else 1
        self.paused = paused
        self.setup_done = setup_done

    # --- persistence ---------------------------------------------------------

    @classmethod
    def load(cls, path: Path | None = None) -> "State":
        path = path or config.state_file()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            tier=int(raw.get("tier", 1)),
            paused=bool(raw.get("paused", False)),
            setup_done=bool(raw.get("setup_done", False)),
        )

    def save(self, path: Path | None = None) -> None:
        path = path or config.state_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "tier": self.tier,
            "paused": self.paused,
            "setup_done": self.setup_done,
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # --- convenience ---------------------------------------------------------

    def set_tier(self, tier: int) -> None:
        if tier not in VALID_TIERS:
            raise ValueError(f"unknown tier: {tier}")
        self.tier = tier
        self.save()

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.save()

    @property
    def name(self) -> str:
        return tier_name(self.tier)


def parse_tier(word: str) -> int | None:
    """Turn 'bambino', '2', 'adult' and friends into a tier number."""
    return TIER_ALIASES.get(word.strip().lower())
