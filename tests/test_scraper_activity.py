"""Tests for activity merge and auth fallback behavior."""

import asyncio

import pytest  # pylint: disable=import-error

from linkedin_brain.parser import Post
from linkedin_brain.scraper_activity import (
    _is_activity_auth_error,
    _is_session_scrape_error,
    _merge_unique_posts,
    _scrape_posts,
    _wait_for_dom_progress,
)
from linkedin_brain.scraper_types import ScrapeError, UrlScrapeStats


class TestPostMerging:
    def test_merge_unique_posts_deduplicates(self):
        a = Post(content="Same", date="2026-01-01", urn="urn:1")
        b = Post(content="Same", date="2026-01-01", urn="urn:1")
        c = Post(content="Different", date="2026-01-02", urn="")
        d = Post(content="Different", date="2026-01-02", urn="")
        merged = _merge_unique_posts([[a, c], [b, d]])
        assert len(merged) == 2


class TestActivityAuthFallback:
    def test_detects_activity_auth_error(self):
        err = ScrapeError(
            "LinkedIn session seems expired or blocked (auth_page_body) "
            "during activity-open:https://www.linkedin.com/in/a/recent-activity/all/."
        )
        assert _is_activity_auth_error(err) is True

    def test_activity_auth_error_is_not_triggered_for_profile_context(self):
        err = ScrapeError(
            "LinkedIn session seems expired or blocked (auth_page_body) "
            "during profile-page-open."
        )
        assert _is_activity_auth_error(err) is False

    def test_detects_generic_session_scrape_error(self):
        err = ScrapeError("LinkedIn session seems expired or blocked (auth_redirect).")
        assert _is_session_scrape_error(err) is True

    def test_scrape_posts_tries_next_activity_url_after_auth_failure(
        self,
        monkeypatch,
    ):
        async def fake_scrape_posts_from_url(
            page,
            url,
            max_posts=None,
            max_scrolls=600,
            no_new_limit=20,
            checkpoint_every_scrolls=25,
            checkpoint_callback=None,
        ):
            if url == "u1":
                raise ScrapeError(
                    "LinkedIn session seems expired or blocked (auth_page_body) "
                    "during activity-open:u1."
                )
            return [
                Post(content="Hello", date="2026-01-01", urn="urn:1")
            ], UrlScrapeStats(
                url=url,
                exit_reason="completed",
                scroll_count=1,
                posts_collected=1,
                no_new_streak=0,
                dom_stagnation=0,
                height_stagnation=0,
                load_more_clicks=0,
                load_more_misses=0,
                warning_count=0,
            )

        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._build_activity_urls",
            lambda slug: ["u1", "u2"],
        )
        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._scrape_posts_from_url",
            fake_scrape_posts_from_url,
        )

        posts, stats = asyncio.run(_scrape_posts(object(), "slug", max_posts=None))
        assert len(posts) == 1
        assert len(stats) == 1
        assert stats[0].url == "u2"

    def test_scrape_posts_raises_when_all_activity_urls_auth_fail(
        self,
        monkeypatch,
    ):
        async def always_auth_fail(
            page,
            url,
            max_posts=None,
            max_scrolls=600,
            no_new_limit=20,
            checkpoint_every_scrolls=25,
            checkpoint_callback=None,
        ):
            raise ScrapeError(
                "LinkedIn session seems expired or blocked (auth_redirect) "
                f"during activity-open:{url}."
            )

        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._build_activity_urls",
            lambda slug: ["u1", "u2"],
        )
        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._scrape_posts_from_url",
            always_auth_fail,
        )

        with pytest.raises(ScrapeError, match="activity-auth-all-views"):
            asyncio.run(_scrape_posts(object(), "slug", max_posts=None))

    def test_scrape_posts_writes_checkpoint_for_inflight_url(
        self,
        monkeypatch,
    ):
        emitted: list[dict] = []

        async def fake_scrape_posts_from_url(
            page,
            url,
            max_posts=None,
            max_scrolls=600,
            no_new_limit=20,
            checkpoint_every_scrolls=25,
            checkpoint_callback=None,
        ):
            current = [Post(content="Inflight", date="2026-01-01", urn="urn:1")]
            if checkpoint_callback:
                checkpoint_callback(
                    current,
                    UrlScrapeStats(
                        url=url,
                        exit_reason="running",
                        scroll_count=5,
                        posts_collected=1,
                        no_new_streak=0,
                        dom_stagnation=0,
                        height_stagnation=0,
                        load_more_clicks=0,
                        load_more_misses=0,
                        warning_count=0,
                    ),
                )
            return current, UrlScrapeStats(
                url=url,
                exit_reason="completed",
                scroll_count=6,
                posts_collected=1,
                no_new_streak=0,
                dom_stagnation=0,
                height_stagnation=0,
                load_more_clicks=0,
                load_more_misses=0,
                warning_count=0,
            )

        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._build_activity_urls",
            lambda slug: ["u1"],
        )
        monkeypatch.setattr(
            "linkedin_brain.scraper_activity._scrape_posts_from_url",
            fake_scrape_posts_from_url,
        )
        posts, stats = asyncio.run(
            _scrape_posts(
                object(),
                "slug",
                max_posts=None,
                progress_callback=lambda payload: emitted.append(payload),
            )
        )
        assert len(posts) == 1
        assert len(stats) == 1
        assert emitted
        assert emitted[0]["completed_urls"] == []
        assert emitted[0]["url_stats"][0]["exit_reason"] == "running"


class _FakePage:
    def __init__(self, counts: list[int], heights: list[int]):
        self._counts = counts
        self._heights = heights
        self._count_idx = 0
        self._height_idx = 0

    async def query_selector_all(self, _selector):
        value = self._counts[min(self._count_idx, len(self._counts) - 1)]
        self._count_idx += 1
        return [object()] * value

    async def evaluate(self, _script):
        value = self._heights[min(self._height_idx, len(self._heights) - 1)]
        self._height_idx += 1
        return value

    async def wait_for_timeout(self, _ms):
        return None


class TestDomProgressWait:
    def test_wait_for_dom_progress_returns_true_when_dom_grows(self):
        page = _FakePage(counts=[4, 4, 5], heights=[2000, 2000, 2200])

        has_progress = asyncio.run(
            _wait_for_dom_progress(
                page=page,
                selector="div",
                previous_count=4,
                previous_height=2000,
            )
        )

        assert has_progress is True

    def test_wait_for_dom_progress_returns_false_when_dom_stagnates(self):
        page = _FakePage(counts=[4, 4, 4, 4], heights=[2000, 2000, 2000, 2000])

        has_progress = asyncio.run(
            _wait_for_dom_progress(
                page=page,
                selector="div",
                previous_count=4,
                previous_height=2000,
            )
        )

        assert has_progress is False
