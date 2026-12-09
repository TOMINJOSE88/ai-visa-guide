"""One small interface for talking to a language model.

The rest of the code only calls complete(). Which model answers is decided by .env:

    LLM_PROVIDER=groq          # groq (default)
    GROQ_API_KEY=...           # you create this in .env, never in code
    GROQ_MODEL=...             # optional, see DEFAULT_GROQ_MODEL
"""

import os
import time
from pathlib import Path
from typing import Protocol

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"  # models change: list yours with GET https://api.groq.com/openai/v1/models
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(Exception):
    """The model could not be reached or gave no answer."""


class LLM(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


def load_env(path: Path = PROJECT_ROOT / ".env") -> None:
    """Copy KEY=value lines from .env into the environment. Real environment values win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class GroqLLM:
    def __init__(self, api_key: str, model: str = DEFAULT_GROQ_MODEL, timeout: float = 30.0):
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def complete(self, system: str, prompt: str) -> str:
        body = {"model": self.model, "temperature": 0,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}]}
        try:
            for attempt in range(2):
                response = httpx.post(GROQ_URL, headers={"Authorization": f"Bearer {self.api_key}"},
                                      json=body, timeout=self.timeout)
                # Free tiers limit requests per minute. Wait once, then try again.
                if response.status_code == 429 and attempt == 0:
                    time.sleep(retry_delay(response))
                    continue
                break
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"Groq request failed: {type(exc).__name__}") from exc


def retry_delay(response: httpx.Response, longest: float = 8.0) -> float:
    """Seconds to wait after a 429: the Retry-After header if it is a number, capped."""
    try:
        wait = float(response.headers.get("retry-after", "2"))
    except ValueError:
        wait = 2.0
    return min(max(wait, 0.0), longest)


class FakeLLM:
    """For tests: returns a fixed answer and remembers what it was asked."""

    def __init__(self, answer: str):
        self.answer, self.calls = answer, []

    def complete(self, system: str, prompt: str) -> str:
        self.calls.append((system, prompt))
        return self.answer


def get_llm() -> LLM:
    load_env()
    provider = os.environ.get("LLM_PROVIDER", "groq").lower()
    if provider == "groq":
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise LLMError("GROQ_API_KEY is not set. Add it to the .env file.")
        return GroqLLM(key, os.environ.get("GROQ_MODEL", DEFAULT_GROQ_MODEL))
    raise LLMError(f"Unknown LLM_PROVIDER: {provider}")
