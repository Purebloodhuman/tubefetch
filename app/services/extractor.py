"""YouTube metadata, video quality, and subtitle extraction via yt-dlp."""

from __future__ import annotations

from typing import Any

import yt_dlp

from app.schemas import SubtitleTrack, SubtitlesInfo, VideoInfoResponse, VideoQualityOption
from app.services.validator import normalize_youtube_url

_QUALITY_TIERS = (2160, 1440, 1080, 720, 480, 360, 240, 144)

_LANGUAGE_NAMES = {
    "en": "English",
    "en-US": "English (US)",
    "en-GB": "English (UK)",
    "en-orig": "English (Original)",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "ko": "Korean",
    "zh-Hans": "Chinese (Simplified)",
    "zh-Hant": "Chinese (Traditional)",
    "zh-CN": "Chinese (Simplified)",
    "zh-TW": "Chinese (Traditional)",
    "pt": "Portuguese",
    "pt-BR": "Portuguese (Brazil)",
    "ru": "Russian",
    "ar": "Arabic",
    "hi": "Hindi",
    "it": "Italian",
    "vi": "Vietnamese",
    "th": "Thai",
    "id": "Indonesian",
    "ms": "Malay",
    "tr": "Turkish",
    "pl": "Polish",
    "nl": "Dutch",
}


class ExtractionError(RuntimeError):
    """User-friendly media extraction error."""


def map_ytdlp_error(exc: Exception) -> str:
    """Translate raw yt-dlp exceptions into clear, actionable messages."""
    raw = str(exc)
    lower = raw.lower()

    if "private video" in lower:
        return "This video is private and cannot be downloaded."
    if "members-only" in lower or "join this channel" in lower:
        return "This video is restricted to channel members."
    if "sign in to confirm your age" in lower or "age-restricted" in lower:
        return "This video is age-restricted and requires YouTube authentication."
    if "sign in to confirm you" in lower or "not a bot" in lower:
        return (
            "YouTube requested bot verification for this request. "
            "Try again shortly or update yt-dlp (pip install -U yt-dlp)."
        )
    if "video unavailable" in lower or "has been removed" in lower or "deleted" in lower:
        return "This video is unavailable or has been removed from YouTube."
    if "not available in your country" in lower or "geo" in lower:
        return "This video is region-locked and not available from your location."
    if "live event will begin" in lower or "premieres in" in lower:
        return "This livestream or premiere has not started yet."
    if "ffmpeg" in lower and ("not installed" in lower or "not found" in lower):
        return "FFmpeg was not found on PATH. Please install FFmpeg to merge or convert media."
    if "http error 429" in lower or "too many requests" in lower:
        return "YouTube temporarily rate-limited requests. Please wait a moment and try again."

    # Strip noisy yt-dlp prefix
    cleaned = raw.replace("ERROR:", "").strip()
    return cleaned or "Failed to extract video information from YouTube."


def _format_duration(seconds: int | None) -> str:
    if seconds is None or seconds < 0:
        return "0:00"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _format_upload_date(raw_date: str | None) -> str | None:
    if raw_date and len(raw_date) == 8 and raw_date.isdigit():
        return f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
    return raw_date


def _quality_tag(height: int) -> str:
    if height >= 2160:
        return "4K"
    if height >= 1440:
        return "2K"
    if height >= 1080:
        return "FHD"
    if height >= 720:
        return "HD"
    return "SD"


def _estimate_stream_bytes(fmt: dict[str, Any], duration: int | None) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    tbr = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr")
    if isinstance(tbr, (int, float)) and tbr > 0 and duration and duration > 0:
        return int((tbr * 1000 / 8) * duration)
    return None


def _pick_best_audio_bytes(formats: list[dict[str, Any]], preferred_ext: str, duration: int | None) -> int:
    candidates = [
        f for f in formats
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")
    ]
    preferred = [f for f in candidates if f.get("ext") == preferred_ext]
    pool = preferred or candidates
    if not pool:
        return 0
    best = max(pool, key=lambda f: float(f.get("abr") or f.get("tbr") or 0))
    return _estimate_stream_bytes(best, duration) or 0


def _extract_video_qualities(formats: list[dict[str, Any]], duration: int | None) -> list[VideoQualityOption]:
    video_streams = [
        f for f in formats
        if f.get("vcodec") not in (None, "none")
        and isinstance(f.get("height"), int)
        and f["height"] >= 144
    ]
    if not video_streams:
        return []

    audio_m4a = _pick_best_audio_bytes(formats, "m4a", duration)
    audio_webm = _pick_best_audio_bytes(formats, "webm", duration)

    # Group streams by exact height (or map close heights to standard tiers)
    buckets: dict[int, list[dict[str, Any]]] = {}
    for fmt in video_streams:
        h = int(fmt["height"])
        # Snap near-standard heights (e.g., 1080p ultrawide or slight crop) cleanly
        matched_tier = next((t for t in _QUALITY_TIERS if abs(h - t) <= 16), h)
        buckets.setdefault(matched_tier, []).append(fmt)

    options: list[VideoQualityOption] = []
    for height in sorted(buckets.keys(), reverse=True):
        group = buckets[height]
        fps_values = [int(round(f["fps"])) for f in group if isinstance(f.get("fps"), (int, float))]
        max_fps = max(fps_values) if fps_values else None

        # Best MP4 candidate (prefer H.264/avc1 or mp4 container, else best video)
        mp4_pool = [f for f in group if f.get("ext") == "mp4" or str(f.get("vcodec", "")).startswith("avc1")]
        best_mp4 = max(mp4_pool or group, key=lambda f: float(f.get("tbr") or f.get("vbr") or 0))
        mp4_video_bytes = _estimate_stream_bytes(best_mp4, duration)
        mp4_has_audio = best_mp4.get("acodec") not in (None, "none")
        approx_mp4 = (
            (mp4_video_bytes + (0 if mp4_has_audio else audio_m4a))
            if mp4_video_bytes
            else None
        )

        # Best WebM candidate
        webm_pool = [f for f in group if f.get("ext") == "webm"]
        best_webm = max(webm_pool or group, key=lambda f: float(f.get("tbr") or f.get("vbr") or 0))
        webm_video_bytes = _estimate_stream_bytes(best_webm, duration)
        webm_has_audio = best_webm.get("acodec") not in (None, "none")
        approx_webm = (
            (webm_video_bytes + (0 if webm_has_audio else audio_webm))
            if webm_video_bytes
            else None
        )

        options.append(
            VideoQualityOption(
                height=height,
                label=f"{height}p",
                tag=_quality_tag(height),
                fps=max_fps,
                approx_size_mp4=approx_mp4,
                approx_size_webm=approx_webm,
            )
        )

    return options


def _extract_subtitle_tracks(raw_subs: dict[str, Any] | None) -> list[SubtitleTrack]:
    if not isinstance(raw_subs, dict):
        return []

    tracks: list[SubtitleTrack] = []
    for lang, items in raw_subs.items():
        if not lang or lang == "live_chat":
            continue
        name: str | None = None
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, dict) and entry.get("name"):
                    name = str(entry["name"])
                    break
        if not name:
            name = _LANGUAGE_NAMES.get(lang, lang)
        tracks.append(SubtitleTrack(lang=lang, name=name))

    def sort_key(track: SubtitleTrack) -> tuple[int, str]:
        if track.lang in ("en", "en-orig", "en-US", "en-GB"):
            return (0, track.name.lower())
        if track.lang.startswith("en-"):
            return (1, track.name.lower())
        return (2, track.name.lower())

    tracks.sort(key=sort_key)
    return tracks


def parse_video_info(info: dict[str, Any], canonical_url: str) -> VideoInfoResponse:
    """Transform a raw yt-dlp info dictionary into a clean API response."""
    duration = info.get("duration")
    if isinstance(duration, float):
        duration = int(duration)

    formats = info.get("formats") or []
    qualities = _extract_video_qualities(formats, duration)

    manual_subs = _extract_subtitle_tracks(info.get("subtitles"))
    auto_subs = _extract_subtitle_tracks(info.get("automatic_captions"))

    return VideoInfoResponse(
        id=str(info.get("id") or ""),
        url=canonical_url,
        title=str(info.get("title") or "Untitled Video"),
        channel=str(info.get("channel") or info.get("uploader") or "Unknown Channel"),
        duration=duration,
        duration_string=info.get("duration_string") or _format_duration(duration),
        thumbnail=info.get("thumbnail"),
        view_count=info.get("view_count"),
        upload_date=_format_upload_date(info.get("upload_date")),
        is_live=bool(info.get("is_live")),
        video_qualities=qualities,
        subtitles=SubtitlesInfo(manual=manual_subs, auto=auto_subs),
    )


def fetch_video_info(raw_url: str) -> VideoInfoResponse:
    """Validate URL and fetch video metadata without downloading media."""
    _, canonical_url = normalize_youtube_url(raw_url)
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "extract_flat": False,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(canonical_url, download=False)
    except Exception as exc:
        raise ExtractionError(map_ytdlp_error(exc)) from exc

    if not isinstance(info, dict):
        raise ExtractionError("Could not read metadata for this YouTube video.")

    return parse_video_info(info, canonical_url)
