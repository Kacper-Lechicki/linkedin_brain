"""Tests for sync reporting output."""

from linkedin_brain.reporting import print_sync_report
from linkedin_brain.scraper_types import UrlScrapeStats


def _build_stat(
    *,
    warning_count: int,
    transient_issue_count: int,
) -> UrlScrapeStats:
    stat = UrlScrapeStats(
        url="https://www.linkedin.com/in/john/recent-activity/all/",
        exit_reason="completed",
        scroll_count=12,
        posts_collected=40,
        no_new_streak=0,
        dom_stagnation=0,
        height_stagnation=0,
        load_more_clicks=2,
        load_more_misses=5,
        warning_count=warning_count,
    )
    stat.transient_issue_count = transient_issue_count
    return stat


def test_sync_report_prints_user_warnings_and_internal_recoveries(capsys):
    stats = [_build_stat(warning_count=1, transient_issue_count=8)]

    print_sync_report(stats, posts_count=40, resumed=False)

    output = capsys.readouterr().out
    assert "Warnings: 1" in output
    assert "Internal recoveries: 8" in output


def test_sync_report_omits_internal_line_when_no_recoveries(capsys):
    stats = [_build_stat(warning_count=2, transient_issue_count=0)]

    print_sync_report(stats, posts_count=40, resumed=False)

    output = capsys.readouterr().out
    assert "Warnings: 2" in output
    assert "Internal recoveries" not in output
