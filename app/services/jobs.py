"""In-memory download job lifecycle manager, SSE broadcasting, and temp cleanup."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
import shutil
import threading
import time
import uuid

from app.config import JOB_TTL_SECONDS, MAX_CONCURRENT_DOWNLOADS, TEMP_DOWNLOADS_DIR
from app.schemas import DownloadRequest, JobStatusEvent
from app.services.downloader import DownloadCancelled, run_download_job
from app.services.extractor import ExtractionError


@dataclass
class DownloadJob:
    job_id: str
    temp_dir: Path
    status: str = "queued"
    percent: float = 0.0
    speed: str = "—"
    eta: str = "—"
    stage: str = "Queued..."
    filename: str | None = None
    file_path: Path | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    completed_at: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    subscribers: list[asyncio.Queue[JobStatusEvent]] = field(default_factory=list)
    cleaned: bool = False

    def to_event(self) -> JobStatusEvent:
        return JobStatusEvent(
            job_id=self.job_id,
            status=self.status,  # type: ignore[arg-type]
            percent=self.percent,
            speed=self.speed,
            eta=self.eta,
            stage=self.stage,
            filename=self.filename,
            error=self.error,
        )


def _safe_rmtree(path: Path) -> None:
    if not path.exists():
        return
    for _ in range(3):
        try:
            shutil.rmtree(path, ignore_errors=False)
            return
        except OSError:
            time.sleep(0.15)
    shutil.rmtree(path, ignore_errors=True)


def validate_job_id(job_id: str) -> str:
    """Ensure job_id is a canonical UUID to prevent path traversal."""
    try:
        parsed = uuid.UUID(job_id)
    except (ValueError, AttributeError) as exc:
        raise ValueError("Invalid job identifier.") from exc
    return str(parsed)


class JobManager:
    """Coordinates background yt-dlp jobs, SSE progress streams, and temp cleanup."""

    def __init__(self, temp_root: Path = TEMP_DOWNLOADS_DIR) -> None:
        self.temp_root = temp_root
        self._jobs: dict[str, DownloadJob] = {}
        self._lock = threading.Lock()
        self._executor: ThreadPoolExecutor | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def startup(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=MAX_CONCURRENT_DOWNLOADS,
                thread_name_prefix="tubefetch-dl",
            )

    def _ensure_executor(self) -> ThreadPoolExecutor:
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=MAX_CONCURRENT_DOWNLOADS,
                thread_name_prefix="tubefetch-dl",
            )
        return self._executor

    def _broadcast(self, job: DownloadJob) -> None:
        event = job.to_event()
        loop = self._loop
        if not loop or loop.is_closed():
            return

        def _push() -> None:
            for queue in list(job.subscribers):
                try:
                    queue.put_nowait(event)
                except asyncio.QueueFull:
                    pass

        loop.call_soon_threadsafe(_push)

    def create_job(self, request: DownloadRequest) -> DownloadJob:
        job_id = str(uuid.uuid4())
        temp_dir = self.temp_root / job_id
        job = DownloadJob(job_id=job_id, temp_dir=temp_dir)
        with self._lock:
            self._jobs[job_id] = job

        self._ensure_executor().submit(self._execute_job, job, request)
        return job

    def _execute_job(self, job: DownloadJob, request: DownloadRequest) -> None:
        def on_progress(status: str, percent: float, speed: str, eta: str, stage: str) -> None:
            if job.cancel_event.is_set():
                return
            job.status = status
            job.percent = percent
            job.speed = speed
            job.eta = eta
            job.stage = stage
            self._broadcast(job)

        try:
            file_path, filename = run_download_job(
                request=request,
                temp_dir=job.temp_dir,
                cancel_event=job.cancel_event,
                on_progress=on_progress,
            )
            if job.cancel_event.is_set():
                raise DownloadCancelled()

            job.file_path = file_path
            job.filename = filename
            job.status = "ready"
            job.percent = 100.0
            job.speed = "Complete"
            job.eta = "00:00"
            job.stage = "Ready — starting browser download..."
            job.completed_at = time.time()
            self._broadcast(job)

        except DownloadCancelled:
            job.status = "cancelled"
            job.stage = "Download cancelled."
            job.error = None
            job.completed_at = time.time()
            self.cleanup_job_files(job.job_id)
            self._broadcast(job)

        except ExtractionError as exc:
            job.status = "error"
            job.error = str(exc)
            job.stage = "Download failed."
            job.completed_at = time.time()
            self.cleanup_job_files(job.job_id)
            self._broadcast(job)

        except Exception as exc:
            job.status = "error"
            job.error = f"Unexpected error: {exc}"
            job.stage = "Download failed."
            job.completed_at = time.time()
            self.cleanup_job_files(job.job_id)
            self._broadcast(job)

    def get_job(self, job_id: str) -> DownloadJob | None:
        try:
            clean_id = validate_job_id(job_id)
        except ValueError:
            return None
        with self._lock:
            return self._jobs.get(clean_id)

    def subscribe(self, job: DownloadJob) -> asyncio.Queue[JobStatusEvent]:
        queue: asyncio.Queue[JobStatusEvent] = asyncio.Queue(maxsize=100)
        job.subscribers.append(queue)
        queue.put_nowait(job.to_event())
        return queue

    def unsubscribe(self, job: DownloadJob, queue: asyncio.Queue[JobStatusEvent]) -> None:
        if queue in job.subscribers:
            job.subscribers.remove(queue)

    def cancel_job(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        if not job:
            return False
        job.cancel_event.set()
        if job.status in ("queued", "preparing", "downloading", "merging"):
            job.status = "cancelled"
            job.stage = "Cancelling download..."
            job.completed_at = time.time()
            self._broadcast(job)
        self.cleanup_job_files(job.job_id)
        return True

    def cleanup_job_files(self, job_id: str) -> None:
        job = self.get_job(job_id)
        if not job:
            return
        _safe_rmtree(job.temp_dir)
        job.file_path = None
        job.cleaned = True

    def cleanup_stale_jobs(self, ttl_seconds: int = JOB_TTL_SECONDS) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            job_ids = list(self._jobs.keys())

        for job_id in job_ids:
            job = self.get_job(job_id)
            if not job:
                continue
            ref_time = job.completed_at or job.created_at
            is_terminal = job.status in ("ready", "cancelled", "error")
            if is_terminal and (now - ref_time) >= ttl_seconds:
                self.cleanup_job_files(job_id)
                with self._lock:
                    self._jobs.pop(job_id, None)
                removed += 1
        return removed

    def purge_all_temp_files(self) -> None:
        self.temp_root.mkdir(parents=True, exist_ok=True)
        for child in self.temp_root.iterdir():
            if child.is_dir():
                _safe_rmtree(child)
            else:
                try:
                    child.unlink(missing_ok=True)
                except OSError:
                    pass

    def shutdown(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                job.cancel_event.set()
        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._executor = None
        self.purge_all_temp_files()
