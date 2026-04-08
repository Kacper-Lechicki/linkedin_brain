"""Run reporting helpers."""

from __future__ import annotations

from rich.console import Console  # pylint: disable=import-error

from linkedin_brain.scraper_types import UrlScrapeStats, is_history_complete

console = Console()


def print_sync_report(stats: list[UrlScrapeStats], posts_count: int, resumed: bool) -> None:
    total_warnings = sum(s.warning_count for s in stats)
    total_transient = sum(s.transient_issue_count for s in stats)
    status = "complete" if is_history_complete(stats) else "incomplete"
    console.print(f"\n[bold]History sync status:[/bold] {status}")
    console.print(f"[bold]Posts collected:[/bold] {posts_count}")
    console.print(f"[bold]URLs processed:[/bold] {len(stats)}")
    console.print(f"[bold]Warnings:[/bold] {total_warnings}")
    if total_transient:
        console.print(f"[bold]Internal recoveries:[/bold] {total_transient}")
    if resumed:
        console.print("[bold]Mode:[/bold] resumed checkpoint")
    for stat in stats:
        details = (
            f"- {stat.url} -> {stat.exit_reason}, "
            f"posts={stat.posts_collected}, warnings={stat.warning_count}"
        )
        if stat.transient_issue_count:
            details += f", recoveries={stat.transient_issue_count}"
        console.print(
            details
        )
