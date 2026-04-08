"""Interactive setup workflow."""

from __future__ import annotations

import sys
from typing import Any

import questionary  # pylint: disable=import-error
from rich.console import Console  # pylint: disable=import-error

from linkedin_brain.config import (
    DEFAULT_MODELS,
    PROVIDERS,
    is_valid_linkedin_url,
    save_config,
    validate_config,
)

console = Console()


def _validate_linkedin_url_text(val: str) -> bool | str:
    if not val.strip():
        return "URL is required"
    if not val.startswith("https://"):
        return "URL must start with https://"
    if not is_valid_linkedin_url(val):
        return "Must be https://www.linkedin.com/in/<slug>"
    return True


def wizard() -> dict[str, Any]:
    console.print("[bold]Setup[/bold]\n")
    provider = questionary.select("AI provider:", choices=list(PROVIDERS)).ask()
    if not provider:
        sys.exit(1)

    model = questionary.text(
        "Model name:",
        default=DEFAULT_MODELS.get(provider, ""),
    ).ask()
    api_key = ""
    if provider != "ollama":
        api_key = questionary.password(f"{provider.title()} API key:").ask() or ""

    vault_path = questionary.path(
        "Obsidian vault path:", only_directories=True
    ).ask()
    if not vault_path:
        sys.exit(1)

    linkedin_url = questionary.text(
        "Your LinkedIn profile URL:",
        validate=_validate_linkedin_url_text,
    ).ask()
    if not linkedin_url:
        sys.exit(1)

    cookies_browser = questionary.select(
        "Browser for LinkedIn cookies:",
        choices=["chrome", "firefox", "safari", "edge", "brave", "opera"],
        default="chrome",
    ).ask()

    ollama_base_url = ""
    if provider == "ollama":
        ollama_base_url = questionary.text(
            "Ollama base URL:", default="http://localhost:11434"
        ).ask() or "http://localhost:11434"

    return {
        "provider": provider,
        "model": model,
        "api_key": api_key,
        "vault_path": vault_path,
        "linkedin_url": linkedin_url,
        "cookies_browser": cookies_browser,
        "ollama_base_url": ollama_base_url,
    }


def reconfigure_field(config: dict[str, Any], key: str) -> dict[str, Any]:
    if key == "provider":
        val = questionary.select("AI provider:", choices=list(PROVIDERS)).ask()
        if val:
            config["provider"] = val
            config["model"] = DEFAULT_MODELS.get(val, "")
    elif key == "model":
        default = config.get("model", DEFAULT_MODELS.get(config.get("provider", ""), ""))
        val = questionary.text("Model name:", default=default).ask()
        if val:
            config["model"] = val
    elif key == "api_key":
        prov = config.get("provider", "AI").title()
        val = questionary.password(f"{prov} API key:").ask()
        if val:
            config["api_key"] = val
    elif key == "vault_path":
        val = questionary.path(
            "Obsidian vault path:",
            only_directories=True,
            default=config.get("vault_path", ""),
        ).ask()
        if val:
            config["vault_path"] = val
    elif key == "linkedin_url":
        val = questionary.text(
            "LinkedIn profile URL:",
            validate=_validate_linkedin_url_text,
            default=config.get("linkedin_url", ""),
        ).ask()
        if val:
            config["linkedin_url"] = val
    elif key == "cookies_browser":
        val = questionary.select(
            "Browser for LinkedIn cookies:",
            choices=["chrome", "firefox", "safari", "edge", "brave", "opera"],
            default=config.get("cookies_browser", "chrome"),
        ).ask()
        if val:
            config["cookies_browser"] = val
    elif key == "ollama_base_url":
        default = config.get("ollama_base_url") or "http://localhost:11434"
        val = questionary.text("Ollama base URL:", default=default).ask()
        if val is not None:
            config["ollama_base_url"] = val
    return config


def save_config_if_valid(config: dict[str, Any]) -> None:
    errors = validate_config(config)
    if errors:
        for msg in errors:
            console.print(f"[red]{msg}[/red]")
        sys.exit(1)
    save_config(config)
