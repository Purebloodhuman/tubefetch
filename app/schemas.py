"""Pydantic request and response schemas for TubeFetch."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    yt_dlp_version: str
    ffmpeg_available: bool
    ffmpeg_path: str | None = None


class InfoRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)


class VideoQualityOption(BaseModel):
    height: int
    label: str
    tag: str
    fps: int | None = None
    approx_size_mp4: int | None = None
    approx_size_webm: int | None = None


class SubtitleTrack(BaseModel):
    lang: str
    name: str


class SubtitlesInfo(BaseModel):
    manual: list[SubtitleTrack] = Field(default_factory=list)
    auto: list[SubtitleTrack] = Field(default_factory=list)


class VideoInfoResponse(BaseModel):
    id: str
    url: str
    title: str
    channel: str
    duration: int | None = None
    duration_string: str
    thumbnail: str | None = None
    view_count: int | None = None
    upload_date: str | None = None
    is_live: bool = False
    video_qualities: list[VideoQualityOption] = Field(default_factory=list)
    subtitles: SubtitlesInfo = Field(default_factory=SubtitlesInfo)


class DownloadRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=2048)
    mode: Literal["video", "audio", "subtitle"] = "video"
    # Video options
    quality: int | None = Field(default=1080, ge=144, le=4320)
    video_format: Literal["mp4", "webm"] = "mp4"
    # Audio options
    audio_format: Literal["mp3", "m4a"] = "mp3"
    audio_bitrate: Literal["best", "320", "192", "128"] = "192"
    # Subtitle options
    subtitle_lang: str | None = Field(default=None, max_length=32)
    subtitle_source: Literal["manual", "auto"] = "manual"
    subtitle_format: Literal["srt", "vtt"] = "srt"


class DownloadStartResponse(BaseModel):
    job_id: str


class JobStatusEvent(BaseModel):
    job_id: str
    status: Literal["queued", "preparing", "downloading", "merging", "ready", "cancelled", "error"]
    percent: float = 0.0
    speed: str = ""
    eta: str = ""
    stage: str = ""
    filename: str | None = None
    error: str | None = None
