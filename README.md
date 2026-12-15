# TubeFetch MK-I

Local personal web application for downloading YouTube videos, audio tracks, and subtitles directly through your browser, built with **FastAPI**, **`yt-dlp`**, and **FFmpeg** in the **Obsidian Tape Deck** hardware studio theme.

## Features

- **Video Download:** Dynamic resolution selector (up to 4K / 60fps when available) with **MP4** and **WebM** container options and estimated output sizes.
- **Audio Extraction:** **MP3** and **M4A (AAC)** extraction with selectable bitrate (`Best`, `320 kbps`, `192 kbps`, `128 kbps`).
- **Subtitles:** Official and auto-generated subtitle tracks with searchable language filtering and **SRT** / **VTT** conversion.
- **Live Progress & Cancellation:** Real-time Server-Sent Events (SSE) progress streaming with a 24-segment LED meter, transfer speed, ETA, and mid-download abort.
- **Zero Temp Clutter:** Streams completed files directly to your browser's Downloads folder and immediately deletes temporary server files afterward (plus startup/shutdown and periodic TTL cleanup).

## Prerequisites

- **Python 3.11+**
- **FFmpeg** installed and available on `PATH`

## Quick Start (Windows)

Run the one-click launcher (creates `.venv`, installs dependencies if needed, and starts the local server):

```bat
start.bat
```

Or specify a custom port:

```bat
start.bat 8001
```

### Manual Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

## Running Tests

```bash
.venv\Scripts\python.exe -m pytest -v
```

## Maintenance

YouTube changes frequently; if extraction ever fails, update `yt-dlp`:

```bash
.venv\Scripts\python.exe -m pip install -U yt-dlp
```
