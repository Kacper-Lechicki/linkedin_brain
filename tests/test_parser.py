"""Tests for parser module — data models and HTML cleaning."""

from linkedin_brain.parser import (
    Post,
    Profile,
    clean_html,
    format_linkedin_date_for_output,
    parse_linkedin_relative_date,
    parse_reactions_text,
    slugify,
    stable_post_sort_key,
)


class TestSlugify:
    def test_basic(self):
        assert slugify("AI Tools & Tips") == "ai_tools_tips"

    def test_unicode(self):
        assert slugify("café résumé") == "cafe_resume"

    def test_dashes_and_spaces(self):
        assert slugify("career - growth tips") == "career_growth_tips"

    def test_empty(self):
        assert slugify("") == ""

    def test_special_chars(self):
        assert slugify("hello@world#2026") == "helloworld2026"


class TestCleanHtml:
    def test_strips_tags(self):
        assert clean_html("<p>Hello <b>world</b></p>") == "Hello world"

    def test_collapses_whitespace(self):
        assert clean_html("Hello   \n  world") == "Hello world"

    def test_preserves_content(self):
        assert clean_html("No tags here") == "No tags here"

    def test_empty(self):
        assert clean_html("") == ""

    def test_nested_tags(self):
        assert clean_html("<div><span>text</span></div>") == "text"


class TestParseReactionsText:
    def test_numeric(self):
        assert parse_reactions_text("142") == 142

    def test_with_comma(self):
        assert parse_reactions_text("1,234") == 1234

    def test_empty(self):
        assert parse_reactions_text("") == 0

    def test_none(self):
        assert parse_reactions_text(None) == 0

    def test_with_text(self):
        assert parse_reactions_text("42 reactions") == 42


class TestPost:
    def test_slug(self):
        post = Post(
            content="My first post about AI",
            date="2026-03-15",
            reactions=10,
            comments=2,
        )
        slug = post.slug
        assert "my_first_post" in slug

    def test_first_line(self):
        post = Post(
            content="First line\nSecond line\nThird",
            date="2026-03-15", reactions=0, comments=0,
        )
        assert post.first_line == "First line"

    def test_first_line_truncation(self):
        post = Post(
            content="A" * 200,
            date="2026-03-15",
            reactions=0,
            comments=0,
        )
        assert len(post.first_line) <= 80


class TestProfile:
    def test_creation(self):
        p = Profile(
            name="John Doe",
            headline="Engineer",
            location="Berlin",
            slug="johndoe",
        )
        assert p.name == "John Doe"
        assert p.slug == "johndoe"


class TestParseLinkedinDate:
    def test_parses_iso_date(self):
        dt = parse_linkedin_relative_date("2024-01-15")
        assert dt is not None
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 15

    def test_parses_english_absolute_date(self):
        dt = parse_linkedin_relative_date("8 April 2022")
        assert dt is not None
        assert dt.year == 2022
        assert dt.month == 4
        assert dt.day == 8

    def test_parses_polish_absolute_date(self):
        dt = parse_linkedin_relative_date("8 kwietnia 2022")
        assert dt is not None
        assert dt.year == 2022
        assert dt.month == 4
        assert dt.day == 8

    def test_parses_month_abbreviation_mo(self):
        dt = parse_linkedin_relative_date("2 mo")
        assert dt is not None

    def test_parses_seconds_suffix(self):
        dt = parse_linkedin_relative_date("30 s")
        assert dt is not None

    def test_parses_polish_week_word(self):
        dt = parse_linkedin_relative_date("1 tydzień temu")
        assert dt is not None


class TestStablePostSortKey:
    def test_parsed_dates_are_newest_first(self):
        newer = Post(content="n", date="1 dzień temu")
        older = Post(content="o", date="5 dni temu")
        assert stable_post_sort_key(newer, 0) < stable_post_sort_key(older, 1)

    def test_unparsed_dates_use_stable_fallback(self):
        a = Post(content="A", date="???", urn="")
        b = Post(content="B", date="???", urn="")
        assert stable_post_sort_key(a, 0) < stable_post_sort_key(b, 1)


class TestFormatLinkedinDateForOutput:
    def test_formats_polish_relative_to_english(self):
        out = format_linkedin_date_for_output("1 tydzień temu")
        assert out == "1 week ago"

    def test_formats_polish_years_to_english(self):
        out = format_linkedin_date_for_output("2 lata temu")
        assert out == "2 years ago"
