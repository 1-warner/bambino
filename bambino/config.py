"""Where things live, and what the settings say.

Resolution order for every file Bambino reads:

    1. an explicit environment variable (used by the installer and by tests)
    2. the user's own copy under ~/.config/bambino  and  ~/.local/share/bambino
    3. the copy shipped in this repository

That last fallback means you can clone the repo and run Bambino straight out of
the source tree without installing anything.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Locations ---------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else None


def config_dir() -> Path:
    """User-editable configuration: settings and the safety rules."""
    return _env_path("BAMBINO_CONFIG_DIR") or (
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "bambino"
    )


def data_dir() -> Path:
    """Installed bits and pieces: the model file, the virtualenv, state."""
    return _env_path("BAMBINO_DATA_DIR") or (
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        / "bambino"
    )


def _resolve(filename: str, repo_subdir: str) -> Path:
    """The user's copy of a file if it exists, otherwise the repo's copy."""
    installed = config_dir() / filename
    if installed.is_file():
        return installed
    return REPO_ROOT / repo_subdir / filename


def settings_file() -> Path:
    return _resolve("bambino.conf", "config")


def rules_file() -> Path:
    return _resolve("safety_rules.conf", "config")


def system_prompt_file() -> Path:
    installed = config_dir() / "system_prompt.md"
    if installed.is_file():
        return installed
    return REPO_ROOT / "prompts" / "system_prompt.md"


def state_file() -> Path:
    return data_dir() / "state.json"


def model_dir() -> Path:
    return data_dir() / "models"


# --- Settings ----------------------------------------------------------------

DEFAULTS = {
    "model_name": "Qwen2.5 3B Instruct",
    "model_file": "Qwen2.5-3B-Instruct-Q8_0.gguf",
    "model_url": "",
    "model_size_mb": "3290",
    "context_tokens": "4096",
    "max_tokens": "300",
    "threads": "0",
    "temperature": "0.2",
    "default_tier": "1",
    "load_on_start": "true",
    "ai_prefix": "?",
    "shell_prefix": "!",
    "health_check_days": "7",
    "offline_only": "true",
}

_TRUE = {"true", "yes", "on", "1"}


class Settings:
    """A read-only view of bambino.conf, with sane defaults for anything absent."""

    def __init__(self, values: dict[str, str]):
        self._values = values

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        values = dict(DEFAULTS)
        path = path or settings_file()
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
        return cls(values)

    def get(self, key: str, default: str = "") -> str:
        return self._values.get(key, default)

    def int(self, key: str, default: int = 0) -> int:
        try:
            return int(self._values.get(key, "").strip())
        except (TypeError, ValueError):
            return default

    def float(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self._values.get(key, "").strip())
        except (TypeError, ValueError):
            return default

    def bool(self, key: str, default: bool = False) -> bool:
        raw = self._values.get(key)
        if raw is None:
            return default
        return raw.strip().lower() in _TRUE

    def model_path(self) -> Path:
        override = _env_path("BAMBINO_MODEL_PATH")
        if override:
            return override
        return model_dir() / self.get("model_file")
