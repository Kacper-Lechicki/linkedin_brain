"""Core configuration I/O, validation, and security helpers."""

from __future__ import annotations

import json
import os
import stat
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from linkedin_brain.config_linkedin import is_valid_linkedin_url


def try_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def chmod_private_file(path: Path) -> None:
    try_chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def chmod_private_dir(path: Path) -> None:
    try_chmod(path, stat.S_IRWXU)


CONFIG_DIR = Path.home() / ".linkedin-brain"
CONFIG_FILE = CONFIG_DIR / "config.json"
ERROR_LOG = CONFIG_DIR / "errors.log"

PROVIDERS = ("openai", "anthropic", "gemini", "openrouter", "ollama")

CONFIGURABLE_FIELDS = (
    "provider",
    "model",
    "api_key",
    "vault_path",
    "cookies_browser",
    "linkedin_url",
    "ollama_base_url",
)

DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-20241022",
    "gemini": "gemini-2.0-flash",
    "openrouter": "openai/gpt-4o-mini",
    "ollama": "llama3.2",
}

COST_PER_M_TOKENS: dict[str, float] = {
    "openai": 0.15,
    "anthropic": 0.25,
    "gemini": 0.075,
    "openrouter": 0.15,
    "ollama": 0.0,
}


def ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    chmod_private_dir(CONFIG_DIR)


def load_config() -> dict[str, Any]:
    if not CONFIG_FILE.exists():
        return {}
    raw = CONFIG_FILE.read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        backup = CONFIG_DIR / f"config.json.corrupt.{int(time.time())}"
        try:
            CONFIG_FILE.rename(backup)
        except OSError:
            pass
        return {}


def save_config(config: dict[str, Any]) -> None:
    ensure_config_dir()
    CONFIG_FILE.write_text(json.dumps(config, indent=2), encoding="utf-8")
    chmod_private_file(CONFIG_FILE)


def is_configured() -> bool:
    config = load_config()
    return bool(
        config.get("provider")
        and config.get("vault_path")
        and config.get("linkedin_url")
    )


def validate_config(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    provider = str(config.get("provider") or "").strip()
    if not provider:
        errors.append("AI provider is required.")
    elif provider not in PROVIDERS:
        errors.append(f"Unknown provider: {provider!r}.")

    if not str(config.get("model") or "").strip():
        errors.append("Model name is required.")
    if not str(config.get("vault_path") or "").strip():
        errors.append("Obsidian vault path is required.")

    linkedin_url = str(config.get("linkedin_url") or "").strip()
    if not linkedin_url:
        errors.append("LinkedIn profile URL is required.")
    elif not is_valid_linkedin_url(linkedin_url):
        errors.append("LinkedIn URL must be https://www.linkedin.com/in/<slug>")

    if provider and provider != "ollama":
        if not str(config.get("api_key") or "").strip():
            errors.append("API key is required for this provider.")

    ollama_url = str(config.get("ollama_base_url") or "").strip()
    if ollama_url:
        parsed = urlparse(ollama_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors.append(
                "Ollama base URL must be http(s) with a host "
                "(e.g. http://localhost:11434)."
            )
    return errors


def log_error(context: str, error: str) -> None:
    ensure_config_dir()
    with open(ERROR_LOG, "a", encoding="utf-8") as file_obj:
        file_obj.write(f"[{context}] {error}\n")
    chmod_private_file(ERROR_LOG)
