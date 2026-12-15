# YouTube Video Downloader Web App — Implementation Plan

## 1. Overview & Goals

Build a lightweight, reliable, **local personal web application** running on `localhost` that downloads YouTube videos, audio tracks, and subtitles directly to the user's browser from a YouTube URL.

### Target Environment
- **OS:** Windows (local machine)
- **Installed Runtimes:** Python 3.13, FFmpeg (already on `PATH`)
- **Access Scope:** Localhost only (`http://127.0.0.1:8000`)

### Core Principles
- **Zero frontend build overhead:** Single Python server serving a clean, modern vanilla HTML/CSS/JS frontend.
- **Native `yt-dlp` integration:** Uses `yt-dlp`'s Python API directly for maximum reliability, rich metadata, and live progress hooks.
- **Zero leftover clutter:** Files are prepared in a job-scoped temporary directory, streamed to the browser as a download, and automatically deleted after transfer (plus TTL cleanup for abandoned jobs).

---

## 2. Tech Stack

| Layer | Technology | Rationale |
|---|---|---|
| Backend Framework | **FastAPI** + **Uvicorn** | Fast, async-native, clean typing/validation with Pydantic, built-in SSE & background cleanup support |
| Media Extractor | **`yt-dlp`** (Python package) | Most actively maintained YouTube downloader; supports video, audio, and subtitles |
| Media Processing | **FFmpeg** (local binary) | Merges high-res video+audio streams (1080p/1440p/4K), converts audio to MP3/M4A, converts subtitles to SRT/VTT |
| Real-Time Updates | **Server-Sent Events (SSE)** | Simpler than WebSockets for one-way download progress streaming |
| Frontend | **HTML5 / CSS3 / Vanilla ES6+ JS** | No Node build step required; served directly by FastAPI |

---

## 3. Proposed Project Structure

```text
youtube_download/
├── plan.md                     # This implementation plan
├── design-system/
│   └── tubefetch/
│       └── MASTER.md           # UI/UX Pro Max generated design system (Source of Truth)
├── requirements.txt            # fastapi, uvicorn, yt-dlp, pydantic
├── .gitignore                  # venv, __pycache__, temp_downloads/
├── start.bat                   # One-click Windows launcher script
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app, routes, static mounting, lifespan cleanup
│   ├── config.py               # Paths, TTL settings, allowed hosts, limits
│   ├── schemas.py              # Pydantic request/response models
│   ├── services/
│   │   ├── __init__.py
│   │   ├── validator.py        # YouTube URL validation & normalization
│   │   ├── extractor.py        # Metadata, format & subtitle parsing via yt-dlp
│   │   ├── downloader.py       # Video/audio/subtitle download + FFmpeg post-processing
│   │   └── jobs.py             # In-memory job registry, cancellation flags, SSE queues, temp cleanup
│   └── utils/
│       ├── __init__.py
│       └── filenames.py        # Windows-safe filename sanitization & Content-Disposition headers
├── static/
│   ├── index.html              # Single-page UI
│   ├── styles.css              # Modern responsive styling
│   └── app.js                  # URL fetch, tabs, SSE progress listener, browser download trigger
├── tests/
│   ├── test_validator.py       # URL parsing & validation unit tests
│   ├── test_extractor.py       # Format/subtitle normalization unit tests
│   └── test_api.py             # FastAPI endpoint & cleanup tests
└── temp_downloads/             # Auto-created & gitignored; holds active job files only
```

---

## 4. Core Features & User Flow

### Step 1: Paste & Inspect URL
- User pastes a YouTube URL (`youtube.com/watch?v=...`, `youtu.be/...`, `youtube.com/shorts/...`, `m.youtube.com/...`).
- Clicking **Fetch Video** (or pressing Enter) calls `POST /api/info`.
- App displays a **Preview Card** containing:
  - Thumbnail
  - Video title & channel name
  - Duration (formatted `HH:MM:SS` or `MM:SS`)
  - Upload date & view count

### Step 2: Select Download Mode & Options
Three clean mode tabs inside the options panel:

1. **Video**
   - **Resolution / Quality picker** populated dynamically from the video's actual streams (e.g., `2160p (4K)`, `1440p`, `1080p`, `720p`, `480p`, `360p`, plus `Best Available`).
   - Shows FPS badge when >30fps (e.g., `1080p60`) and approximate file size when available.
   - **Container format:** `MP4` (default, highest compatibility) or `WebM`.
2. **Audio Only**
   - **Format:** `MP3` (default) or `M4A`.
   - **Bitrate / Quality:** `Best`, `320 kbps`, `192 kbps`, `128 kbps`.
   - Embeds thumbnail/metadata cleanly when supported (optional toggle or default).
3. **Subtitles**
   - **Track selector** grouped into:
     - *Manual / Official Subtitles* (e.g., English, Korean, Japanese, etc.)
     - *Auto-generated Captions*
   - **Format:** `SRT` (default) or `VTT`.
   - Gracefully informs the user if the video has no subtitles available.

### Step 3: Live Progress & Automatic Browser Download
- Clicking **Download** sends `POST /api/download`, receives a `job_id`, and immediately opens an SSE stream (`GET /api/progress/{job_id}`).
- UI shows:
  - Current stage (`Preparing`, `Downloading video`, `Downloading audio`, `Merging / Converting with FFmpeg`, `Ready`)
  - Progress bar (percentage), download speed (`MB/s`), and ETA
  - **Cancel** button to abort mid-download and immediately clean up partial files
- When status reaches `ready`, the browser automatically initiates the file save via `GET /api/download/{job_id}/file`.
- After the HTTP response finishes streaming to the browser, the backend immediately removes the job's temporary directory.

---

## 5. API Design

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves `static/index.html` |
| `GET` | `/api/health` | Returns server status, `yt-dlp` version, and whether `ffmpeg` is detected |
| `POST` | `/api/info` | Fetches video metadata, normalized video qualities, audio options, and available subtitles |
| `POST` | `/api/download` | Creates a download job in a worker thread; returns `{ "job_id": "<uuid>" }` |
| `GET` | `/api/progress/{job_id}` | SSE stream emitting JSON status updates until `ready`, `cancelled`, or `error` |
| `GET` | `/api/download/{job_id}/file` | Streams the final file with `Content-Disposition: attachment` and schedules immediate cleanup |
| `DELETE` | `/api/download/{job_id}` | Cancels an active download job and deletes its temp directory |

### Key Request / Response Payloads

**`POST /api/info` Request**
```json
{
  "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
}
```

**`POST /api/info` Response (Summary)**
```json
{
  "id": "dQw4w9WgXcQ",
  "title": "Example Video Title",
  "channel": "Channel Name",
  "duration": 212,
  "duration_string": "3:32",
  "thumbnail": "https://i.ytimg.com/...",
  "view_count": 1234567,
  "upload_date": "2024-01-15",
  "video_qualities": [
    { "height": 1080, "label": "1080p", "fps": 60, "approx_size_mp4": 48234500, "approx_size_webm": 41100200 },
    { "height": 720, "label": "720p", "fps": 30, "approx_size_mp4": 24100000, "approx_size_webm": 20500000 }
  ],
  "subtitles": {
    "manual": [{ "lang": "en", "name": "English" }],
    "auto": [{ "lang": "en", "name": "English (auto-generated)" }]
  }
}
```

**`POST /api/download` Request**
```json
{
  "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
  "mode": "video",
  "quality": 1080,
  "video_format": "mp4",
  "audio_format": "mp3",
  "audio_bitrate": "192",
  "subtitle_lang": "en",
  "subtitle_source": "manual",
  "subtitle_format": "srt"
}
```

---

## 6. Technical Decisions & Edge Cases

1. **MP4 Playback Compatibility on Windows**
   - For MP4 downloads, prefer `bestvideo[height<=H][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=H]+bestaudio/best[height<=H]` with `merge_output_format="mp4"` (favoring H.264/AAC where available so Windows Media Player and browsers play the file cleanly without codec issues).
   - For WebM downloads, prefer VP9/AV1 video + Opus audio with `merge_output_format="webm"`.
2. **Audio Extraction**
   - Uses `bestaudio/best` with `yt-dlp`'s `FFmpegExtractAudio` postprocessor targeting `mp3` or `m4a` at the chosen bitrate.
3. **Subtitles Download**
   - Uses `skip_download: True`, `writesubtitles` (manual) or `writeautomaticsub` (auto), restricted to the selected language, plus `FFmpegSubtitlesConvertor` to reliably output `.srt` or `.vtt`.
4. **Non-Blocking Execution & Concurrency**
   - `yt-dlp` operations are synchronous/blocking; run them inside a `ThreadPoolExecutor` so FastAPI's async event loop remains responsive and SSE progress events flush smoothly.
   - Limit concurrent active downloads (e.g., max 2–3) to avoid saturating disk/CPU on a local machine.
5. **Cancellation**
   - Each job holds a `threading.Event` cancel flag checked inside `yt-dlp`'s `progress_hooks`. When set, the hook raises a custom `DownloadCancelled` exception, aborting cleanly and removing partial `.part` files.
6. **Temporary File Cleanup Strategy (Defense in Depth)**
   - **Immediate:** FastAPI `BackgroundTask` deletes `temp_downloads/<job_id>/` right after `FileResponse` / streaming completes.
   - **TTL Sweeper:** A background asyncio task runs every 10 minutes and removes any finished/abandoned job directory older than 30 minutes (handles users closing the tab before file pickup).
   - **Startup / Shutdown:** Clears leftover folders inside `temp_downloads/` on server start and graceful shutdown.
7. **Windows Filename & Header Handling**
   - Sanitize titles by removing reserved Windows characters (`< > : " / \ | ? *`), control characters, trailing dots/spaces, and capping length (~120 chars).
   - Set RFC 5987 `Content-Disposition: attachment; filename="<ascii_fallback>"; filename*=UTF-8''<url_encoded>` so non-ASCII titles (Korean, Japanese, emojis, etc.) save cleanly in all browsers.
8. **Localhost Security Hygiene**
   - Bind Uvicorn to `127.0.0.1` by default.
   - Strictly validate URLs (`http`/`https` only + YouTube host allowlist: `youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com`, `youtu.be`) to prevent passing arbitrary URLs or local paths to `yt-dlp`.
   - Validate `job_id` as a strict UUID before resolving any path under `temp_downloads/`.
9. **Handling YouTube Playlist Links**
   - If a user pastes a video URL containing `&list=...`, set `noplaylist: True` so only the single requested video is fetched and downloaded instead of hanging on a 200-video playlist.
10. **Error Handling & `yt-dlp` Maintenance**
    - Map common `yt-dlp` failures (private video, unavailable/region-locked, live stream, invalid URL, rate-limit) to clear, actionable UI messages.
    - Display `yt-dlp` version and FFmpeg status in a subtle footer/status indicator, with a hint (`pip install -U yt-dlp`) if extraction fails due to YouTube updates.

---

## 7. UI / UX Design Plan (`ui-ux-pro-max` — Option 01: Obsidian Tape Deck)

The frontend implements **Option 01 — Obsidian Tape Deck** (*Tactile Hardware Studio · Dark*), persisted in `design-system/tubefetch/MASTER.md`.

### Visual Direction & Design Dials
- **Style:** Tactile Hardware Studio (Teenage Engineering / Braun industrial dark aesthetic — matte carbon dot-grid background, brushed dark chassis, recessed OLED bays, hardware switch bank, and segmented LED progress bar)
- **Design Dials:** Variance `3/10` (Centered / Minimal) · Motion `3/10` (Subtle) · Density `6/10` (Standard)
- **Typography:** `Inter` / system sans for primary titles + `JetBrains Mono` / `Cascadia Code` monospace with `font-variant-numeric: tabular-nums` for telemetry (`1080p60`, file sizes, download speed, ETA, progress %).

### Semantic Color Tokens (from `MASTER.md`)
- **Canvas / Chassis / Recessed Bay:** `#0D0E10` (`--color-bg`), `#16181C` (`--color-chassis`), `#0E1013` (`--color-recess`)
- **Tactile Switches:** `#23262D` (`--color-switch`), active `#F2F3F5` with `#111214` text
- **Foreground Text:** `#F2F3F5` (`--color-fg`) & `#8E95A2` (`--color-fg-muted`)
- **Primary CTA / Accent:** Anodized safety orange `#FF5500` (`--color-accent`) with `#0D0E10` ink (`--color-on-accent`) and tactile bottom bevel `#993300`
- **Status LEDs:** Ready `#22C55E`, Merging `#F59E0B`, Error/Abort `#EF4444`

### Spacing, Icons & Motion Rules
- **Spacing Scale:** Consistent 4/8px rhythm (`4px`, `8px`, `16px`, `24px`, `32px`, `48px`).
- **Icons:** Vector SVG icons only (consistent 1.5px–2px stroke, Phosphor/Heroicons style); **no emojis** as UI icons. Decorative icons beside labels get `aria-hidden="true"`; icon-only buttons (Paste, Clear, Cancel) get explicit `aria-label`s.
- **Micro-interactions:** Smooth `150–250ms` transitions for hover/focus/tab switches without layout-shifting transforms; full `@media (prefers-reduced-motion: reduce)` support.
- **Responsive Layout:** Centered workspace tested across `375px`, `768px`, `1024px`, and `1440px` with zero horizontal overflow.

### Verified UX & Accessibility Patterns
- **Loading & Progress Feedback:**
  - Stable shimmer/pulse skeleton preview card with `aria-busy="true"` while `/api/info` fetches metadata (no blank flash or frozen UI).
  - Multi-stage progress bar (`Preparing` → `Downloading` → `Merging / Converting` → `Ready`) with `role="progressbar"` (`aria-valuenow`, `aria-valuemin`, `aria-valuemax`) and live status announcements (`aria-live="polite"`).
- **Form Validation & Error Handling:**
  - Inline field error below the URL input linked via `aria-describedby`.
  - Accessible top-level error alert (`role="alert"`, focusable on failed submit) mapping backend failures cleanly (invalid URL, private/unavailable video, missing subtitles, network error).
- **Pre-Delivery UI Checklist (from `MASTER.md`):**
  - SVG-only icons, consistent stroke & sizing
  - `cursor: pointer` on all interactive controls
  - ≥4.5:1 contrast on all primary/secondary text and CTA buttons
  - Visible keyboard focus states & proper tab order (`role="tablist"` / `role="tab"` / `aria-selected`)
  - Respects `prefers-reduced-motion`
  - Verified cleanly on `375px`, `768px`, `1024px`, and `1440px` viewports

---

## 8. Implementation Phases

### Phase 1: Project Setup & Scaffolding
- Create Python virtual environment (`.venv`) and `requirements.txt` (`fastapi`, `uvicorn[standard]`, `yt-dlp`).
- Create directory layout, `app/config.py`, `.gitignore`, and `start.bat`.
- Verify `yt-dlp` and `ffmpeg` integration on Windows.

### Phase 2: Backend Services
- Implement `validator.py` (YouTube URL validation, Shorts/youtu.be support, single-video normalization).
- Implement `filenames.py` (Windows-safe filenames & RFC 5987 header builder).
- Implement `extractor.py` (fetch video metadata, aggregate clean resolution tiers + file size estimates, extract manual & auto subtitle lists).
- Implement `downloader.py` (video merge, MP3/M4A extraction, SRT/VTT subtitle download, progress callback, cancellation).
- Implement `jobs.py` (job lifecycle state machine, thread pool execution, SSE event queue, immediate + TTL + startup cleanup).

### Phase 3: FastAPI Routes & SSE Streaming
- Wire up `/api/health`, `/api/info`, `/api/download`, `/api/progress/{job_id}`, `/api/download/{job_id}/file`, `/api/download/{job_id}` (`DELETE`), and static file serving in `app/main.py`.
- Configure FastAPI `lifespan` for startup/shutdown cleanup and periodic TTL sweeper.

### Phase 4: Frontend Implementation (`ui-ux-pro-max`)
- Build `static/index.html`, `static/styles.css`, and `static/app.js` strictly following `design-system/tubefetch/MASTER.md`.
- Implement semantic CSS tokens, `Inter` typography, inline SVG icons, accessible tab controls (`Video` / `Audio` / `Subtitles`), skeleton loading state (`aria-busy`), inline + `role="alert"` error handling, SSE progress bar, cancellation, and auto-triggered browser downloads.

### Phase 5: Verification & Polish
- Run unit tests (`pytest`) for URL validation, filename sanitization, format parsing, and API error/cleanup paths.
- Verify the `ui-ux-pro-max` pre-delivery checklist in a live browser across desktop (`1440px`) and mobile (`375px`) viewports (contrast, focus states, reduced-motion, no horizontal overflow).
- Start the local server and run end-to-end checks on a real YouTube link across all three modes:
  1. Video download (MP4 / WebM) — verify playable audio + video and temp file deletion.
  2. Audio-only download (MP3 / M4A) — verify audio playback and temp file deletion.
  3. Subtitle download (SRT / VTT) — verify valid subtitle formatting and temp file deletion.
  4. Cancellation mid-download — verify job stops and partial files are cleaned up.
