"""Windows-safe filename sanitization and RFC 5987 Content-Disposition builder."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

_ILLEGAL_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WHITESPACE_RE = re.compile(r"\s+")
_WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})


def sanitize_filename(name: str, max_length: int = 110) -> str:
    """Sanitize an arbitrary title into a Windows-safe filename stem."""
    if not name:
        return "youtube_media"

    cleaned = unicodedata.normalize("NFKC", name)
    cleaned = _ILLEGAL_CHARS_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .")

    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip(" .")

    if not cleaned:
        return "youtube_media"

    if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
        cleaned = f"{cleaned}_file"

    return cleaned


def build_content_disposition(filename: str) -> str:
    """Return an RFC 5987 Content-Disposition header supporting Unicode filenames."""
    # ASCII-safe fallback for older clients
    ascii_fallback = (
        filename.encode("ascii", errors="ignore").decode("ascii").replace('"', "").strip()
    )
    if not ascii_fallback or ascii_fallback.startswith("."):
        ext = filename[filename.rfind("."):] if "." in filename else ""
        ascii_fallback = f"download{ext}"

    encoded = quote(filename, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{encoded}'
