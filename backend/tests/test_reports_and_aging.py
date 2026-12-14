"""Reports and aging jobs end to end."""

from __future__ import annotations

import io
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.fixtures.server import FixtureServer, build_simple_channel


def _wait_for(client: TestClient, path: str, predicate, timeout: float = 90.0) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + timeout
    body: dict = {}
    while time.time() < deadline:
        response = client.get(path)
        if response.status_code == 200:
            body = response.json()
            if predicate(body):
                return body
        time.sleep(0.5)
    raise AssertionError(f"{path} did not reach the expected state in {timeout} s: {body}")


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def test_a_realtime_report_is_self_contained_html(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=2, segment_count=4)

    with TestClient(create_app()) as client:
        session_id = client.post(
            "/api/realtime/sessions", json={"playback_url": url, "channel_name": "Fixture HD"}
        ).json()["id"]
        time.sleep(6.0)

        generated = client.post(f"/api/realtime/sessions/{session_id}/report?format=html")
        assert generated.status_code == 200
        body = generated.json()
        report_id = body["id"]

        download = client.get(f"/api/reports/{report_id}/download")
        client.delete(f"/api/realtime/sessions/{session_id}")

    assert download.status_code == 200
    html = download.text
    assert html.lstrip().startswith("<!doctype html>")
    assert "Fixture HD" in html
    assert "Executive verdict" in html
    assert "Rebuffer Risk Score formula" in html
    assert "Glossary" in html
    assert "Checks passed" in html
    # Self-contained: the stylesheet is inline and no external stylesheet is referenced.
    assert "<style>" in html
    assert 'rel="stylesheet"' not in html


def test_a_report_carries_an_escalation_block_per_owner(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=1, segment_count=4)
    origin.remove("low-seg2.ts")  # a 404 on a listed segment gives the CDN an owner block

    with TestClient(create_app()) as client:
        session_id = client.post(
            "/api/realtime/sessions", json={"playback_url": url, "channel_name": "Broken HD"}
        ).json()["id"]
        time.sleep(7.0)
        report_id = client.post(f"/api/realtime/sessions/{session_id}/report").json()["id"]
        html = client.get(f"/api/reports/{report_id}/download").text
        client.delete(f"/api/realtime/sessions/{session_id}")

    assert "Escalation: ready to send" in html
    assert "[StreamLens]" in html
    assert "Required fix" in html


def test_reports_are_listed_filtered_and_deleted(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=1, segment_count=3)

    with TestClient(create_app()) as client:
        session_id = client.post(
            "/api/realtime/sessions", json={"playback_url": url, "channel_name": "Listing HD"}
        ).json()["id"]
        time.sleep(5.0)
        report_id = client.post(f"/api/realtime/sessions/{session_id}/report").json()["id"]
        client.delete(f"/api/realtime/sessions/{session_id}")

        listed = client.get("/api/reports").json()
        assert any(r["id"] == report_id for r in listed["reports"])

        filtered = client.get("/api/reports", params={"channel": "Listing"}).json()
        assert filtered["count"] >= 1

        empty = client.get("/api/reports", params={"channel": "no-such-channel"}).json()
        assert empty["count"] == 0

        assert client.delete(f"/api/reports/{report_id}").json() == {"deleted": True}
        assert client.delete(f"/api/reports/{report_id}").status_code == 404


def test_an_evidence_bundle_carries_the_segments_it_was_collected_for(
    origin: FixtureServer,
) -> None:
    """The defect this closes: the bundle wrote `result.json` and the playlists and claimed
    in its docstring to write segments. It wrote none, on a clear channel as much as a
    protected one, so an evidence download for a stream defect never carried the stream."""
    url = build_simple_channel(origin, variant_count=1, segment_count=3)

    with TestClient(create_app()) as client:
        session_id = client.post(
            "/api/realtime/sessions",
            json={"playback_url": url, "options": {"record_evidence": True}},
        ).json()["id"]
        time.sleep(6.0)
        bundle = client.get(f"/api/jobs/{session_id}/evidence.zip")
        client.delete(f"/api/realtime/sessions/{session_id}")

    assert bundle.status_code == 200
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = archive.namelist()
        readme = archive.read("README.txt").decode()
        segments = [n for n in names if n.startswith("segments/")]
        assert segments, f"no segment media in the bundle: {names}"
        assert archive.read(segments[0]), "a segment file with no bytes in it"

    # A clear channel has nothing to decrypt, and nothing to say about keys either way.
    assert "decrypted/" not in "".join(names)
    assert "Segments held:" in readme


def test_an_evidence_bundle_is_a_zip_with_playlists(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=1, segment_count=3)

    with TestClient(create_app()) as client:
        session_id = client.post(
            "/api/realtime/sessions",
            json={"playback_url": url, "options": {"record_evidence": True}},
        ).json()["id"]
        time.sleep(5.0)
        bundle = client.get(f"/api/jobs/{session_id}/evidence.zip")
        client.delete(f"/api/realtime/sessions/{session_id}")

    assert bundle.status_code == 200
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = archive.namelist()
    assert any(name.startswith("playlists/") for name in names)


# ---------------------------------------------------------------------------
# Aging
# ---------------------------------------------------------------------------


def test_an_aging_job_runs_reports_progress_and_is_cancellable(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=2, segment_count=4)

    with TestClient(create_app()) as client:
        presets = client.get("/api/aging/presets").json()
        assert presets["presets_minutes"] == [15, 30, 60, 180, 360, 720, 1440]

        created = client.post(
            "/api/aging/jobs",
            json={
                "playback_url": url,
                "channel_name": "Aging HD",
                "duration_minutes": 30,
                "options": {"record_evidence": True},
            },
        )
        assert created.status_code == 201
        job = created.json()
        assert job["type"] == "aging"
        assert job["ws_url"].startswith("/ws/jobs/")

        running = _wait_for(
            client, f"/api/aging/jobs/{job['id']}", lambda b: b["status"] == "RUNNING", timeout=20
        )
        assert running["remaining_s"] > 0

        listed = client.get("/api/aging/jobs").json()
        assert any(item["id"] == job["id"] for item in listed["jobs"])

        cancelled = client.delete(f"/api/aging/jobs/{job['id']}")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"

        # Cancelling still leaves a result to report on.
        report = client.post(f"/api/aging/jobs/{job['id']}/report")
        assert report.status_code == 200
        html = client.get(report.json()["url"].replace("/api", "/api")).text
        assert "Aging HD" in html


def test_an_aging_job_result_is_readable_from_the_database(origin: FixtureServer) -> None:
    url = build_simple_channel(origin, variant_count=1, segment_count=3)

    with TestClient(create_app()) as client:
        job_id = client.post(
            "/api/aging/jobs",
            json={"playback_url": url, "channel_name": "Stored HD", "duration_minutes": 1},
        ).json()["id"]
        _wait_for(
            client, f"/api/aging/jobs/{job_id}", lambda b: b["status"] == "RUNNING", timeout=20
        )
        client.delete(f"/api/aging/jobs/{job_id}")

        result = client.get(f"/api/aging/jobs/{job_id}/result").json()
        assert "findings" in result
        assert "verdict" in result


def test_an_unknown_aging_job_is_a_404() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/aging/jobs/nope").status_code == 404


def test_a_cancel_that_arrives_the_instant_a_job_starts_still_stops_it(
    origin: FixtureServer,
) -> None:
    """A stop is recorded on the handle, so it is honoured even before the session exists."""
    url = build_simple_channel(origin, variant_count=1, segment_count=3)

    with TestClient(create_app()) as client:
        job_id = client.post(
            "/api/aging/jobs",
            json={"playback_url": url, "channel_name": "Racy HD", "duration_minutes": 1440},
        ).json()["id"]

        # No wait: the cancel is sent while the session is still being built.
        cancelled = client.delete(f"/api/aging/jobs/{job_id}")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        assert cancelled.json()["elapsed_s"] < 60


@pytest.mark.asyncio()
async def test_a_cancel_is_recorded_on_the_handle_even_with_no_session_to_stop() -> None:
    """The flag, not the session, is what makes an early cancel stick.

    Building a session is not instantaneous — it reads the stored settings first — so a cancel
    can arrive while `handle.session` is still None. Stopping only the session would leave a
    job that was cancelled running until its own duration ran out, and the tab showing it as
    still going.
    """
    from app.analysis.engine import SessionOptions
    from app.jobs.manager import JobHandle, job_manager

    handle = JobHandle(
        id="cancel-before-session",
        type="aging",
        channel_name="Racy HD",
        urls={"playback_url": "https://example.invalid/master.m3u8"},
        options=SessionOptions(),
    )
    job_manager.jobs[handle.id] = handle
    try:
        returned = await job_manager.cancel(handle.id)
    finally:
        job_manager.jobs.pop(handle.id, None)

    assert returned is handle
    assert handle.stop_requested is True, "so `_run` stops the session the moment it exists"
