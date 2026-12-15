"""YouTube URL validation and canonical single-video normalization."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from app.config import ALLOWED_YOUTUBE_HOSTS

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class InvalidURLError(ValueError):
    """Raised when a submitted URL is not a valid single YouTube video link."""


def extract_video_id(raw_url: str) -> str:
    """Validate a YouTube URL and return its 11-character video ID."""
    url = (raw_url or "").strip()
    if not url:
        raise InvalidURLError("Please paste a YouTube video URL.")

    # Convenience: allow users pasting without scheme (e.g., youtu.be/abc...)
    if not url.startswith(("http://", "https://")) and (
        url.startswith(("youtube.com/", "www.youtube.com/", "m.youtube.com/", "youtu.be/", "music.youtube.com/"))
    ):
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise InvalidURLError("Only http:// and https:// YouTube links are supported.")

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YOUTUBE_HOSTS:
        raise InvalidURLError("Please enter a valid YouTube link (youtube.com or youtu.be).")

    video_id: str | None = None
    path_parts = [part for part in parsed.path.split("/") if part]

    if host in ("youtu.be", "www.youtu.be"):
        if path_parts:
            video_id = path_parts[0]
    else:
        if parsed.path == "/watch":
            qs = parse_qs(parsed.query)
            video_id = qs.get("v", [None])[0]
        elif len(path_parts) >= 2 and path_parts[0] in ("shorts", "embed", "live", "v"):
            video_id = path_parts[1]
        elif parsed.path == "/playlist":
            raise InvalidURLError(
                "Playlist-only links are not supported. Please paste an individual video URL."
            )

    if not video_id or not _VIDEO_ID_RE.match(video_id):
        raise InvalidURLError("Could not find a valid YouTube video ID in that URL.")

    return video_id


def normalize_youtube_url(raw_url: str) -> tuple[str, str]:
    """Validate and return (video_id, canonical_watch_url)."""
    video_id = extract_video_id(raw_url)
    return video_id, f"https://www.youtube.com/watch?v={video_id}"
