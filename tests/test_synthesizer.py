"""Tests for synthesizer — voice profiling and privacy redaction."""

from linkedin_brain.ai_client import AIError
from linkedin_brain.parser import Post, Profile
from linkedin_brain.synthesizer import (
    VOICE_JSON_SYSTEM_PROMPT,
    VOICE_SYSTEM_PROMPT,
    build_deterministic_voice_metrics,
    build_voice_json_user_prompt,
    build_voice_user_prompt,
    normalize_profile_text_to_english,
    parse_voice_json_response,
    redact_posts_for_ai,
)


class TestBuildVoiceUserPrompt:
    def test_includes_all_posts(self):
        posts = [
            Post(
                content="Short post",
                date="2026-03-15",
                reactions=5,
                comments=1,
            ),
            Post(
                content="Another one",
                date="2026-03-10",
                reactions=3,
                comments=0,
            ),
        ]
        prompt = build_voice_user_prompt(posts)
        assert "Short post" in prompt
        assert "Another one" in prompt


class TestVoiceInsightsHelpers:
    def test_build_voice_json_user_prompt_includes_engagement(self):
        posts = [
            Post(
                content="Post #One",
                date="2026-03-15",
                reactions=5,
                comments=2,
            )
        ]
        prompt = build_voice_json_user_prompt(posts)
        assert "[0]" in prompt
        assert "Reactions: 5" in prompt
        assert "Comments: 2" in prompt

    def test_parse_voice_json_response_accepts_codeblock(self):
        raw = """```json
{"tone": {"primary": "direct"}}
```"""
        parsed = parse_voice_json_response(raw)
        assert parsed is not None
        assert parsed["schema_version"] == "v1"

    def test_deterministic_metrics_has_expected_keys(self):
        posts = [
            Post(content="Ship fast #AI", date="x"),
            Post(content="Learn daily #AI #Career", date="y"),
        ]
        metrics = build_deterministic_voice_metrics(posts)
        assert metrics["posts_analyzed"] == 2
        assert "avg_word_count" in metrics
        assert "hashtags_top" in metrics

    def test_redacts_email_phone_and_tracking_query(self):
        posts = [
            Post(
                content=(
                    "Mail me at me@example.com or +48 123 456 789 "
                    "https://acme.dev/page?utm_source=x&id=7"
                ),
                date="2026-01-01",
            )
        ]
        redacted = redact_posts_for_ai(posts)
        assert "[REDACTED_EMAIL]" in redacted[0].content
        assert "[REDACTED_PHONE]" in redacted[0].content
        assert "utm_source" not in redacted[0].content
        assert "id=7" in redacted[0].content


class TestSystemPrompts:
    def test_voice_prompt_exists(self):
        assert len(VOICE_SYSTEM_PROMPT) > 50

    def test_voice_prompt_avoids_h2_template_sections(self):
        lowered = VOICE_SYSTEM_PROMPT.lower()
        assert "## writing style" not in lowered
        assert "## topic fingerprint" not in lowered
        assert 'level 3 markdown headings ("###")' in VOICE_SYSTEM_PROMPT

    def test_voice_json_prompt_exists(self):
        assert len(VOICE_JSON_SYSTEM_PROMPT) > 50

    def test_prompts_enforce_english_output(self):
        assert "Write the whole output in English." in VOICE_SYSTEM_PROMPT
        assert "Use English for all textual values." in VOICE_JSON_SYSTEM_PROMPT


class TestNormalizeProfileTextToEnglish:
    def test_translates_profile_fields(self, monkeypatch):
        monkeypatch.setattr(
            "linkedin_brain.synthesizer.build_shared_client",
            lambda provider, api_key, base_url: object(),
        )
        monkeypatch.setattr(
            "linkedin_brain.synthesizer.translate_to_english",
            lambda *args, **kwargs: ("translated", 10),
        )
        profile = Profile(
            name="Jan",
            headline="Naglowek",
            location="Warszawa",
            about="Opis",
            slug="jan",
        )
        out = normalize_profile_text_to_english(
            profile,
            provider="openai",
            model="gpt-4o-mini",
            api_key="sk-test",
        )
        assert out.headline == "translated"
        assert out.location == "translated"
        assert out.about == "translated"

    def test_fallback_keeps_original_when_translation_fails(self, monkeypatch):
        monkeypatch.setattr(
            "linkedin_brain.synthesizer.build_shared_client",
            lambda provider, api_key, base_url: object(),
        )

        def _fail(*args, **kwargs):
            raise AIError("nope")

        monkeypatch.setattr(
            "linkedin_brain.synthesizer.translate_to_english",
            _fail,
        )
        profile = Profile(
            name="Jan",
            headline="Naglowek",
            location="Warszawa",
            about="Opis",
            slug="jan",
        )
        out = normalize_profile_text_to_english(
            profile,
            provider="openai",
            model="gpt-4o-mini",
            api_key="sk-test",
        )
        assert out.headline == "Naglowek"
        assert out.location == "Warszawa"
        assert out.about == "Opis"
