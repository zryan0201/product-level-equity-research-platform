"""Shared local OpenAI configuration helpers."""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
PROJECT_ENV_PATH = PROJECT_DIR / ".env"
HOME_KEY_PATH = Path.home() / ".openai_api_key"

PLACEHOLDER_VALUES = {
    "",
    "PASTE_YOUR_OPENAI_API_KEY_HERE",
    "YOUR_OPENAI_API_KEY_HERE",
    "sk-...",
}


def load_openai_api_key() -> str:
    """Load an OpenAI API key without printing or persisting credentials."""
    env_value = clean_secret(os.getenv("OPENAI_API_KEY", ""))
    if env_value:
        return env_value

    project_value = clean_secret(read_env_value(PROJECT_ENV_PATH, "OPENAI_API_KEY"))
    if project_value:
        return project_value

    if HOME_KEY_PATH.exists():
        return clean_secret(HOME_KEY_PATH.read_text(encoding="utf-8"))
    return ""


def load_openai_model(default: str = "gpt-4.1-mini") -> str:
    """Load the preferred model from env or project .env."""
    return (
        clean_config_value(os.getenv("OPENAI_MODEL", ""))
        or clean_config_value(read_env_value(PROJECT_ENV_PATH, "OPENAI_MODEL"))
        or default
    )


def read_env_value(path: Path, name: str) -> str:
    """Read a single KEY=value entry from a local .env file."""
    if not path.exists():
        return ""
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() == name:
            return value
    return ""


def clean_secret(value: str) -> str:
    """Normalize a secret value and ignore known placeholders."""
    cleaned = clean_config_value(value)
    if cleaned in PLACEHOLDER_VALUES:
        return ""
    return cleaned


def clean_config_value(value: str) -> str:
    """Normalize a simple .env value."""
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {"'", '"'}:
        cleaned = cleaned[1:-1].strip()
    return cleaned
