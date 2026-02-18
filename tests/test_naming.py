"""Tests for file naming and title sanitization."""

from vtt.naming import sanitize_title


class TestSanitizeTitle:
    def test_basic_title(self):
        assert sanitize_title("Hello World") == "Hello-World"

    def test_special_characters(self):
        assert sanitize_title("What's Up? (2024)") == "Whats-Up-2024"

    def test_multiple_spaces(self):
        assert sanitize_title("A   B   C") == "A-B-C"

    def test_leading_trailing_special(self):
        assert sanitize_title("---Hello---") == "Hello"

    def test_truncation(self):
        long_title = "A" * 80
        result = sanitize_title(long_title, max_length=60)
        assert len(result) <= 60

    def test_truncation_no_trailing_hyphen(self):
        # Title that would have a hyphen at the truncation boundary
        title = "A" * 59 + " B"
        result = sanitize_title(title, max_length=60)
        assert not result.endswith("-")

    def test_empty_title(self):
        assert sanitize_title("") == ""

    def test_unicode_stripped(self):
        assert sanitize_title("Buddhist Wisdom") == "Buddhist-Wisdom"

    def test_real_world_title(self):
        result = sanitize_title("The OpenClaw Saga - Episode 1: A New Beginning!")
        assert result == "The-OpenClaw-Saga-Episode-1-A-New-Beginning"

    def test_numbers_preserved(self):
        assert sanitize_title("Video 123 Test") == "Video-123-Test"
