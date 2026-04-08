"""Tests for scraper URL builders."""

from linkedin_brain.scraper_urls import _build_activity_urls, _build_profile_url


class TestUrlBuilders:
    def test_profile_url(self):
        url = _build_profile_url("johndoe")
        assert url == "https://www.linkedin.com/in/johndoe/"

    def test_activity_urls(self):
        urls = _build_activity_urls("johndoe")
        assert urls == [
            "https://www.linkedin.com/in/johndoe/recent-activity/all/",
            "https://www.linkedin.com/in/johndoe/recent-activity/posts/",
            "https://www.linkedin.com/in/johndoe/recent-activity/shares/",
            "https://www.linkedin.com/in/johndoe/recent-activity/",
        ]
