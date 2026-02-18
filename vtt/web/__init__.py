"""VTT Web UI -- Flask-based browser interface for video transcription."""

from flask import Flask

from vtt.web.jobs import JobQueue
from vtt.web.routes import bp


def create_app():
    app = Flask(__name__)
    app.config["JOB_QUEUE"] = JobQueue()
    app.register_blueprint(bp)
    return app


def main():
    app = create_app()
    app.run(debug=True, host="0.0.0.0", port=5000)
