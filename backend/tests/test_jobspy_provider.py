import math
import pytest

from app.job_sources.jobspy_provider import (
    JobSourceConfigurationError,
    normalize_jobspy_row,
    validate_sites,
)

def test_jobspy_sources_require_explicit_allowlist():
    with pytest.raises(JobSourceConfigurationError):
        validate_sites(["naukri"], set())

def test_jobspy_allows_only_configured_sources():
    assert validate_sites(["naukri", "indeed"], {"naukri", "indeed"}) == ["naukri", "indeed"]
    with pytest.raises(JobSourceConfigurationError):
        validate_sites(["naukri", "linkedin"], {"naukri"})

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
        "site": "naukri",
        "min_amount": math.nan,
    })
    assert row["title"] == "Data Analyst"
    assert row["company"] == "Example Ltd"
    assert row["url"] == "https://example.com/jobs/1"
    assert row["source"] == "JobSpy: naukri"
