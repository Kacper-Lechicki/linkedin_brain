"""Tests for renderer — single output file generation."""

from linkedin_brain.parser import Post, Profile
from linkedin_brain.renderer import render_brain


def _sample_profile() -> Profile:
    return Profile(
        name="John Doe",
        headline="Senior Engineer",
        location="Berlin",
        about="I build things.",
        slug="johndoe",
    )


def _read_brain_output(tmp_path):
    output_path = tmp_path / "resources" / "linkedin_brain.md"
    return output_path.read_text(encoding="utf-8")


def test_render_brain_creates_single_markdown_file(tmp_path):
    render_brain(_sample_profile(), [], "", None, tmp_path)
    path = tmp_path / "resources" / "linkedin_brain.md"
    assert path.exists()


def test_render_brain_contains_identity_and_linkedin_url(tmp_path):
    render_brain(_sample_profile(), [], "", None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert "## Identity" in content
    assert "**Name:** John Doe" in content
    assert "**Headline:** Senior Engineer" in content
    assert "**Location:** Berlin" in content
    assert "linkedin: https://www.linkedin.com/in/johndoe" in content


def test_render_brain_dedupes_leading_voice_profile_heading(tmp_path):
    voice_md = "# Voice profile\n\n### Writing style\nDirect and concise."
    render_brain(_sample_profile(), [], voice_md, None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert content.count("## Voice profile") == 1
    assert "### Writing style" in content


def test_render_brain_renders_posts_newest_first(tmp_path):
    posts = [
        Post(
            content="Older post",
            date="2 lata temu",
            reactions=1,
            comments=0,
        ),
        Post(content="Newer post", date="2 dni temu", reactions=2, comments=1),
    ]
    render_brain(_sample_profile(), posts, "", None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert content.index("### Newer post") < content.index("### Older post")


def test_render_brain_mixed_dates_have_deterministic_fallback_order(tmp_path):
    posts = [
        Post(content="Unknown B", date="data nieznana", urn="", reactions=0, comments=0),
        Post(content="Newest known", date="1 dzień temu", urn="", reactions=0, comments=0),
        Post(content="Unknown A", date="data nieznana", urn="", reactions=0, comments=0),
    ]
    render_brain(_sample_profile(), posts, "", None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert content.index("### Newest known") < content.index("### Unknown A")
    assert content.index("### Unknown A") < content.index("### Unknown B")


def test_render_brain_formats_post_time_labels_in_english(tmp_path):
    posts = [
        Post(content="Polish date", date="1 tydzień temu", reactions=1, comments=0),
    ]
    render_brain(_sample_profile(), posts, "", None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert "1 week ago" in content
    assert "1 tydzień temu" not in content


def test_render_brain_shows_placeholder_when_no_posts(tmp_path):
    render_brain(_sample_profile(), [], "", None, tmp_path)
    content = _read_brain_output(tmp_path)
    assert "## Posts" in content
    assert "*No posts scraped.*" in content


def test_render_brain_embeds_voice_insights_json_block(tmp_path):
    voice_md = "### Writing style\nDirect."
    voice_insights = {"schema_version": "v1", "tone": {"primary": "direct"}}
    render_brain(_sample_profile(), [], voice_md, voice_insights, tmp_path)
    content = _read_brain_output(tmp_path)
    assert "### Voice insights (machine-readable)" in content
    assert '"schema_version": "v1"' in content
