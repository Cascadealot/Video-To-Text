"""Tests for transcription formatting logic."""

from ctt.transcriber import format_transcript, build_markdown


class TestFormatTranscript:
    def test_empty_segments(self):
        assert format_transcript([]) == ""

    def test_single_segment(self):
        segments = [{"text": " Hello world. ", "start": 0.0, "end": 2.0}]
        assert format_transcript(segments) == "Hello world."

    def test_paragraph_break_on_gap(self):
        segments = [
            {"text": "First sentence.", "start": 0.0, "end": 2.0},
            {"text": "Second sentence.", "start": 5.0, "end": 7.0},
        ]
        result = format_transcript(segments, gap_threshold=2.0)
        assert "First sentence." in result
        assert "Second sentence." in result
        assert "\n\n" in result

    def test_no_break_on_small_gap(self):
        segments = [
            {"text": "First.", "start": 0.0, "end": 2.0},
            {"text": "Second.", "start": 2.5, "end": 4.0},
        ]
        result = format_transcript(segments, gap_threshold=2.0)
        assert result == "First. Second."

    def test_empty_text_segments_skipped(self):
        segments = [
            {"text": "Hello.", "start": 0.0, "end": 1.0},
            {"text": "  ", "start": 1.0, "end": 2.0},
            {"text": "World.", "start": 2.0, "end": 3.0},
        ]
        result = format_transcript(segments)
        assert "Hello." in result
        assert "World." in result


class TestBuildMarkdown:
    def test_contains_all_fields(self):
        md = build_markdown(
            title="Test Video",
            url="https://youtube.com/watch?v=test",
            channel="TestChannel",
            date="2024-01-15",
            duration="10:30",
            transcript_text="This is the transcript.",
        )
        assert "# Test Video" in md
        assert "https://youtube.com/watch?v=test" in md
        assert "TestChannel" in md
        assert "2024-01-15" in md
        assert "10:30" in md
        assert "This is the transcript." in md
        assert "---" in md
