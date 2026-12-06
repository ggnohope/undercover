"""The agent's settings, read from the environment once, at startup."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


@dataclass(frozen=True)
class Settings:
    backend_url: str
    openrouter_api_key: str
    model_name: str
    # None leaves the effort to the model, as for a model named in MODEL_NAME.
    reasoning_effort: str | None
    timeout_seconds: int = 120
    # Enough retries with backoff to wait out OpenRouter's per-minute rate limits.
    max_retries: int = 10


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    """Read the settings from the environment, after the env file if there is
    one. Variables already set in the shell win over the file."""
    if env_file:
        load_dotenv(env_file)
    model_name = os.getenv("MODEL_NAME")
    return Settings(
        backend_url=os.getenv("BACKEND_URL") or "http://localhost:8000",
        openrouter_api_key=os.environ["OPENROUTER_API_KEY"],
        model_name=model_name or DEFAULT_MODEL,
        reasoning_effort=os.getenv("REASONING_EFFORT")
        or (None if model_name else "low"),
    )
