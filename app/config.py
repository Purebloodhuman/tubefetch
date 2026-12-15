"""Application configuration and runtime environment checks."""

from __future__ import annotations

import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
TEMP_DOWNLOADS_DIR = BASE_DIR / "temp_downloads"

# Concurrency & cleanup policy
MAX_CONCURRENT_DOWNLOADS = 3
JOB_TTL_SECONDS = 30 * 60          # 30 minutes for abandoned jobs
CLEANUP_INTERVAL_SECONDS = 10 * 60  # Sweep every 10 minutes

# Host allowlist for YouTube URLs (localhost SSRF hygiene)
ALLOWED_YOUTUBE_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
})


def get_ffmpeg_path() -> str | None:
    """Return the path to the ffmpeg executable if available on PATH."""
    return shutil.which("ffmpeg")
