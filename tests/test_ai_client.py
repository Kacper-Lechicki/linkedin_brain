"""Tests for AI client — retry logic, cost estimation, provider checks."""

import errno

import pytest  # pylint: disable=import-error

from linkedin_brain.ai_client import (
    AIError,
    _is_retryable_error,
    _with_retry,
    estimate_cost,
    translate_to_english,
)


class TestEstimateCost:
    def test_openai(self):
        cost = estimate_cost("openai", 1_000_000)
        assert cost == pytest.approx(0.15, abs=0.01)

    def test_ollama_free(self):
        assert estimate_cost("ollama", 1_000_000) == 0.0

    def test_unknown_provider(self):
        assert estimate_cost("unknown", 1_000_000) == 0.0


class TestRetry:
    def test_success_first_try(self):
        result = _with_retry(lambda: ("content", 100))
        assert result == ("content", 100)

    def test_ai_error_not_retried(self):
        def fail():
            raise AIError("fatal")
        with pytest.raises(AIError, match="fatal"):
            _with_retry(fail)

    def test_non_retryable_fails_immediately(self):
        def fail():
            raise ValueError("bad input")
        with pytest.raises(AIError):
            _with_retry(fail)

    def test_retryable_eventually_succeeds(self):
        attempts = [0]

        def flaky():
            attempts[0] += 1
            if attempts[0] < 3:
                exc = OSError("Connection reset")
                exc.errno = errno.ECONNRESET
                raise exc
            return ("ok", 50)
        result = _with_retry(flaky)
        assert result == ("ok", 50)
        assert attempts[0] == 3


class TestIsRetryableError:
    def test_429_is_retryable(self):
        exc = Exception()
        exc.status_code = 429
        assert _is_retryable_error(exc) is True

    def test_400_is_not_retryable(self):
        exc = Exception()
        exc.status_code = 400
        assert _is_retryable_error(exc) is False

    def test_timeout_string_in_error(self):
        exc = Exception("502 Bad Gateway")
        assert _is_retryable_error(exc) is True


class TestTranslateToEnglish:
    def test_uses_generate_and_returns_trimmed_text(self, monkeypatch):
        monkeypatch.setattr(
            "linkedin_brain.ai_client.generate",
            lambda **kwargs: ("  Hello world  ", 42),
        )
        out, tokens = translate_to_english(
            provider="openai",
            model="gpt-4o-mini",
            api_key="sk-test",
            text="Czesc swiecie",
        )
        assert out == "Hello world"
        assert tokens == 42

    def test_empty_text_short_circuit(self):
        out, tokens = translate_to_english(
            provider="openai",
            model="gpt-4o-mini",
            api_key="sk-test",
            text=" ",
        )
        assert out == ""
        assert tokens == 0
