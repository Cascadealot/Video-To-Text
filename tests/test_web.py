"""Tests for the VTT web UI routes."""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from vtt import config
from vtt.web import create_app


@pytest.fixture(autouse=True)
def isolated_vtt_dir(tmp_path, monkeypatch):
    """Redirect VTT_DIR to a temp directory for each test."""
    vtt_dir = tmp_path / ".vtt"
    monkeypatch.setattr(config, "VTT_DIR", vtt_dir)
    return vtt_dir


@pytest.fixture
def output_dir(tmp_path):
    d = tmp_path / "output"
    d.mkdir()
    config.set_config("output_dir", str(d))
    return d


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


class TestIndex:
    def test_home_page(self, client):
        resp = client.get("/")
        assert resp.status_code == 200
        assert b"Video To Text" in resp.data

    def test_home_has_url_form(self, client):
        resp = client.get("/")
        assert b"Paste a YouTube" in resp.data
        assert b"Search for videos" in resp.data


class TestPreview:
    def test_empty_url_redirects(self, client):
        resp = client.post("/preview", data={"url": ""})
        assert resp.status_code == 302

    @patch("vtt.web.routes.get_video_metadata")
    def test_single_video_preview(self, mock_meta, client):
        mock_meta.return_value = {
            "title": "Test Video",
            "channel": "TestChannel",
            "duration_string": "5:00",
            "id": "abc123",
        }
        resp = client.post("/preview", data={"url": "https://www.youtube.com/watch?v=abc123"})
        assert resp.status_code == 200
        assert b"Test Video" in resp.data
        assert b"TestChannel" in resp.data
        assert b"Transcribe" in resp.data

    @patch("vtt.web.routes.get_playlist_urls")
    def test_playlist_preview(self, mock_playlist, client):
        mock_playlist.return_value = [
            {"url": "vid1", "title": "Video One"},
            {"url": "vid2", "title": "Video Two"},
        ]
        resp = client.post("/preview",
                           data={"url": "https://www.youtube.com/playlist?list=PLtest"})
        assert resp.status_code == 200
        assert b"Video One" in resp.data
        assert b"Video Two" in resp.data
        assert b"Select All" in resp.data


class TestSearch:
    def test_empty_query_redirects(self, client):
        resp = client.post("/search", data={"query": ""})
        assert resp.status_code == 302

    @patch("vtt.web.routes.search_youtube")
    def test_search_results(self, mock_search, client):
        mock_search.return_value = [
            {"id": "s1", "title": "Search Result 1"},
            {"id": "s2", "title": "Search Result 2"},
        ]
        resp = client.post("/search", data={"query": "test query"})
        assert resp.status_code == 200
        assert b"Search Result 1" in resp.data
        assert b"Search Result 2" in resp.data


class TestTranscribe:
    def test_no_urls_redirects(self, client):
        resp = client.post("/transcribe", data={})
        assert resp.status_code == 302

    def test_submit_job(self, client):
        resp = client.post("/transcribe", data={
            "urls": "https://www.youtube.com/watch?v=test1",
            "titles": "Test Video",
        })
        assert resp.status_code == 302
        assert "/status" in resp.headers["Location"]


class TestStatus:
    def test_status_page(self, client):
        resp = client.get("/status")
        assert resp.status_code == 200
        assert b"Job Status" in resp.data

    def test_api_jobs_empty(self, client):
        resp = client.get("/api/jobs")
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert data == []

    def test_api_jobs_after_submit(self, client):
        client.post("/transcribe", data={
            "urls": "https://www.youtube.com/watch?v=test1",
            "titles": "Test Video",
        })
        resp = client.get("/api/jobs")
        data = json.loads(resp.data)
        assert len(data) == 1
        assert data[0]["title"] == "Test Video"
        assert data[0]["status"] in ("pending", "running")


class TestHistory:
    def test_empty_history(self, client, output_dir):
        resp = client.get("/history")
        assert resp.status_code == 200
        assert b"No transcriptions yet" in resp.data

    def test_history_lists_files(self, client, output_dir):
        (output_dir / "VTT-10-Test-Video.md").write_text("# Test")
        resp = client.get("/history")
        assert resp.status_code == 200
        assert b"VTT-10-Test-Video.md" in resp.data

    def test_view_file(self, client, output_dir):
        (output_dir / "VTT-10-Test-Video.md").write_text("# Hello World")
        resp = client.get("/history/VTT-10-Test-Video.md")
        assert resp.status_code == 200
        assert b"Hello World" in resp.data

    def test_view_missing_file(self, client, output_dir):
        resp = client.get("/history/nonexistent.md")
        assert resp.status_code == 404

    def test_path_traversal_blocked(self, client, output_dir):
        resp = client.get("/history/../../etc/passwd")
        assert resp.status_code in (403, 404)


class TestConfig:
    def test_config_page(self, client):
        resp = client.get("/config")
        assert resp.status_code == 200
        assert b"Settings" in resp.data
        assert b"VTT" in resp.data

    def test_config_save(self, client):
        resp = client.post("/config", data={
            "output_dir": "/tmp/vtt-test",
            "prefix": "TEST",
            "model": "tiny",
            "start_number": "42",
        })
        assert resp.status_code == 302

        cfg = config.get_config()
        assert cfg["prefix"] == "TEST"
        assert cfg["model"] == "tiny"
        assert cfg["start_number"] == 42
