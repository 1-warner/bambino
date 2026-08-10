"""The safety layer.

This package is deliberately self-contained. It imports nothing from the model
side of Bambino, knows nothing about prompts or inference, and would behave
identically if the language model were replaced tomorrow.

Everything it enforces comes from config/safety_rules.conf, a file a human can
read in one sitting.
"""

from .checker import Checker, Decision, Verdict  # noqa: F401
from .rules import RuleSet, load_rules  # noqa: F401
