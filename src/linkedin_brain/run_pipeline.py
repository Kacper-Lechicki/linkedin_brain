"""Default run pipeline: auto-resume + sync + optional AI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import questionary  # pylint: disable=import-error
from rich.console import Console  # pylint: disable=import-error
from rich.progress import (  # pylint: disable=import-error
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)

from linkedin_brain.ai_client import AIError, estimate_cost
from linkedin_brain.config import (
    DEFAULT_MODELS,
    cleanup_expired_post_cache,
    clear_sync_checkpoint,
    extract_slug,
    load_sync_checkpoint,
    purge_post_cache,
    save_post_cache,
    save_sync_checkpoint,
)
from linkedin_brain.renderer import render_brain
from linkedin_brain.reporting import print_sync_report
from linkedin_brain.scraper_run import scrape_linkedin_sync
from linkedin_brain.scraper_types import (
    ScrapeError,
    is_history_complete,
)
from linkedin_brain.synthesizer import (
    normalize_profile_text_to_english,
    synthesize_voice_profile,
)

console = Console()


def _checkpoint_writer(slug: str, payload: dict[str, Any]) -> None:
    save_sync_checkpoint(slug, payload)


def run_pipeline(args: argparse.Namespace, config: dict[str, Any]) -> None:
    provider = config["provider"]
    model = config.get("model", DEFAULT_MODELS.get(provider, ""))
    api_key = config.get("api_key", "")
    vault_path = Path(config["vault_path"]).expanduser().resolve()
    cookies_browser = config.get("cookies_browser", "chrome")
    linkedin_url = config["linkedin_url"]
    slug = extract_slug(linkedin_url)

    if provider != "ollama" and not str(api_key).strip():
        console.print("[red]API key missing. Run: linkedin-brain setup --field api_key[/red]")
        sys.exit(1)
    if not vault_path.is_dir():
        console.print(f"[red]Vault path does not exist: {vault_path}[/red]")
        sys.exit(1)

    if args.purge_cache:
        removed = purge_post_cache(slug)
        console.print(f"[cyan]Purged cache files: {removed}[/cyan]")
    expired_removed = cleanup_expired_post_cache(args.cache_ttl_days)
    if expired_removed:
        console.print(f"[cyan]Removed expired cache files: {expired_removed}[/cyan]")

    resumed = False
    resume_checkpoint = None
    if args.fresh:
        clear_sync_checkpoint(slug)
    else:
        resume_checkpoint = load_sync_checkpoint(slug)
        resumed = bool(resume_checkpoint)

    console.print(
        "[cyan]Scraping LinkedIn profile and own posts "
        f"({cookies_browser} cookies)...[/cyan]"
    )
    console.print(
        "[yellow]Best effort notice:[/yellow] LinkedIn can limit access to older "
        "activity in the UI, so history may be partially incomplete even after "
        "a full run."
    )
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(
            "Syncing profile + full post history (stable mode)...", total=None
        )
        try:
            profile, posts, stats = scrape_linkedin_sync(
                slug,
                cookies_browser,
                max_scrolls=args.max_scrolls,
                no_new_limit=args.no_new_limit,
                checkpoint_every_scrolls=args.checkpoint_every_scrolls,
                resume_checkpoint=resume_checkpoint,
                checkpoint_callback=lambda payload: _checkpoint_writer(slug, payload),
            )
        except ScrapeError as exc:
            console.print(f"[red]Scrape error: {exc}[/red]")
            sys.exit(1)
        finally:
            progress.stop_task(task)

    print_sync_report(stats, len(posts), resumed=resumed)
    if is_history_complete(stats):
        clear_sync_checkpoint(slug)
    elif posts:
        console.print(
            "[yellow]Sync ended as incomplete. Run `linkedin-brain` again to resume.[/yellow]"
        )

    if not posts:
        console.print("[yellow]No posts found. Nothing to write.[/yellow]")
        return

    save_post_cache(
        slug,
        [
            {
                "content": p.content,
                "date": p.date,
                "urn": p.urn,
                "reactions": p.reactions,
                "comments": p.comments,
                "source": p.source,
            }
            for p in posts
        ],
    )

    total_chars = sum(len(p.content) for p in posts)
    estimated_total_tokens = total_chars // 4
    estimated_cost = estimate_cost(provider, estimated_total_tokens)
    console.print(f"\n[bold]Estimated tokens:[/bold] ~{estimated_total_tokens:,}")
    if estimated_cost > 0:
        console.print(f"[bold]Estimated cost:[/bold] ~${estimated_cost:.4f}")
    else:
        console.print("[bold]Estimated cost:[/bold] $0.00 (local model)")

    proceed = questionary.confirm("Generate voice profile with AI?", default=True).ask()
    if proceed and provider != "ollama":
        confirmed = questionary.confirm(
            f"You are about to send redacted post content to {provider}. Continue?",
            default=True,
        ).ask()
        if not confirmed:
            console.print("[yellow]Cancelled before AI call.[/yellow]")
            return

    voice_md = ""
    voice_insights = None
    total_tokens = 0
    english_profile = profile
    if proceed:
        console.print("\n[cyan]Generating voice profile...[/cyan]")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Generating...", total=None)
            try:
                voice_md, voice_insights, total_tokens = synthesize_voice_profile(
                    posts,
                    provider,
                    model,
                    api_key,
                    base_url=config.get("ollama_base_url") if provider == "ollama" else None,
                    redact_pii=True,
                )
                english_profile = normalize_profile_text_to_english(
                    profile,
                    provider,
                    model,
                    api_key,
                    base_url=(
                        config.get("ollama_base_url")
                        if provider == "ollama"
                        else None
                    ),
                )
            except AIError as exc:
                console.print(f"[red]AI error: {exc}[/red]")
                sys.exit(1)
            progress.stop_task(task)
    elif provider == "ollama" or str(api_key).strip():
        english_profile = normalize_profile_text_to_english(
            profile,
            provider,
            model,
            api_key,
            base_url=(config.get("ollama_base_url") if provider == "ollama" else None),
        )

    console.print("[cyan]Writing to vault...[/cyan]")
    try:
        render_brain(english_profile, posts, voice_md, voice_insights, vault_path)
    except OSError as exc:
        console.print(f"[red]Could not write to vault: {exc}[/red]")
        sys.exit(1)

    if proceed:
        actual_cost = estimate_cost(provider, total_tokens)
        console.print(f"\n[bold]Token usage:[/bold] {total_tokens:,}")
        if actual_cost > 0:
            console.print(f"[bold]Actual cost:[/bold] ${actual_cost:.4f}")
        else:
            console.print("[bold]Actual cost:[/bold] $0.00 (local model)")

    output_path = vault_path / "resources" / "linkedin_brain"
    console.print(f"\n[bold green]Done! Notes saved to {output_path}[/bold green]")
