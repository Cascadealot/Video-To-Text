# CTT (Content-To-Text)

Universal content ingestion and knowledge management tool.
Transcribe, capture, and connect content from YouTube, Reddit, podcasts, articles, and more.
Two interfaces: CLI (`ctt`) and Flask web UI (`ctt-web`).

## Architecture

```
ctt/
  __init__.py          # Package version (__version__ = "0.1.0")
  cli.py               # Click CLI: ctt transcribe, ctt ingest, ctt search, ctt schedule, ctt config, ctt migrate
  config.py            # Persistent config/state in ~/.ctt/ (JSON files)
  transcriber.py       # Core YouTube pipeline: metadata → download → whisper → markdown
  playlist.py          # Playlist enumeration + sequential transcription
  scheduler.py         # YouTube search, channel fetch, scheduled auto-transcription
  naming.py            # Filename sanitization: {PREFIX}-{NUMBER}-{Title}.md
  db.py                # Knowledge database (SQLite + sqlite-vec): items, edges, embeddings, FTS, activity log
  pipeline.py          # Universal ingest pipeline: source detection → fetch → store → embed → connect → log
  knowledge.py         # Agent-facing API: search, annotate, connect, disconnect, graph
  embedding.py         # Vector embedding generation (sentence-transformers, 384 dims)
  migrate.py           # VTT (~/.vtt/) → CTT (~/.ctt/) migration utility
  sources/
    __init__.py        # Source registry + detection order
    base.py            # ContentSource ABC + ContentMetadata dataclass
    youtube.py         # YouTube (yt-dlp + Whisper)
    reddit.py          # Reddit (public JSON API)
    article.py         # Web articles (trafilatura)
    podcast.py         # Podcasts (feedparser + Whisper)
  web/
    __init__.py        # Flask app factory (create_app) + ctt-web entry point
    routes.py          # All route handlers (Blueprint "ctt")
    jobs.py            # Background job queue (daemon thread + queue.Queue)
    templates/         # Jinja2 templates (base, index, preview, status, history, config, knowledge, item)
    static/            # style.css (Pico CSS) + app.js (AJAX polling, checkbox toggles)
tests/
  test_config.py       # Config/state/history/searches unit tests
  test_naming.py       # Title sanitization unit tests
  test_transcriber.py  # Format/markdown unit tests
  test_db.py           # Knowledge database CRUD, FTS, embeddings (38 tests)
  test_pipeline.py     # Ingest pipeline tests (14 tests)
  test_knowledge.py    # Agent API tests (27 tests)
  test_web.py          # Flask route tests with test client (31 tests, all mocked)
  test_integration.py  # End-to-end CLI tests (marked @pytest.mark.integration, needs network)
  test_sources/
    test_youtube.py    # YouTube source plugin tests
    test_reddit.py     # Reddit source plugin tests
    test_article.py    # Article source plugin tests
    test_podcast.py    # Podcast source plugin tests
    test_registry.py   # Source detection/registry tests
```

## Key Design Decisions

- **Source plugin architecture**: Abstract ContentSource base class. Sources auto-detected in order: YouTube → Reddit → Podcast → Article (fallback).
- **Knowledge database**: SQLite + sqlite-vec at ~/.ctt/knowledge.db. Items, vector embeddings, edges (connections), FTS5 full-text search, activity log (provenance).
- **Auto-similarity**: On ingest, embeddings are generated and compared to existing items. High-similarity edges created automatically across sources.
- **Agent API**: Knowledge class provides search (hybrid FTS + vector + connection boost), annotate, connect, disconnect, graph data.
- **Sequential Whisper processing**: CPU-bound, never parallel. Web UI uses a single daemon worker thread with queue.Queue.
- **Progress capture in web UI**: Monkeypatches `click.echo` during transcription to route messages to the Job object.
- **Config at ~/.ctt/**: config.json, state.json, history.json, searches.json. All JSON. Tests isolate via monkeypatching CTT_DIR.
- **Pico CSS**: Single CDN link, no npm/build step. Semantic HTML gets clean styling for free.
- **vis-network**: CDN-loaded graph visualization on item detail page.
- **Backward compatibility**: `vtt` and `vtt-web` entry points still work (aliases to ctt). `ctt migrate` moves data from ~/.vtt/ to ~/.ctt/.

## Persistent State (~/.ctt/)

| File | Contents |
|---|---|
| config.json | output_dir, prefix, model, start_number, cookies_from_browser |
| state.json | counter (auto-incrementing file number) |
| history.json | Array of transcribed content IDs |
| searches.json | Scheduled search configs (type + value) |
| knowledge.db | SQLite knowledge database (items, embeddings, edges, activity) |

Defaults: output_dir=~/Documents, prefix=CTT, model=small, start_number=10

## Web UI Routes

| Route | Method | Purpose |
|---|---|---|
| / | GET | Home -- URL input + YouTube search |
| /preview | POST | Fetch metadata, show content info or playlist |
| /search | POST | YouTube search results |
| /transcribe | POST | Queue selected content as background jobs |
| /status | GET | Live job queue (polls /api/jobs every 3s) |
| /api/jobs | GET | JSON job status for AJAX |
| /knowledge | GET | Browse/search knowledge base with source filters |
| /knowledge/<id> | GET | Item detail: content, graph, connections, activity log |
| /knowledge/connect | POST | Create edge between items |
| /knowledge/annotate | POST | Add annotation to item |
| /knowledge/disconnect | POST | Remove edge |
| /api/knowledge/search | GET | JSON knowledge search API |
| /api/knowledge/<id>/graph | GET | JSON graph data for vis-network |
| /history | GET | List completed transcription files |
| /history/<filename> | GET | View a specific transcript |
| /config | GET/POST | View/save settings |

## External Dependencies

- **yt-dlp**: YouTube download + metadata extraction (subprocess calls)
- **openai-whisper**: Speech-to-text (loads model in-process)
- **click**: CLI framework
- **flask**: Web UI
- **sqlite-vec**: Vector similarity search extension for SQLite
- **sentence-transformers**: Text embedding (all-MiniLM-L6-v2, 384 dims)
- **trafilatura**: Web article content extraction
- **feedparser**: RSS/Atom podcast feed parsing

## Entry Points (pyproject.toml)

- `ctt` → `ctt.cli:cli` (Click CLI)
- `ctt-web` → `ctt.web:main` (Flask server on 0.0.0.0:5000)
- `vtt` → `ctt.cli:cli` (backward-compat alias)
- `vtt-web` → `ctt.web:main` (backward-compat alias)

## Running Tests

```bash
# Unit tests only (fast, no network)
python3 -m pytest tests/ --ignore=tests/test_integration.py -v

# All tests including integration (needs network + yt-dlp + whisper)
python3 -m pytest tests/ -v
```

## Development Notes

- Install editable: `pip install -e . --break-system-packages`
- Tests isolate config via monkeypatching `config.CTT_DIR` to tmp_path
- Web tests mock `get_video_metadata`, `get_playlist_urls`, `search_youtube` to avoid network calls
- The transcriber uses `click.echo` for all user-facing output -- the web UI captures this via monkeypatch
- GitHub repo: https://github.com/Cascadealot/Video-To-Text
