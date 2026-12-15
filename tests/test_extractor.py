"""Unit tests for yt-dlp format normalization, subtitle parsing, and error mapping."""

from app.services.extractor import map_ytdlp_error, parse_video_info


def test_parse_video_info_deduplicates_qualities_and_filters_live_chat() -> None:
    raw = {
        "id": "jNQXAC9IVRw",
        "title": "Sample 4K Clip",
        "channel": "Demo Studio",
        "duration": 120,
        "thumbnail": "https://i.ytimg.com/vi/jNQXAC9IVRw/hqdefault.jpg",
        "view_count": 50000,
        "upload_date": "20250410",
        "formats": [
            {"vcodec": "vp9", "acodec": "none", "ext": "webm", "height": 2160, "fps": 60, "filesize": 100_000_000},
            {"vcodec": "avc1.640028", "acodec": "none", "ext": "mp4", "height": 1080, "fps": 60, "filesize": 40_000_000},
            {"vcodec": "vp9", "acodec": "none", "ext": "webm", "height": 1080, "fps": 30, "filesize": 32_000_000},
            {"vcodec": "avc1.4d401f", "acodec": "mp4a.40.2", "ext": "mp4", "height": 720, "fps": 30, "filesize": 20_000_000},
            {"vcodec": "none", "acodec": "mp4a.40.2", "ext": "m4a", "abr": 128, "filesize": 2_000_000},
            {"vcodec": "none", "acodec": "opus", "ext": "webm", "abr": 160, "filesize": 2_400_000},
        ],
        "subtitles": {
            "live_chat": [{"ext": "json"}],
            "ja": [{"name": "Japanese"}],
            "en": [{"name": "English"}],
        },
        "automatic_captions": {
            "ko": [{"name": "Korean"}],
            "en": [{"name": "English (auto)"}],
        },
    }

    parsed = parse_video_info(raw, "https://www.youtube.com/watch?v=jNQXAC9IVRw")
    assert parsed.id == "jNQXAC9IVRw"
    assert parsed.duration_string == "2:00"
    assert parsed.upload_date == "2025-04-10"
    assert [q.height for q in parsed.video_qualities] == [2160, 1080, 720]
    assert parsed.video_qualities[0].tag == "4K"
    assert parsed.video_qualities[1].fps == 60
    assert parsed.video_qualities[1].approx_size_mp4 == 42_000_000
    assert parsed.video_qualities[1].approx_size_webm == 34_400_000
    # 720p stream already has audio muxed, so audio bytes should not be double-counted
    assert parsed.video_qualities[2].approx_size_mp4 == 20_000_000

    # live_chat excluded, English sorted first
    assert [t.lang for t in parsed.subtitles.manual] == ["en", "ja"]
    assert [t.lang for t in parsed.subtitles.auto] == ["en", "ko"]


def test_map_ytdlp_error_messages() -> None:
    assert "private" in map_ytdlp_error(RuntimeError("ERROR: Private video")).lower()
    assert "age-restricted" in map_ytdlp_error(RuntimeError("Sign in to confirm your age")).lower()
    assert "bot" in map_ytdlp_error(RuntimeError("Sign in to confirm you're not a bot")).lower()
    assert "region" in map_ytdlp_error(RuntimeError("Video is not available in your country")).lower()
