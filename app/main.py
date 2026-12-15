"""FastAPI entry point, API routes, SSE progress streaming, and static hosting."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
import yt_dlp

from app.config import CLEANUP_INTERVAL_SECONDS, STATIC_DIR, get_ffmpeg_path
from app.schemas import (
    DownloadRequest,
    DownloadStartResponse,
    HealthResponse,
    InfoRequest,
    VideoInfoResponse,
)
from app.services.extractor import ExtractionError, fetch_video_info
from app.services.jobs import JobManager
from app.services.validator import InvalidURLError, normalize_youtube_url
from app.utils.filenames import build_content_disposition

job_manager = JobManager()


async def _periodic_cleanup() -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        job_manager.cleanup_stale_jobs()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    job_manager.startup(asyncio.get_running_loop())
    job_manager.purge_all_temp_files()
    sweeper = asyncio.create_task(_periodic_cleanup())
    try:
        yield
    finally:
        sweeper.cancel()
        try:
            await sweeper
        except asyncio.CancelledError:
            pass
        job_manager.shutdown()


app = FastAPI(
    title="TubeFetch",
    description="Local YouTube video, audio, and subtitle downloader",
    version="1.0.0",
    lifespan=lifespan,
)

STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(index_path)


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    ffmpeg = get_ffmpeg_path()
    return HealthResponse(
        status="ok",
        yt_dlp_version=getattr(yt_dlp.version, "__version__", "unknown"),
        ffmpeg_available=bool(ffmpeg),
        ffmpeg_path=ffmpeg,
    )


@app.post("/api/info", response_model=VideoInfoResponse)
async def get_video_info(payload: InfoRequest) -> VideoInfoResponse:
    try:
        return await asyncio.to_thread(fetch_video_info, payload.url)
    except InvalidURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/download", response_model=DownloadStartResponse)
async def start_download(payload: DownloadRequest) -> DownloadStartResponse:
    try:
        normalize_youtube_url(payload.url)
    except InvalidURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.mode == "subtitle" and not (payload.subtitle_lang or "").strip():
        raise HTTPException(status_code=400, detail="Please select a subtitle language.")

    job = job_manager.create_job(payload)
    return DownloadStartResponse(job_id=job.job_id)


@app.get("/api/progress/{job_id}")
async def stream_progress(job_id: str, request: Request) -> StreamingResponse:
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found.")

    queue = job_manager.subscribe(job)

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue

                yield f"data: {event.model_dump_json()}\n\n"
                if event.status in ("ready", "cancelled", "error"):
                    break
        finally:
            job_manager.unsubscribe(job, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/download/{job_id}/file")
async def download_file(job_id: str) -> FileResponse:
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Download job not found.")
    if job.status != "ready" or not job.file_path or not job.file_path.exists():
        raise HTTPException(
            status_code=409,
            detail="File is not ready or has already been downloaded and cleaned up.",
        )

    filename = job.filename or job.file_path.name
    headers = {
        "Content-Disposition": build_content_disposition(filename),
        "Cache-Control": "no-store",
    }
    return FileResponse(
        path=job.file_path,
        media_type="application/octet-stream",
        headers=headers,
        background=BackgroundTask(job_manager.cleanup_job_files, job.job_id),
    )


@app.delete("/api/download/{job_id}")
async def cancel_download(job_id: str) -> dict[str, bool]:
    cancelled = job_manager.cancel_job(job_id)
    if not cancelled:
        raise HTTPException(status_code=404, detail="Download job not found.")
    return {"cancelled": True}
