"""Loading, unloading and talking to the local model.

Two things matter here:

  * The model is loaded once per terminal session, not once per question.
  * `bambino pause` must genuinely give the RAM back, not just stop answering.

Everything runs through llama.cpp on the CPU. Which flavour of llama.cpp is
present is an implementation detail the user never sees, and no other program
(no Ollama, no LM Studio, no server) is involved or required.
"""

from __future__ import annotations

import gc
import json
import os
import subprocess
from pathlib import Path

from .config import Settings


class ModelUnavailable(RuntimeError):
    """The model could not be loaded. Bambino stays usable as a plain terminal."""


class Backend:
    """Common shape for the two ways of running llama.cpp."""

    name = "backend"

    def load(self) -> None:
        raise NotImplementedError

    def unload(self) -> None:
        raise NotImplementedError

    def chat(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        raise NotImplementedError

    @property
    def loaded(self) -> bool:
        raise NotImplementedError


class PythonBackend(Backend):
    """llama-cpp-python, installed into Bambino's own virtualenv."""

    name = "llama-cpp-python"

    def __init__(self, model_path: Path, settings: Settings):
        self.model_path = model_path
        self.settings = settings
        self._llm = None

    @property
    def loaded(self) -> bool:
        return self._llm is not None

    def load(self) -> None:
        if self._llm is not None:
            return
        try:
            from llama_cpp import Llama
        except ImportError as exc:  # pragma: no cover - depends on the install
            raise ModelUnavailable("the local model runtime is not installed") from exc

        threads = self.settings.int("threads", 0) or _default_threads()
        self._llm = Llama(
            model_path=str(self.model_path),
            n_ctx=self.settings.int("context_tokens", 4096),
            n_threads=threads,
            verbose=False,
        )

    def unload(self) -> None:
        # close() releases the weights llama.cpp holds outside Python's heap;
        # dropping the reference alone would not give the memory back promptly.
        if self._llm is not None and hasattr(self._llm, "close"):
            try:
                self._llm.close()
            except Exception:  # pragma: no cover - nothing useful to do here
                pass
        self._llm = None
        gc.collect()

    def chat(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        if self._llm is None:
            self.load()
        result = self._llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
            stop=["\n\n\n"],
        )
        return result["choices"][0]["message"]["content"]


class CliBackend(Backend):
    """A llama.cpp binary on PATH.

    A fallback for machines where the Python bindings could not be built. It
    starts the model per question, so it is slower; the installer prefers the
    Python backend for exactly that reason.
    """

    name = "llama.cpp binary"

    def __init__(self, model_path: Path, settings: Settings, binary: str):
        self.model_path = model_path
        self.settings = settings
        self.binary = binary
        self._ready = False

    @property
    def loaded(self) -> bool:
        return self._ready

    def load(self) -> None:
        self._ready = True

    def unload(self) -> None:
        self._ready = False

    def chat(self, system: str, user: str, max_tokens: int, temperature: float) -> str:
        prompt = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )
        threads = self.settings.int("threads", 0) or _default_threads()
        command = [
            self.binary,
            "-m", str(self.model_path),
            "-p", prompt,
            "-n", str(max_tokens),
            "-c", str(self.settings.int("context_tokens", 4096)),
            "-t", str(threads),
            "--temp", str(temperature),
            "--no-display-prompt",
            "-no-cnv",
        ]
        try:
            done = subprocess.run(
                command, capture_output=True, text=True, timeout=180, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ModelUnavailable(f"the local model did not answer: {exc}") from exc
        return done.stdout.strip()


def _default_threads() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


class ModelRuntime:
    """What the rest of Bambino talks to. Picks a backend, holds it, drops it."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model_path = settings.model_path()
        self._backend: Backend | None = None
        self._unavailable_reason = ""

    # --- lifecycle ------------------------------------------------------------

    @property
    def loaded(self) -> bool:
        return self._backend is not None and self._backend.loaded

    @property
    def available(self) -> bool:
        return self.model_path.is_file()

    def load(self) -> None:
        if self.loaded:
            return
        if not self.available:
            raise ModelUnavailable(
                f"the model file is missing ({self.model_path}). Run install.sh again."
            )
        if self._backend is None:
            self._backend = self._pick_backend()
        self._backend.load()

    def unload(self) -> None:
        """Give the memory back. The next question reloads the model."""
        if self._backend is not None:
            self._backend.unload()
        self._backend = None
        gc.collect()

    def _pick_backend(self) -> Backend:
        try:
            import llama_cpp  # noqa: F401

            return PythonBackend(self.model_path, self.settings)
        except ImportError:
            pass

        for candidate in ("llama-cli", "llama", "main"):
            found = _which(candidate)
            if found:
                return CliBackend(self.model_path, self.settings, found)

        raise ModelUnavailable(
            "no local model runtime was found. Run install.sh again to repair it."
        )

    # --- use ------------------------------------------------------------------

    def ask(self, system_prompt: str, user_message: str) -> str:
        self.load()
        assert self._backend is not None
        return self._backend.chat(
            system=system_prompt,
            user=user_message,
            max_tokens=self.settings.int("max_tokens", 300),
            temperature=self.settings.float("temperature", 0.2),
        )

    def describe(self) -> str:
        backend = self._backend.name if self._backend else "not loaded"
        return json.dumps(
            {
                "model": self.settings.get("model_name"),
                "file": str(self.model_path),
                "runtime": backend,
                "loaded": self.loaded,
            },
            indent=2,
        )


def _which(name: str) -> str | None:
    from shutil import which

    return which(name)
