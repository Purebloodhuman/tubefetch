"""FastAPI endpoint and temp-file cleanup tests."""

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app, job_manager


def test_health_and_index_routes() -> None:
    with TestClient(app) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "TUBEFETCH" in root.text

        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["yt_dlp_version"]
        assert isinstance(body["ffmpeg_available"], bool)


def test_info_and_download_reject_invalid_urls() -> None:
    with TestClient(app) as client:
        r1 = client.post("/api/info", json={"url": "https://example.com/video"})
        assert r1.status_code == 400

        r2 = client.post("/api/download", json={"url": "https://example.com/video", "mode": "video"})
        assert r2.status_code == 400

        r3 = client.post(
            "/api/download",
            json={"url": "https://youtu.be/jNQXAC9IVRw", "mode": "subtitle", "subtitle_lang": ""},
        )
        assert r3.status_code == 400


def test_invalid_job_id_returns_404() -> None:
    with TestClient(app) as client:
        assert client.get("/api/progress/../../etc/passwd").status_code == 404
        assert client.get("/api/download/not-a-uuid/file").status_code == 404
        assert client.delete("/api/download/not-a-uuid").status_code == 404


def test_download_file_streams_and_cleans_temp_dir(tmp_path: Path) -> None:
    def fake_run_download(request, temp_dir: Path, cancel_event, on_progress):
        temp_dir.mkdir(parents=True, exist_ok=True)
        out = temp_dir / "media.mp4"
        out.write_bytes(b"FAKE_MP4_PAYLOAD")
        on_progress("downloading", 50.0, "10.0 MB/s", "00:01", "Downloading...")
        return out, "Sample Clip [720p].mp4"

    with patch("app.services.jobs.run_download_job", side_effect=fake_run_download):
        with TestClient(app) as client:
            start = client.post(
                "/api/download",
                json={"url": "https://youtu.be/jNQXAC9IVRw", "mode": "video", "quality": 720, "video_format": "mp4"},
            )
            assert start.status_code == 200
            job_id = start.json()["job_id"]

            # Drain SSE stream until ready
            with client.stream("GET", f"/api/progress/{job_id}") as stream:
                assert stream.status_code == 200
                lines = [line for line in stream.iter_lines() if line.startswith("data: ")]
            assert any('"status":"ready"' in line for line in lines)

            job = job_manager.get_job(job_id)
            assert job is not None
            temp_dir = job.temp_dir
            assert temp_dir.exists()

            # Download file -> should trigger background cleanup of temp_dir
            file_resp = client.get(f"/api/download/{job_id}/file")
            assert file_resp.status_code == 200
            assert file_resp.content == b"FAKE_MP4_PAYLOAD"
            assert "Sample Clip [720p].mp4" in file_resp.headers["content-disposition"]
            assert not temp_dir.exists()

            # Second download attempt should return 409 because temp file was cleaned
            second = client.get(f"/api/download/{job_id}/file")
            assert second.status_code == 409
