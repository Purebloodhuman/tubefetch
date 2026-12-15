"""Media download, FFmpeg merging/conversion, and subtitle extraction via yt-dlp."""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import yt_dlp

from app.config import get_ffmpeg_path
from app.schemas import DownloadRequest
from app.services.extractor import ExtractionError, map_ytdlp_error
from app.services.validator import normalize_youtube_url
from app.utils.filenames import sanitize_filename

ProgressCallback = Callable[[str, float, str, str, str], None]

_IGNORED_TEMP_SUFFIXES = (".part", ".ytdl", ".temp")


class DownloadCancelled(Exception):
    """Raised internally inside yt-dlp hooks when a user aborts a job."""


def _format_speed(speed_bps: float | None) -> str:
    if not speed_bps or speed_bps <= 0:
        return "—"
    mbps = speed_bps / (1024 * 1024)
    if mbps >= 1.0:
        return f"{mbps:.1f} MB/s"
    kbps = speed_bps / 1024
    return f"{kbps:.0f} KB/s"


def _format_eta(seconds: float | int | None) -> str:
    if seconds is None or seconds < 0:
        return "—"
    total = int(seconds)
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _build_video_format_selector(quality: int | None, video_format: str) -> str:
    h_filter = f"[height<={quality}]" if quality else ""
    if video_format == "webm":
        return (
            f"bestvideo{h_filter}[ext=webm]+bestaudio[ext=webm]/"
            f"bestvideo{h_filter}+bestaudio/"
            f"best{h_filter}/best"
        )
    # MP4: prefer H.264/AAC for broad Windows/browser compatibility, fall back to VP9/AV1 merged into MP4 for 1440p/4K
    return (
        f"bestvideo{h_filter}[vcodec^=avc1]+bestaudio[ext=m4a]/"
        f"bestvideo{h_filter}[ext=mp4]+bestaudio[ext=m4a]/"
        f"bestvideo{h_filter}+bestaudio/"
        f"best{h_filter}/best"
    )


def _find_output_file(temp_dir: Path, preferred_ext: str) -> Path | None:
    files = [
        p for p in temp_dir.iterdir()
        if p.is_file() and not p.name.endswith(_IGNORED_TEMP_SUFFIXES)
    ]
    if not files:
        return None

    expected_suffix = f".{preferred_ext.lower()}"
    matching = [p for p in files if p.suffix.lower() == expected_suffix]
    pool = matching or files
    return max(pool, key=lambda p: p.stat().st_mtime)


def run_download_job(
    request: DownloadRequest,
    temp_dir: Path,
    cancel_event: threading.Event,
    on_progress: ProgressCallback,
) -> tuple[Path, str]:
    """Execute a video, audio, or subtitle download into temp_dir.

    Returns (output_file_path, user_facing_download_filename).
    """
    _, canonical_url = normalize_youtube_url(request.url)
    ffmpeg_path = get_ffmpeg_path()

    if request.mode == "subtitle" and not request.subtitle_lang:
        raise ExtractionError("Please choose a subtitle language to download.")

    if not ffmpeg_path and request.mode in ("audio", "video"):
        raise ExtractionError(
            "FFmpeg was not detected on PATH. Please install FFmpeg for video merging and audio conversion."
        )

    temp_dir.mkdir(parents=True, exist_ok=True)
    on_progress("preparing", 2.0, "—", "—", "Extracting stream manifest...")

    if cancel_event.is_set():
        raise DownloadCancelled()

    stream_state = {"seen_files": [], "last_pct": 2.0}

    def progress_hook(data: dict[str, Any]) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled()

        status = data.get("status")
        filename = str(data.get("filename") or "")
        if filename and filename not in stream_state["seen_files"]:
            stream_state["seen_files"].append(filename)

        stream_idx = max(1, len(stream_state["seen_files"]))

        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            raw_pct = (downloaded / total * 100.0) if total > 0 else 0.0
            raw_pct = max(0.0, min(100.0, raw_pct))

            if request.mode == "video":
                if stream_idx == 1:
                    overall_pct = 4.0 + raw_pct * 0.78
                    stage = "Downloading video stream..."
                else:
                    overall_pct = 82.0 + raw_pct * 0.14
                    stage = "Downloading audio stream..."
            elif request.mode == "audio":
                overall_pct = 4.0 + raw_pct * 0.84
                stage = "Downloading audio stream..."
            else:
                overall_pct = 10.0 + raw_pct * 0.70
                stage = "Downloading subtitle track..."

            overall_pct = max(stream_state["last_pct"], min(96.0, overall_pct))
            stream_state["last_pct"] = overall_pct
            on_progress(
                "downloading",
                round(overall_pct, 1),
                _format_speed(data.get("speed")),
                _format_eta(data.get("eta")),
                stage,
            )
        elif status == "finished":
            if request.mode == "video" and stream_idx == 1:
                stream_state["last_pct"] = max(stream_state["last_pct"], 82.0)
                on_progress("downloading", 82.0, "—", "—", "Video stream complete, fetching audio...")
            else:
                stream_state["last_pct"] = max(stream_state["last_pct"], 96.0)
                on_progress("merging", 96.0, "FFmpeg", "—", "Preparing final file...")

    def postprocessor_hook(data: dict[str, Any]) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled()
        pp_status = data.get("status")
        if pp_status in ("started", "processing"):
            if request.mode == "video":
                stage = f"Merging video + audio into {request.video_format.upper()} via FFmpeg..."
            elif request.mode == "audio":
                stage = f"Converting audio to {request.audio_format.upper()} via FFmpeg..."
            else:
                stage = f"Converting subtitles to .{request.subtitle_format.upper()}..."
            on_progress("merging", 98.0, "FFmpeg", "Finalizing", stage)

    outtmpl = str(temp_dir / "media.%(ext)s")
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "outtmpl": outtmpl,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "retries": 3,
        "fragment_retries": 3,
        "overwrites": True,
    }
    if ffmpeg_path:
        ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    if request.mode == "video":
        ydl_opts["format"] = _build_video_format_selector(request.quality, request.video_format)
        ydl_opts["merge_output_format"] = request.video_format
        preferred_ext = request.video_format
    elif request.mode == "audio":
        ydl_opts["format"] = "bestaudio/best"
        quality_arg = "0" if request.audio_bitrate == "best" else request.audio_bitrate
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": request.audio_format,
                "preferredquality": quality_arg,
            }
        ]
        preferred_ext = request.audio_format
    else:
        ydl_opts["skip_download"] = True
        ydl_opts["writesubtitles"] = request.subtitle_source == "manual"
        ydl_opts["writeautomaticsub"] = request.subtitle_source == "auto"
        ydl_opts["subtitleslangs"] = [request.subtitle_lang]
        ydl_opts["subtitlesformat"] = "vtt/srt/best"
        if ffmpeg_path:
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegSubtitlesConvertor",
                    "format": request.subtitle_format,
                }
            ]
        preferred_ext = request.subtitle_format

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(canonical_url, download=True)
    except DownloadCancelled:
        raise
    except Exception as exc:
        if cancel_event.is_set():
            raise DownloadCancelled() from exc
        raise ExtractionError(map_ytdlp_error(exc)) from exc

    if cancel_event.is_set():
        raise DownloadCancelled()

    output_path = _find_output_file(temp_dir, preferred_ext)
    if not output_path or not output_path.exists():
        if request.mode == "subtitle":
            raise ExtractionError(
                f"No {request.subtitle_source} subtitles were returned for language '{request.subtitle_lang}'."
            )
        raise ExtractionError("Download finished, but no output file was produced.")

    # Ensure requested subtitle format (e.g. VTT -> SRT) even when skip_download=True
    if (
        request.mode == "subtitle"
        and ffmpeg_path
        and output_path.suffix.lower() != f".{request.subtitle_format}"
    ):
        converted_path = output_path.with_suffix(f".{request.subtitle_format}")
        on_progress("merging", 98.0, "FFmpeg", "Finalizing", f"Converting subtitles to .{request.subtitle_format.upper()}...")
        proc = subprocess.run(
            [ffmpeg_path, "-y", "-i", str(output_path), str(converted_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and converted_path.exists() and converted_path.stat().st_size > 0:
            output_path = converted_path

    raw_title = str((info or {}).get("title") or "youtube_media")
    safe_stem = sanitize_filename(raw_title)
    actual_ext = output_path.suffix.lstrip(".") or preferred_ext

    if request.mode == "video":
        q_suffix = f" [{request.quality}p]" if request.quality else ""
        download_filename = f"{safe_stem}{q_suffix}.{actual_ext}"
    elif request.mode == "audio":
        br_suffix = "" if request.audio_bitrate == "best" else f" [{request.audio_bitrate}k]"
        download_filename = f"{safe_stem}{br_suffix}.{actual_ext}"
    else:
        lang_tag = sanitize_filename(request.subtitle_lang or "sub", max_length=24)
        download_filename = f"{safe_stem}.{lang_tag}.{actual_ext}"

    return output_path, download_filename
