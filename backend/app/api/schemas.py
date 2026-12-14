"""Request and response models shared by the REST routers."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.analysis.engine import OPTIONAL_CHECK_SETS, SessionOptions
from app.config import CUSTOM_UA_PROFILE, USER_AGENT_PROFILES, default_ua_profile

AGING_PRESETS_MINUTES = (15, 30, 60, 180, 360, 720, 1440)


class JobOptionsIn(BaseModel):
    """Job options (§1.3). Clear keys are held in memory and never persisted or printed."""

    # Empty means "whatever Settings says", resolved at `to_session_options` rather than at
    # class definition: a literal default here is read once at import and never changes, which
    # is how the Settings selection came to be stored and ignored.
    ua_profile: str = ""
    # The exact string to send when `ua_profile` is "custom" (any CTV or device not listed).
    custom_user_agent: str = Field(default="", max_length=512)
    check_sets: list[str] = Field(default_factory=list)
    renditions: list[str] | None = None
    record_evidence: bool | None = None
    # Write every segment of every analysed rendition to the recordings folder.
    record_stream: bool = False
    clear_keys: dict[str, str] = Field(default_factory=dict)
    vpb_mode: Literal["STRICT", "NORMAL", "OUTAGE_ONLY"] | None = None
    nth_segment_sampling: int | None = Field(default=None, ge=1, le=50)

    @field_validator("ua_profile")
    @classmethod
    def _known_profile(cls, value: str) -> str:
        if value and value not in USER_AGENT_PROFILES:
            raise ValueError(f"Unknown User-Agent profile: {value}")
        return value

    @field_validator("custom_user_agent")
    @classmethod
    def _printable(cls, value: str) -> str:
        value = value.strip()
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError("The custom User-Agent must be a single line of printable text")
        return value

    @model_validator(mode="after")
    def _custom_needs_a_string(self) -> JobOptionsIn:
        if self.ua_profile == CUSTOM_UA_PROFILE and not self.custom_user_agent:
            raise ValueError("The custom User-Agent profile needs a User-Agent string")
        return self

    @field_validator("check_sets")
    @classmethod
    def _known_check_sets(cls, value: list[str]) -> list[str]:
        unknown = [name for name in value if name not in OPTIONAL_CHECK_SETS]
        if unknown:
            raise ValueError(f"Unknown check set(s): {unknown}")
        return value

    def to_session_options(
        self, *, duration_s: float, default_record: bool, record_mode: str = "full"
    ) -> SessionOptions:
        return SessionOptions(
            duration_s=duration_s,
            ua_profile=self.ua_profile or default_ua_profile(),
            custom_user_agent=self.custom_user_agent
            if self.ua_profile == CUSTOM_UA_PROFILE
            else "",
            check_sets=("baseline", *dict.fromkeys(self.check_sets)),
            renditions=tuple(self.renditions) if self.renditions else None,
            record_evidence=self.record_evidence
            if self.record_evidence is not None
            else default_record,
            clear_keys=dict(self.clear_keys),
            vpb_mode=self.vpb_mode,
            nth_segment_sampling=self.nth_segment_sampling,
            snapshot_mode=duration_s <= 300,
            record_stream=self.record_stream,
            record_mode=record_mode,
        )


class UrlSet(BaseModel):
    playback_url: str = Field(min_length=8)
    origin_url: str | None = None
    cdn_url: str | None = None
    ssai_url: str | None = None
    channel_name: str | None = None

    @field_validator("playback_url", "origin_url", "cdn_url", "ssai_url")
    @classmethod
    def _absolute(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("URLs must be absolute and start with http:// or https://")
        return value


class RealtimeSessionIn(UrlSet):
    options: JobOptionsIn = Field(default_factory=JobOptionsIn)
    # Realtime runs until stopped; this is the upper bound the session manager enforces.
    max_duration_minutes: int = Field(default=120, ge=1, le=1440)


class AgingJobIn(UrlSet):
    duration_minutes: int = Field(default=60, ge=1, le=1440)
    options: JobOptionsIn = Field(default_factory=JobOptionsIn)


class BulkJobIn(BaseModel):
    mode: Literal["snapshot", "aging"] = "snapshot"
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    concurrency: int = Field(default=5, ge=1, le=50)
    options: JobOptionsIn = Field(default_factory=JobOptionsIn)


class JobSummaryOut(BaseModel):
    id: str
    type: str
    status: str
    channel_name: str
    progress: float
    elapsed_s: float
    remaining_s: float
    counts: dict[str, int] = Field(default_factory=dict)
    verdict: dict[str, Any] | None = None
    error: str | None = None
