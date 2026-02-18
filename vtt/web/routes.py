"""Flask route handlers for the VTT web UI."""

from pathlib import Path

from flask import Blueprint, render_template, request, redirect, url_for, jsonify, abort

from vtt.config import get_config, set_config, is_already_transcribed
from vtt.transcriber import get_video_metadata
from vtt.playlist import get_playlist_urls, is_playlist_url
from vtt.scheduler import search_youtube

bp = Blueprint("vtt", __name__)


def _get_job_queue():
    from flask import current_app
    return current_app.config["JOB_QUEUE"]


@bp.route("/")
def index():
    return render_template("index.html")


@bp.route("/preview", methods=["POST"])
def preview():
    url = request.form.get("url", "").strip()
    if not url:
        return redirect(url_for("vtt.index"))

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
                               playlist_url=url)

    meta = get_video_metadata(url)
    video_id = meta.get("id", "")
    meta["url"] = url
    meta["thumbnail"] = f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg" if video_id else ""
    meta["transcribed"] = is_already_transcribed(video_id) if video_id else False
    return render_template("preview.html", playlist=False, video=meta)


@bp.route("/search", methods=["POST"])
def search():
    query = request.form.get("query", "").strip()
    if not query:
        return redirect(url_for("vtt.index"))

    results = search_youtube(query, max_results=10)
    for entry in results:
        entry["url"] = f"https://www.youtube.com/watch?v={entry['id']}"
        entry["thumbnail"] = f"https://i.ytimg.com/vi/{entry['id']}/mqdefault.jpg"
        entry["transcribed"] = is_already_transcribed(entry["id"])
    return render_template("preview.html", playlist=True, entries=results,
                           search_query=query)


@bp.route("/transcribe", methods=["POST"])
def transcribe():
    urls = request.form.getlist("urls")
    titles = request.form.getlist("titles")
    if not urls:
        return redirect(url_for("vtt.index"))

    cfg = get_config()
    jq = _get_job_queue()
    for url, title in zip(urls, titles):
        jq.submit(url, title, model=cfg["model"],
                  output_dir=cfg["output_dir"], prefix=cfg["prefix"])

    return redirect(url_for("vtt.status"))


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
        prefix = cfg["prefix"]
        for f in sorted(output_dir.glob(f"{prefix}-*.md"), reverse=True):
            files.append({"name": f.name, "size": f.stat().st_size,
                          "modified": f.stat().st_mtime})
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
    for key in ("output_dir", "prefix", "model", "start_number"):
        value = request.form.get(key)
        if value is not None:
            set_config(key, value)
    return redirect(url_for("vtt.config_page"))
