"""Flask route handlers for the CTT web UI."""

from pathlib import Path

from flask import Blueprint, render_template, request, redirect, url_for, jsonify, abort

from ctt.config import get_config, set_config, is_already_transcribed
from ctt.transcriber import get_video_metadata
from ctt.playlist import get_playlist_urls, is_playlist_url
from ctt.scheduler import search_youtube

bp = Blueprint("ctt", __name__)


def _get_job_queue():
    from flask import current_app
    return current_app.config["JOB_QUEUE"]


def _detect_source_type(url):
    """Detect the content source type for a URL."""
    try:
        from ctt.sources import detect_source
        source = detect_source(url)
        return source.name if source else "unknown"
    except Exception:
        return "unknown"


@bp.route("/")
def index():
    return render_template("index.html")


@bp.route("/preview", methods=["POST"])
def preview():
    url = request.form.get("url", "").strip()
    if not url:
        return redirect(url_for("ctt.index"))

    source_type = _detect_source_type(url)

    if is_playlist_url(url):
        entries = get_playlist_urls(url)
        for entry in entries:
            vid_url = entry["url"]
            if not vid_url.startswith("http"):
                entry["id"] = vid_url
                entry["url"] = f"https://www.youtube.com/watch?v={vid_url}"
                entry["thumbnail"] = f"https://i.ytimg.com/vi/{vid_url}/mqdefault.jpg"
            else:
                entry["id"] = vid_url.split("v=")[-1].split("&")[0] if "v=" in vid_url else vid_url
                entry["thumbnail"] = f"https://i.ytimg.com/vi/{entry['id']}/mqdefault.jpg"
            entry["transcribed"] = is_already_transcribed(entry["id"])
        return render_template("preview.html", playlist=True, entries=entries,
                               playlist_url=url, source_type=source_type)

    # Non-playlist: try CTT source metadata first, fall back to yt-dlp
    if source_type != "youtube":
        return _preview_generic(url, source_type)

    meta = get_video_metadata(url)
    video_id = meta.get("id", "")
    meta["url"] = url
    meta["thumbnail"] = f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg" if video_id else ""
    meta["transcribed"] = is_already_transcribed(video_id) if video_id else False
    return render_template("preview.html", playlist=False, video=meta,
                           source_type=source_type)


def _preview_generic(url, source_type):
    """Preview for non-YouTube sources using CTT pipeline."""
    try:
        from ctt.sources import detect_source
        source = detect_source(url)
        if source:
            meta = source.get_metadata(url)
            video = {
                "url": url,
                "title": meta.title,
                "channel": meta.author,
                "duration_string": meta.duration or "",
                "id": meta.source_id,
                "thumbnail": meta.thumbnail or "",
                "transcribed": False,
            }
            return render_template("preview.html", playlist=False, video=video,
                                   source_type=source_type)
    except Exception:
        pass

    # Fallback: minimal preview
    video = {
        "url": url, "title": url, "channel": "", "duration_string": "",
        "id": "", "thumbnail": "", "transcribed": False,
    }
    return render_template("preview.html", playlist=False, video=video,
                           source_type=source_type)


@bp.route("/search", methods=["POST"])
def search():
    query = request.form.get("query", "").strip()
    if not query:
        return redirect(url_for("ctt.index"))

    results = search_youtube(query, max_results=10)
    for entry in results:
        entry["url"] = f"https://www.youtube.com/watch?v={entry['id']}"
        entry["thumbnail"] = f"https://i.ytimg.com/vi/{entry['id']}/mqdefault.jpg"
        entry["transcribed"] = is_already_transcribed(entry["id"])
    return render_template("preview.html", playlist=True, entries=results,
                           search_query=query, source_type="youtube")


@bp.route("/transcribe", methods=["POST"])
def transcribe():
    urls = request.form.getlist("urls")
    titles = request.form.getlist("titles")
    if not urls:
        return redirect(url_for("ctt.index"))

    cfg = get_config()
    jq = _get_job_queue()
    cookies = cfg.get("cookies_from_browser") or None
    for url, title in zip(urls, titles):
        source_type = _detect_source_type(url)
        jq.submit(url, title, model=cfg["model"],
                  output_dir=cfg["output_dir"], prefix=cfg["prefix"],
                  cookies_from_browser=cookies, source_type=source_type)

    return redirect(url_for("ctt.status"))


@bp.route("/status")
def status():
    return render_template("status.html")


@bp.route("/api/jobs")
def api_jobs():
    jq = _get_job_queue()
    return jsonify(jq.all_jobs())


@bp.route("/history")
def history():
    cfg = get_config()
    output_dir = Path(cfg["output_dir"])
    files = []
    if output_dir.exists():
        # Show files with any known prefix (CTT, VTT, or custom)
        for pattern in (f"{cfg['prefix']}-*.md", "VTT-*.md", "CTT-*.md"):
            for f in output_dir.glob(pattern):
                if not any(existing["name"] == f.name for existing in files):
                    files.append({"name": f.name, "size": f.stat().st_size,
                                  "modified": f.stat().st_mtime})
        files.sort(key=lambda x: x["modified"], reverse=True)
    return render_template("history.html", files=files)


@bp.route("/history/<filename>")
def view_file(filename):
    cfg = get_config()
    filepath = Path(cfg["output_dir"]) / filename
    if not filepath.exists() or not filepath.is_file():
        abort(404)
    # Prevent path traversal
    if filepath.resolve().parent != Path(cfg["output_dir"]).resolve():
        abort(403)
    content = filepath.read_text()
    return render_template("history.html", viewing=filename, content=content)


@bp.route("/config")
def config_page():
    cfg = get_config()
    return render_template("config.html", config=cfg)


@bp.route("/config", methods=["POST"])
def config_save():
    for key in ("output_dir", "prefix", "model", "start_number", "cookies_from_browser"):
        value = request.form.get(key)
        if value is not None:
            set_config(key, value)
    return redirect(url_for("ctt.config_page"))


# ---------------------------------------------------------------------------
# Knowledge browser
# ---------------------------------------------------------------------------

def _get_knowledge():
    """Get a Knowledge instance backed by the default CTT database."""
    from ctt.knowledge import Knowledge
    from ctt import db
    return Knowledge(conn=db.get_db())


@bp.route("/knowledge")
def knowledge_page():
    query = request.args.get("q", "").strip()
    source_filter = request.args.get("source", "").strip() or None
    source_types = ["youtube", "reddit", "article", "podcast"]

    try:
        kb = _get_knowledge()
        if query:
            items = kb.search(query)
            if source_filter:
                items = [i for i in items if i.get("source") == source_filter]
        else:
            items = kb.list_items(source=source_filter, limit=100)
            for item in items:
                edges = kb.get_connections(item["id"])
                item["connection_count"] = len(edges)
    except Exception:
        items = []

    return render_template("knowledge.html", items=items, query=query,
                           source_filter=source_filter, source_types=source_types)


@bp.route("/knowledge/<item_id>")
def knowledge_item(item_id):
    try:
        kb = _get_knowledge()
        item = kb.get_item(item_id)
    except Exception:
        item = None

    if not item:
        abort(404)

    connections = kb.get_connections(item_id)
    activity = kb.get_activity(item_id)

    return render_template("item.html", item=item,
                           connections=connections, activity=activity)


@bp.route("/api/knowledge/search")
def api_knowledge_search():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify([])
    try:
        kb = _get_knowledge()
        results = kb.search(query)
        return jsonify(results)
    except Exception:
        return jsonify([])


@bp.route("/api/knowledge/<item_id>/graph")
def api_knowledge_graph(item_id):
    depth = request.args.get("depth", 2, type=int)
    try:
        kb = _get_knowledge()
        return jsonify(kb.get_graph(item_id, depth=min(depth, 3)))
    except Exception:
        return jsonify({"nodes": [], "edges": []})


@bp.route("/knowledge/connect", methods=["POST"])
def knowledge_connect():
    source_id = request.form.get("source_id", "").strip()
    target_id = request.form.get("target_id", "").strip()
    relation = request.form.get("relation", "").strip()
    reason = request.form.get("reason", "").strip() or None

    if not source_id or not target_id or not relation:
        return redirect(url_for("ctt.knowledge_page"))

    try:
        kb = _get_knowledge()
        kb.connect(source_id, target_id, relation, reason=reason, actor="user")
    except Exception:
        pass

    return redirect(url_for("ctt.knowledge_item", item_id=source_id))


@bp.route("/knowledge/annotate", methods=["POST"])
def knowledge_annotate():
    item_id = request.form.get("item_id", "").strip()
    note = request.form.get("note", "").strip()

    if not item_id or not note:
        return redirect(url_for("ctt.knowledge_page"))

    try:
        kb = _get_knowledge()
        kb.annotate(item_id, note, actor="user")
    except Exception:
        pass

    return redirect(url_for("ctt.knowledge_item", item_id=item_id))


@bp.route("/knowledge/disconnect", methods=["POST"])
def knowledge_disconnect():
    edge_id = request.form.get("edge_id", "")
    return_to = request.form.get("return_to", "").strip()

    try:
        edge_id = int(edge_id)
        kb = _get_knowledge()
        kb.disconnect(edge_id, actor="user")
    except Exception:
        pass

    if return_to:
        return redirect(url_for("ctt.knowledge_item", item_id=return_to))
    return redirect(url_for("ctt.knowledge_page"))
