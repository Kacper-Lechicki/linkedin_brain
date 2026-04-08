"""Tests for selectors module — ensures all required selectors are defined."""

from linkedin_brain.selectors import POSTS, PROFILE


class TestProfileSelectors:
    def test_has_name(self):
        assert isinstance(PROFILE["name"], str)
        assert len(PROFILE["name"]) > 0

    def test_has_headline(self):
        assert isinstance(PROFILE["headline"], str)

    def test_has_location(self):
        assert isinstance(PROFILE["location"], str)

    def test_has_about(self):
        assert isinstance(PROFILE["about"], str)


class TestPostSelectors:
    def test_has_container(self):
        assert isinstance(POSTS["container"], str)

    def test_has_content(self):
        assert isinstance(POSTS["content"], str)

    def test_has_reactions(self):
        assert isinstance(POSTS["reactions"], str)

    def test_has_comments(self):
        assert isinstance(POSTS["comments"], str)

    def test_has_date(self):
        assert isinstance(POSTS["date"], str)
