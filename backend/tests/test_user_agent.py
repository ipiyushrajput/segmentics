"""What the analyzer identifies as, and that the Settings selection actually applies.

A CDN or a packager can serve differently per User-Agent, so the profile a run went out as
is part of what the run measured. Two things have to hold for that to mean anything: each
platform profile sends a string that platform sends, and the selection has to reach the
requests. A run can also go out as any string at all through the `custom` profile.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.analysis.engine import SessionOptions
from app.api.schemas import JobOptionsIn
from app.config import (
    CUSTOM_UA_PROFILE,
    DEFAULT_UA_PROFILE,
    FALLBACK_USER_AGENT,
    USER_AGENT_PROFILE_TABLE,
    USER_AGENT_PROFILES,
    default_ua_profile,
    resolve_user_agent,
    set_default_ua_profile,
)
from app.main import create_app
from app.net.fetcher import Fetcher

# One platform family per profile, and the token in its string that identifies it.
PLATFORM_MARKERS = {
    "chrome": "Chrome/",
    "safari_macos": "Macintosh",
    "safari_ios": "iPhone",
    "tizen": "Tizen",
    "webos": "Web0S",
    "android_tv": "Android",
    "fire_tv": "AFT",
    "roku": "Roku/",
    "apple_tv": "Apple TV",
}

CUSTOM = "MyCTV/2.0 (Linux; HbbTV/1.6.1) StreamTest"


@pytest.fixture(autouse=True)
def restore_default() -> Iterator[None]:
    """The default is process state, so a test that changes it puts it back."""
    before = default_ua_profile()
    try:
        yield
    finally:
        set_default_ua_profile(before)


# -- the table ---------------------------------------------------------------


@pytest.mark.parametrize("profile", sorted(PLATFORM_MARKERS))
def test_each_platform_sends_a_string_that_names_it(profile: str) -> None:
    assert PLATFORM_MARKERS[profile] in USER_AGENT_PROFILES[profile]


def test_the_table_offers_one_tizen_profile_and_a_custom_one() -> None:
    assert [p for p in USER_AGENT_PROFILES if "tizen" in p] == ["tizen"]
    assert CUSTOM_UA_PROFILE in USER_AGENT_PROFILE_TABLE
    assert USER_AGENT_PROFILES[CUSTOM_UA_PROFILE] == ""


def test_every_profile_carries_a_label_for_the_picker() -> None:
    assert all(p.label for p in USER_AGENT_PROFILE_TABLE.values())
    assert USER_AGENT_PROFILE_TABLE[DEFAULT_UA_PROFILE].label == "Chrome (desktop)"


# -- the selection actually applying -----------------------------------------


def test_a_job_that_names_no_profile_takes_the_settings_default() -> None:
    set_default_ua_profile("webos")

    options = JobOptionsIn().to_session_options(duration_s=60.0, default_record=False)

    assert options.ua_profile == "webos"


def test_a_job_that_names_a_profile_keeps_it() -> None:
    """A per-analysis override outranks the deployment default, as the forms promise."""
    set_default_ua_profile("chrome")

    options = JobOptionsIn(ua_profile="roku").to_session_options(
        duration_s=60.0, default_record=False
    )

    assert options.ua_profile == "roku"


def test_a_profile_that_is_not_declared_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown User-Agent profile"):
        JobOptionsIn(ua_profile="tizen99")


def test_a_stored_default_that_no_longer_exists_falls_back_rather_than_sticking() -> None:
    """A stale id must not silently become somebody else's User-Agent."""
    assert set_default_ua_profile("tizen99") == DEFAULT_UA_PROFILE


def test_custom_cannot_be_the_default_because_it_carries_no_string() -> None:
    assert set_default_ua_profile(CUSTOM_UA_PROFILE) == DEFAULT_UA_PROFILE


# -- the custom profile ------------------------------------------------------


def test_a_custom_profile_sends_the_string_the_job_gives() -> None:
    options = JobOptionsIn(
        ua_profile=CUSTOM_UA_PROFILE, custom_user_agent=f"  {CUSTOM}  "
    ).to_session_options(duration_s=60.0, default_record=False)

    assert options.custom_user_agent == CUSTOM
    fetcher = Fetcher(ua_profile=options.ua_profile, custom_user_agent=options.custom_user_agent)
    assert fetcher.default_headers["User-Agent"] == CUSTOM


def test_a_custom_profile_without_a_string_is_refused() -> None:
    with pytest.raises(ValueError, match="needs a User-Agent string"):
        JobOptionsIn(ua_profile=CUSTOM_UA_PROFILE)


def test_a_custom_string_with_a_line_break_is_refused() -> None:
    """A header value with a line break is a header injection, not a User-Agent."""
    with pytest.raises(ValueError, match="single line"):
        JobOptionsIn(ua_profile=CUSTOM_UA_PROFILE, custom_user_agent="a\r\nX-Evil: 1")


def test_a_custom_string_is_ignored_for_a_listed_profile() -> None:
    options = JobOptionsIn(ua_profile="tizen", custom_user_agent=CUSTOM).to_session_options(
        duration_s=60.0, default_record=False
    )

    assert options.custom_user_agent == ""
    assert (
        resolve_user_agent(options.ua_profile, options.custom_user_agent)
        == (USER_AGENT_PROFILES["tizen"])
    )


def test_an_unknown_profile_resolves_to_the_fallback_string() -> None:
    assert resolve_user_agent("nope") == FALLBACK_USER_AGENT
    assert resolve_user_agent(CUSTOM_UA_PROFILE, "   ") == FALLBACK_USER_AGENT


# -- what goes out on the wire -----------------------------------------------


def test_the_shared_client_sends_the_selected_profile() -> None:
    """Every outbound request is built from one client, so this is the one place to check."""
    for profile in PLATFORM_MARKERS:
        fetcher = Fetcher(ua_profile=profile)
        assert fetcher.default_headers["User-Agent"] == USER_AGENT_PROFILES[profile]


@pytest.mark.asyncio()
async def test_a_subprocess_that_fetches_a_url_carries_the_user_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`probe_url` takes a User-Agent, so a URL path cannot go out as `Lavf/…` and quietly
    measure a different response than the analysis did."""
    import shutil

    from app.media import ffprobe

    captured: dict[str, list[str]] = {}

    async def fake_run(argv: list[str], **_: object) -> tuple[int, bytes, bytes]:
        captured["argv"] = argv
        return 0, b"{}", b""

    monkeypatch.setattr(shutil, "which", lambda _name: "/usr/bin/ffprobe")
    monkeypatch.setattr(ffprobe, "_run", fake_run)

    tizen = USER_AGENT_PROFILES["tizen"]
    await ffprobe.probe_url("https://example.invalid/a.m3u8", user_agent=tizen)

    argv = captured["argv"]
    assert "-user_agent" in argv
    assert argv[argv.index("-user_agent") + 1] == tizen


# -- what the run records about itself ---------------------------------------


def test_a_run_records_the_string_it_went_out_as_not_only_the_profile_id() -> None:
    """`safari_ios` means nothing to somebody replaying these URLs by hand; the string does."""
    public = SessionOptions(ua_profile="safari_ios").public()

    assert public["ua_profile"] == "safari_ios"
    assert public["user_agent"] == USER_AGENT_PROFILES["safari_ios"]


def test_a_custom_run_records_its_own_string() -> None:
    public = SessionOptions(ua_profile=CUSTOM_UA_PROFILE, custom_user_agent=CUSTOM).public()

    assert public["user_agent"] == CUSTOM


def test_the_report_appendix_states_the_user_agent() -> None:
    from app.reports.render_html import TEMPLATE_DIR

    source = (TEMPLATE_DIR / "report.html.j2").read_text()

    assert "What the analyzer identified as" in source
    assert "{{ user_agent }}" in source
    assert "{{ ua_profile }}" in source


def test_the_evidence_bundle_readme_states_the_user_agent() -> None:
    """Evidence that cannot be replayed under the same conditions is not evidence."""
    from app.reports.service import _bundle_readme

    class _Handle:
        id = "job-1"
        channel_name = "Fixture HD"
        result = None
        options = SessionOptions(ua_profile="webos")
        session = None

    readme = _bundle_readme(_Handle(), decrypt_evidence=False)  # type: ignore[arg-type]

    assert "webos" in readme
    assert USER_AGENT_PROFILES["webos"] in readme


# -- what a page is told -----------------------------------------------------


def test_the_settings_endpoint_serves_the_whole_table() -> None:
    """The client holds no second copy; it renders what the requests are actually made with."""
    with TestClient(create_app()) as client:
        body = client.get("/api/settings").json()

    served = {row["id"]: row for row in body["ua_profiles"]}
    assert set(USER_AGENT_PROFILE_TABLE) == set(served)
    assert served["tizen"]["user_agent"] == USER_AGENT_PROFILES["tizen"]
    assert served["custom"]["user_agent"] == ""


def test_custom_cannot_be_saved_as_the_settings_default() -> None:
    with TestClient(create_app()) as client:
        response = client.put("/api/settings", json={"preferences": {"ua_profile": "custom"}})

    assert response.status_code == 400
