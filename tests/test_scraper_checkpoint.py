"""Tests for session detection and checkpoint serialization."""

from linkedin_brain.scraper_checkpoint import (
    checkpoint_payload_for_progress,
    progress_from_checkpoint,
)
from linkedin_brain.scraper_page_guard import (
    _normalize_profile_name,
    _session_problem_reason,
)
from linkedin_brain.scraper_types import UrlScrapeStats


class TestProfileNameNormalization:
    def test_extracts_name_from_title_like_string(self):
        assert _normalize_profile_name("Jane Doe | LinkedIn") == "Jane Doe"

    def test_rejects_generic_linkedin_page_title(self):
        assert _normalize_profile_name("LinkedIn: Log In or Sign Up") == ""


class TestSessionProblemDetection:
    def test_detects_auth_redirect_by_url(self):
        reason = _session_problem_reason("https://www.linkedin.com/login", "LinkedIn", "")
        assert reason == "auth_redirect"

    def test_detects_auth_page_by_title(self):
        reason = _session_problem_reason(
            "https://www.linkedin.com/in/johndoe/",
            "Sign in | LinkedIn",
            "",
        )
        assert reason == "auth_page_title"

    def test_returns_none_for_normal_profile_page(self):
        reason = _session_problem_reason(
            "https://www.linkedin.com/in/johndoe/",
            "John Doe | LinkedIn",
            "Experience Education Skills",
        )
        assert reason is None


class TestCheckpointRoundtrip:
    def test_payload_and_restore(self):
        stats = [
            UrlScrapeStats(
                url="u1",
                exit_reason="completed",
                scroll_count=1,
                posts_collected=2,
                no_new_streak=0,
                dom_stagnation=0,
                height_stagnation=0,
                load_more_clicks=0,
                load_more_misses=0,
                warning_count=0,
                transient_issue_count=3,
            )
        ]
        payload = checkpoint_payload_for_progress(
            slug="john",
            posts=[],
            stats=stats,
            completed_urls=["u1"],
        )
        restored = progress_from_checkpoint(payload)
        assert restored.completed_urls == ["u1"]
        assert len(restored.stats) == 1
        assert restored.stats[0].url == "u1"
        assert restored.stats[0].transient_issue_count == 3
