"""Background job queue for web UI transcription.

Single daemon worker thread processes jobs sequentially via queue.Queue.
Job state is in-memory (suitable for single-user local tool).
"""

import threading
import queue
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum

import click

from vtt.transcriber import transcribe_video


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Job:
    id: str
    url: str
    title: str
    status: JobStatus = JobStatus.PENDING
    progress: list = field(default_factory=list)
    output_path: str | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)

    def to_dict(self):
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "status": self.status.value,
            "progress": self.progress,
            "output_path": self.output_path,
            "error": self.error,
        }


class JobQueue:
    def __init__(self):
        self._queue = queue.Queue()
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def submit(self, url: str, title: str, model: str | None = None,
               output_dir: str | None = None, prefix: str | None = None) -> Job:
        job = Job(id=uuid.uuid4().hex[:8], url=url, title=title)
        with self._lock:
            self._jobs[job.id] = job
        self._queue.put((job, model, output_dir, prefix))
        return job

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def all_jobs(self) -> list[dict]:
        with self._lock:
            return [j.to_dict() for j in reversed(list(self._jobs.values()))]

    def _run(self):
        while True:
            job, model, output_dir, prefix = self._queue.get()
            job.status = JobStatus.RUNNING
            try:
                self._execute(job, model, output_dir, prefix)
            except Exception as e:
                job.status = JobStatus.FAILED
                job.error = str(e)
            finally:
                self._queue.task_done()

    def _execute(self, job: Job, model, output_dir, prefix):
        original_echo = click.echo

        def capture_echo(message=None, **kwargs):
            if message:
                msg = str(message).strip()
                if msg:
                    job.progress.append(msg)

        click.echo = capture_echo
        try:
            path = transcribe_video(
                job.url,
                model=model,
                output_dir=output_dir,
                prefix=prefix,
                skip_duplicate=False,
            )
        finally:
            click.echo = original_echo

        if path:
            job.status = JobStatus.DONE
            job.output_path = path
        else:
            job.status = JobStatus.FAILED
            job.error = "Transcription returned no output"
