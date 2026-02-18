"""Integration tests for CTT.

These tests require network access and external tools (yt-dlp, whisper, ffmpeg).
Mark with @pytest.mark.integration so they can be skipped in CI.
"""

import pytest
from click.testing import CliRunner

from ctt import config
from ctt.cli import cli


@pytest.fixture(autouse=True)
def isolated_ctt_dir(tmp_path, monkeypatch):
    """Redirect CTT_DIR and output to temp for isolation."""
    ctt_dir = tmp_path / ".ctt"
    monkeypatch.setattr(config, "CTT_DIR", ctt_dir)
    return tmp_path


@pytest.mark.integration
class TestTranscribeCommand:
    def test_transcribe_short_video(self, isolated_ctt_dir):
        """Transcribe a short public domain video end-to-end."""
        runner = CliRunner()
        output_dir = str(isolated_ctt_dir / "output")
        result = runner.invoke(cli, [
            "transcribe",
            "https://www.youtube.com/watch?v=jNQXAC9IVRw",  # "Me at the zoo" (18s)
            "--model", "tiny",
            "--output", output_dir,
        ])
        assert result.exit_code == 0
        assert "Saved:" in result.output

    def test_duplicate_detection(self, isolated_ctt_dir):
        """Same video twice should be skipped the second time."""
        runner = CliRunner()
        output_dir = str(isolated_ctt_dir / "output")
        args = [
            "transcribe",
            "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "--model", "tiny",
            "--output", output_dir,
        ]
        runner.invoke(cli, args)
        result = runner.invoke(cli, args)
        assert "already transcribed" in result.output.lower()


@pytest.mark.integration
class TestConfigCommand:
    def test_config_show(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["config", "show"])
        assert result.exit_code == 0
        assert "prefix" in result.output
        assert "model" in result.output

    def test_config_set(self):
        runner = CliRunner()
        runner.invoke(cli, ["config", "set", "prefix", "AI"])
        result = runner.invoke(cli, ["config", "show"])
        assert "AI" in result.output


class TestScheduleCommand:
    def test_schedule_add_and_list(self, isolated_ctt_dir):
        runner = CliRunner()
        result = runner.invoke(cli, ["schedule", "add", "--query", "AI agents"])
        assert result.exit_code == 0
        assert "Added" in result.output

        result = runner.invoke(cli, ["schedule", "list"])
        assert "AI agents" in result.output

    def test_schedule_remove(self, isolated_ctt_dir):
        runner = CliRunner()
        runner.invoke(cli, ["schedule", "add", "--query", "test"])
        result = runner.invoke(cli, ["schedule", "remove", "1"])
        assert "Removed" in result.output

        result = runner.invoke(cli, ["schedule", "list"])
        assert "No scheduled searches" in result.output
