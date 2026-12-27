import math
import pytest

from app.job_sources.jobspy_provider import (
    JobSourceConfigurationError,
    normalize_jobspy_row,
    validate_sites,
)


def test_jobspy_sources_require_explicit_allowlist():
    with pytest.raises(JobSourceConfigurationError):
        validate_sites(["seek"], set())


def test_jobspy_allows_permitted_sources_that_are_configured():
    assert validate_sites(["seek", "glassdoor"], {"seek", "glassdoor"}) == ["seek", "glassdoor"]
    with pytest.raises(JobSourceConfigurationError):
        validate_sites(["seek", "linkedin"], {"seek", "linkedin"})


@pytest.mark.parametrize("site", ["linkedin", "indeed", "naukri"])
def test_major_platform_automation_requires_separate_authorization(site, monkeypatch):
    monkeypatch.delenv("JOBSPY_AUTHORIZED_SITES", raising=False)
    with pytest.raises(JobSourceConfigurationError, match="written platform authorisation"):
        validate_sites([site], {site})


def test_authorized_major_platform_still_requires_normal_allowlist(monkeypatch):
    monkeypatch.setenv("JOBSPY_AUTHORIZED_SITES", "linkedin")
    assert validate_sites(["linkedin"], {"linkedin"}) == ["linkedin"]


def test_jobspy_rejects_unknown_source():
    with pytest.raises(JobSourceConfigurationError):
        validate_sites(["made_up_board"], {"made_up_board"})


def test_normalize_jobspy_row_maps_documented_fields():
    row = normalize_jobspy_row({
        "title": "Data Analyst",
        "company": "Example Ltd",
        "location": "Mumbai, India",
        "job_url": "https://example.com/jobs/1",
        "description": "SQL and Python",
        "site": "seek",
        "min_amount": math.nan,
    })
    assert row["title"] == "Data Analyst"
    assert row["company"] == "Example Ltd"
    assert row["url"] == "https://example.com/jobs/1"
    assert row["source"] == "JobSpy: seek"
