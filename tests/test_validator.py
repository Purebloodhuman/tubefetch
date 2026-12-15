"""Unit tests for YouTube URL validation and Windows-safe filename sanitization."""

import pytest

from app.services.validator import InvalidURLError, normalize_youtube_url
from app.utils.filenames import build_content_disposition, sanitize_filename


@pytest.mark.parametrize(
    "raw_url, expected_id",
    [
        ("https://www.youtube.com/watch?v=jNQXAC9IVRw", "jNQXAC9IVRw"),
        ("https://youtube.com/watch?v=jNQXAC9IVRw&list=PL12345&index=2", "jNQXAC9IVRw"),
        ("https://youtu.be/jNQXAC9IVRw?t=12", "jNQXAC9IVRw"),
        ("https://m.youtube.com/watch?v=jNQXAC9IVRw", "jNQXAC9IVRw"),
        ("https://www.youtube.com/shorts/jNQXAC9IVRw", "jNQXAC9IVRw"),
        ("https://www.youtube.com/embed/jNQXAC9IVRw", "jNQXAC9IVRw"),
        ("youtu.be/jNQXAC9IVRw", "jNQXAC9IVRw"),
    ],
)
def test_normalize_valid_youtube_urls(raw_url: str, expected_id: str) -> None:
    vid, canonical = normalize_youtube_url(raw_url)
    assert vid == expected_id
    assert canonical == f"https://www.youtube.com/watch?v={expected_id}"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "https://vimeo.com/123456",
        "file:///C:/Windows/System32/cmd.exe",
        "https://www.youtube.com/playlist?list=PL12345",
        "https://www.youtube.com/watch?v=short",
        "javascript:alert(1)",
    ],
)
def test_reject_invalid_urls(bad_url: str) -> None:
    with pytest.raises(InvalidURLError):
        normalize_youtube_url(bad_url)


def test_sanitize_filename_windows_edge_cases() -> None:
    assert sanitize_filename('My <Video>: "4K/HDR" | Test?*') == "My Video 4K HDR Test"
    assert sanitize_filename("CON") == "CON_file"
    assert sanitize_filename("   ...   ") == "youtube_media"
    assert len(sanitize_filename("a" * 200, max_length=80)) == 80


def test_content_disposition_unicode_and_ascii() -> None:
    header = build_content_disposition("東京の夜 [1080p].mp4")
    assert header.startswith("attachment; filename=")
    assert "filename*=UTF-8''" in header
    assert "%E6%9D%B1%E4%BA%AC" in header
