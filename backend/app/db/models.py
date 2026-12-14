"""Relational schema (§2.4.7).

Table names run through `Settings.table_name`, so the whole schema can live inside an
existing database with an `rba_` prefix when the DB user cannot create a database of its
own. Nothing here touches another application's tables.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import false as sa_false
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.config import get_settings

# A rendered report is about a megabyte. MySQL's default BLOB caps at 64 KB, so the column
# is declared LONGBLOB there; SQLite and PostgreSQL take the generic type unchanged.
ReportBlob = LargeBinary().with_variant(mysql.LONGBLOB(), "mysql", "mariadb")

_prefix = get_settings().db_table_prefix


def _t(name: str) -> str:
    return f"{_prefix}{name}"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class Channel(Base):
    __tablename__ = _t("channels")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    channel_ref: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    country: Mapped[str | None] = mapped_column(String(8), nullable=True)
    content_provider: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cdn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Job(Base):
    __tablename__ = _t("jobs")

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    type: Mapped[str] = mapped_column(String(16), index=True)  # realtime | aging
    status: Mapped[str] = mapped_column(String(16), index=True, default="PENDING")
    channel_id: Mapped[int | None] = mapped_column(
        ForeignKey(f"{_t('channels')}.id"), nullable=True
    )
    channel_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parent_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    playback_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    cdn_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    ssai_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Indexed: every listing of jobs is newest-first, and without it the server sorts the
    # whole matching set — JSON columns and all — to return the first page.
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_now, index=True
    )
    verdict: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The run's folder in object storage (`app/storage/keys.py`), fixed when the run starts so a
    # renamed channel still finds its files.
    storage_prefix: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Which instance runs this job, and until when (`app/jobs/lease.py`). A lease that lapses
    # is taken over by another instance; a stop asked of any instance reaches the owner here.
    lease_owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    stop_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())

    findings: Mapped[list[Finding]] = relationship(back_populates="job", cascade="all, delete")


class Finding(Base):
    __tablename__ = _t("findings")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey(f"{_t('jobs')}.id"), index=True)
    rule_id: Mapped[str] = mapped_column(String(16), index=True)
    severity: Mapped[str] = mapped_column(String(10), index=True)
    layer: Mapped[str] = mapped_column(String(24))
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    owner: Mapped[str] = mapped_column(String(24), index=True)
    variant: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(255))
    detail: Mapped[str] = mapped_column(Text)
    root_cause: Mapped[str] = mapped_column(Text)
    fix: Mapped[str] = mapped_column(Text)
    rebuffer_impact: Mapped[str] = mapped_column(String(12), default="none")
    count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_seen: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    evidence: Mapped[list[Any]] = mapped_column(JSON, default=list)
    layer_presence: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    job: Mapped[Job] = relationship(back_populates="findings")


class Incident(Base):
    __tablename__ = _t("incidents")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey(f"{_t('jobs')}.id"), index=True)
    variant: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    cause_finding_ids: Mapped[list[Any]] = mapped_column(JSON, default=list)
    cause_chain: Mapped[list[Any]] = mapped_column(JSON, default=list)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class PlaylistSample(Base):
    __tablename__ = _t("samples_playlist")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    variant: Mapped[str] = mapped_column(String(64))
    msn: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), default=0)
    last_msn: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), default=0)
    dsn: Mapped[int] = mapped_column(Integer, default=0)
    seg_count: Mapped[int] = mapped_column(Integer, default=0)
    target_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    window_s: Mapped[float] = mapped_column(Float, default=0.0)
    freshness_s: Mapped[float] = mapped_column(Float, default=0.0)
    http_status: Mapped[int] = mapped_column(Integer, default=0)
    ttfb_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_ms: Mapped[float] = mapped_column(Float, default=0.0)
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(16), default="UNKNOWN")

    __table_args__ = (
        Index(f"ix_{_t('samples_playlist')}_job_variant_ts", "job_id", "variant", "ts"),
        # Every rung at once, in time order: the charts and the exports read a job
        # whole. Without this the server sorts the whole run — URIs, JSON and all.
        Index(f"ix_{_t('samples_playlist')}_job_ts", "job_id", "ts"),
    )


class SegmentSample(Base):
    __tablename__ = _t("samples_segment")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    variant: Mapped[str] = mapped_column(String(64))
    msn: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), default=0)
    uri_hash: Mapped[str] = mapped_column(String(64))
    uri: Mapped[str] = mapped_column(Text)
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_declared: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_actual: Mapped[float | None] = mapped_column(Float, nullable=True)
    download_ms: Mapped[float] = mapped_column(Float, default=0.0)
    ttfb_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    http_status: Mapped[int] = mapped_column(Integer, default=0)
    measured_kbps: Mapped[float | None] = mapped_column(Float, nullable=True)
    pts_start: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    pts_end: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    av_skew_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    __table_args__ = (
        Index(f"ix_{_t('samples_segment')}_job_variant_ts", "job_id", "variant", "ts"),
        # Every rung at once, in time order: the charts and the exports read a job
        # whole. Without this the server sorts the whole run — URIs, JSON and all.
        Index(f"ix_{_t('samples_segment')}_job_ts", "job_id", "ts"),
    )


class PlayerSample(Base):
    __tablename__ = _t("samples_player")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    event: Mapped[str] = mapped_column(String(32))
    buffer_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The rendition's own bitrate, from the rung the player switched to. A ladder tops out in
    # the low tens of megabits, but this is BIGINT anyway: the column used to be a signed INT
    # and a browser reporting anything past 2^31 took the whole batch of samples down with it.
    bitrate: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    # What the player measured the network doing, which is a different quantity from the
    # bitrate above: hls.js's estimate on a small segment off a nearby CDN reads in gigabits
    # per second. Keeping the two apart is what stops the played-rung chart plotting
    # throughput spikes as if they were rung changes.
    bandwidth_bps: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    dropped_frames: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stall_duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class VirtualBufferSample(Base):
    __tablename__ = _t("virtual_buffer")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    variant: Mapped[str] = mapped_column(String(64))
    level_s: Mapped[float] = mapped_column(Float, default=0.0)
    state: Mapped[str] = mapped_column(String(16), default="PLAYING")

    __table_args__ = (
        Index(f"ix_{_t('virtual_buffer')}_job_variant_ts", "job_id", "variant", "ts"),
        # Every rung at once, in time order: the charts and the exports read a job
        # whole. Without this the server sorts the whole run — URIs, JSON and all.
        Index(f"ix_{_t('virtual_buffer')}_job_ts", "job_id", "ts"),
    )


class PlaylistSnapshot(Base):
    __tablename__ = _t("playlist_snapshots")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    variant: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(Text)
    raw: Mapped[str] = mapped_column(Text)
    msn: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), default=0)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        Index(f"ix_{_t('playlist_snapshots')}_job_variant_ts", "job_id", "variant", "ts"),
        # Every rung at once, in time order: the charts and the exports read a job
        # whole. Without this the server sorts the whole run — URIs, JSON and all.
        Index(f"ix_{_t('playlist_snapshots')}_job_ts", "job_id", "ts"),
    )


class ManifestPoll(Base):
    """One fetch of one playlist — every poll of every rendition, the master included.

    The poll log is the network record of a run: what was asked for, what came back, how long
    it took and which body it carried. The body itself lives in `ManifestBody`, once per
    distinct content, because a live playlist polled at half its target duration repeats
    itself on roughly every other poll. `seq` numbers the polls of a job in the order they
    completed, across every rendition, and is how a finding names the poll it fired on.
    """

    __tablename__ = _t("manifest_polls")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    variant: Mapped[str] = mapped_column(String(64))
    # master | video | audio | subtitles
    kind: Mapped[str] = mapped_column(String(16), default="video")
    url: Mapped[str] = mapped_column(Text)
    final_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ttfb_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_ms: Mapped[float] = mapped_column(Float, default=0.0)
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    msn: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    last_msn: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), nullable=True
    )
    # Response headers in full, the redirect chain hop by hop, and the timing split: what a
    # HAR file and a "copy as cURL" are built from.
    headers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    hops: Mapped[list[Any]] = mapped_column(JSON, default=list)
    timings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # sha256 of the body as served; empty for a poll that carried none.
    body_hash: Mapped[str] = mapped_column(String(64), default="")
    # Kept past the sample retention: a poll a finding fired on or an incident spanned.
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        Index(f"ix_{_t('manifest_polls')}_job_seq", "job_id", "seq"),
        Index(f"ix_{_t('manifest_polls')}_job_variant_ts", "job_id", "variant", "ts"),
        # A body is looked up by the polls that carried it, and the purge asks whether any
        # poll still does.
        Index(f"ix_{_t('manifest_polls')}_job_hash", "job_id", "body_hash"),
    )


class ManifestBody(Base):
    """A distinct playlist body of a job, zlib-compressed, stored once."""

    __tablename__ = _t("manifest_bodies")

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    body_hash: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer, default=0)
    body: Mapped[bytes] = mapped_column(ReportBlob)

    __table_args__ = (
        UniqueConstraint("job_id", "body_hash", name=f"uq_{_t('manifest_bodies')}_job_hash"),
    )


class Report(Base):
    __tablename__ = _t("reports")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    channel_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_type: Mapped[str] = mapped_column(String(16), default="realtime")
    format: Mapped[str] = mapped_column(String(8))
    # The report itself. Stored here so a deployment keeps nothing on local disk and a
    # report survives the container it was rendered in. Deferred: a listing reads a couple
    # of hundred rows and must not drag a megabyte of HTML along with each one.
    content: Mapped[bytes | None] = mapped_column(ReportBlob, nullable=True, deferred=True)
    # Set only when a copy was also written to disk, which is off by default.
    path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The object holding the bytes when RBA_REPORT_STORAGE=storage (local or S3).
    storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    verdict_status: Mapped[str | None] = mapped_column(String(48), nullable=True)
    owner: Mapped[str | None] = mapped_column(String(32), nullable=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_now, index=True
    )


class FindingFeedback(Base):
    """An engineer's verdict on a finding: confirmed, or a false positive.

    Kept per rule, layer and rendition of one run, and summed per rule into its precision —
    the share of reviewed findings that were real — so the rules that raise noise are named
    by the people who read them rather than guessed at.
    """

    __tablename__ = _t("finding_feedback")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(36), index=True)
    rule_id: Mapped[str] = mapped_column(String(16), index=True)
    stream_layer: Mapped[str] = mapped_column(String(16), default="PLAYBACK")
    variant: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # confirmed | false_positive
    verdict: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Acknowledgement(Base):
    """A known, accepted behaviour of one channel: the rule still fires, it no longer alarms.

    Keyed by the channel's playback URL without its query, so a new token is the same
    channel. An acknowledged finding is still measured, stored and shown — marked — and is
    left out of alerts and escalations; the verdict is computed from every finding as before.
    """

    __tablename__ = _t("acknowledgements")

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_key: Mapped[str] = mapped_column(String(255), index=True)
    channel_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rule_id: Mapped[str] = mapped_column(String(16))
    # None acknowledges the rule on every rendition of the channel.
    variant: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SettingRow(Base):
    __tablename__ = _t("settings")

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
