"""Thin CLI entrypoint."""

from __future__ import annotations

import argparse
import sys

from rich.console import Console  # pylint: disable=import-error

from linkedin_brain.config import (
    CACHE_DEFAULT_TTL_DAYS,
    CONFIGURABLE_FIELDS,
    is_configured,
    load_config,
)
from linkedin_brain.run_pipeline import run_pipeline
from linkedin_brain.scraper_types import (
    SAFE_CHECKPOINT_EVERY_SCROLLS,
    SAFE_MAX_SCROLLS,
    SAFE_NO_NEW_LIMIT,
)
from linkedin_brain.setup_wizard import reconfigure_field, save_config_if_valid, wizard

console = Console()


def main() -> None:
    try:
        _run(parse_cli_args())
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/yellow]")
        sys.exit(1)


def _run(args) -> None:
    console.print(
        "[bold]linkedin-brain[/bold] — minimal, stable sync for own LinkedIn posts\n"
    )
    config = load_config()
    if args.mode == "setup":
        if args.field:
            config = reconfigure_field(config, args.field)
        else:
            config = wizard()
        save_config_if_valid(config)
        console.print("[green]Configuration saved.[/green]")
        return
    if not is_configured():
        config = wizard()
        save_config_if_valid(config)
        console.print("[green]Configuration saved.[/green]\n")
    config = load_config()
    run_pipeline(args, config)


def parse_cli_args() -> argparse.Namespace:
    """Parse CLI args for two-command interface: setup + default run."""
    parser = argparse.ArgumentParser(
        prog="linkedin-brain",
        description=(
            "Build an Obsidian knowledge base from your own LinkedIn profile."
        ),
    )
    parser.add_argument(
        "--fresh",
        dest="fresh",
        action="store_true",
        help="Ignore checkpoint and start sync from scratch.",
    )
    parser.add_argument(
        "--purge-cache",
        dest="purge_cache",
        action="store_true",
        help="Delete local post cache before run.",
    )
    parser.add_argument(
        "--cache-ttl-days",
        dest="cache_ttl_days",
        type=int,
        default=CACHE_DEFAULT_TTL_DAYS,
        metavar="N",
        help=f"Post cache TTL in days (default: {CACHE_DEFAULT_TTL_DAYS}).",
    )
    parser.add_argument(
        "--max-scrolls",
        dest="max_scrolls",
        type=int,
        default=SAFE_MAX_SCROLLS,
        metavar="N",
        help=f"Maximum scroll iterations per activity view (default: {SAFE_MAX_SCROLLS}).",
    )
    parser.add_argument(
        "--no-new-limit",
        dest="no_new_limit",
        type=int,
        default=SAFE_NO_NEW_LIMIT,
        metavar="N",
        help=(
            "Stop after N consecutive no-new cycles once DOM/height stagnate "
            f"(default: {SAFE_NO_NEW_LIMIT})."
        ),
    )
    parser.add_argument(
        "--checkpoint-every-scrolls",
        dest="checkpoint_every_scrolls",
        type=int,
        default=SAFE_CHECKPOINT_EVERY_SCROLLS,
        metavar="N",
        help=(
            "Save resume checkpoint every N scrolls while processing one URL "
            f"(default: {SAFE_CHECKPOINT_EVERY_SCROLLS})."
        ),
    )
    sub = parser.add_subparsers(dest="mode")
    setup = sub.add_parser("setup", help="Configure provider, vault, and profile")
    setup.add_argument(
        "--field",
        choices=tuple(CONFIGURABLE_FIELDS),
        default=None,
        help="Update one field only.",
    )

    args = parser.parse_args()
    if args.mode == "setup":
        args.fresh = False
        args.purge_cache = False
        args.cache_ttl_days = CACHE_DEFAULT_TTL_DAYS
        args.max_scrolls = SAFE_MAX_SCROLLS
        args.no_new_limit = SAFE_NO_NEW_LIMIT
        args.checkpoint_every_scrolls = SAFE_CHECKPOINT_EVERY_SCROLLS
    elif not args.mode:
        args.mode = "run"
    return args


def _parse_cli_args():
    """Backwards-compatible alias used in tests."""
    return parse_cli_args()
