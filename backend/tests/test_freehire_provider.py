import json
from urllib.parse import parse_qs, urlparse

import pytest

from app.job_sources import freehire_provider as provider
from app.job_sources.freehire_provider import (
    FreehireConfigurationError,
    freehire_enabled,
    normalize_freehire_job,
    search_freehire,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_freehire_disabled_by_default(monkeypatch):
    monkeypatch.delenv("FREEHIRE_PERSONAL_MODE", raising=False)
    monkeypatch.delenv("FREEHIRE_API_KEY", raising=False)
    assert freehire_enabled() is False


def test_freehire_can_be_enabled_for_personal_mode(monkeypatch):
    monkeypatch.setenv("FREEHIRE_PERSONAL_MODE", "true")
    monkeypatch.delenv("FREEHIRE_API_KEY", raising=False)
    assert freehire_enabled() is True


def test_freehire_search_fails_closed_when_disabled(monkeypatch):
    monkeypatch.delenv("FREEHIRE_PERSONAL_MODE", raising=False)
    monkeypatch.delenv("FREEHIRE_API_KEY", raising=False)
    with pytest.raises(FreehireConfigurationError, match="personal/non-commercial"):
        search_freehire(query="data analyst")


def test_normalize_freehire_listing_preserves_source_metadata():
    job = normalize_freehire_job({
        "public_slug": "data-analyst-acme-123",
        "title": "Data Analyst",
        "company": "Acme",
        "location": "Mumbai, India",
        "apply_url": "https://freehire.me/api/v1/go/data-analyst-acme-123",
        "source_url": "https://jobs.lever.co/acme/123",
        "source": "lever",
        "source_type": "ats",
        "posted_at": "2026-12-20T00:00:00Z",
        "employment_type": ["full_time"],
        "work_mode": ["hybrid"],
        "seniority": ["junior"],
        "skills": ["sql", "python"],
        "description": "Analyse reporting data.",
    })
    assert job["title"] == "Data Analyst"
    assert job["url"].startswith("https://freehire.me/api/v1/go/")
    assert job["source_url"] == "https://jobs.lever.co/acme/123"
    assert job["source_type"] == "ats"
    assert job["posted_at"] == "2026-12-20T00:00:00Z"
    assert job["employment_type"] == "full_time"
    assert "sql, python" in job["description"]
    assert job["skills"] == ["sql", "python"]


def test_freehire_normalizes_wrapped_job_payload():
    job = normalize_freehire_job({
        "job": {
            "public_slug": "business-analyst-1",
            "title": "Business Analyst",
            "company": "Example",
            "apply_url": "https://freehire.me/api/v1/go/business-analyst-1",
        }
    })
    assert job["title"] == "Business Analyst"


def test_city_search_uses_city_geo_filter_and_fresher_filters(monkeypatch):
    monkeypatch.setenv("FREEHIRE_PERSONAL_MODE", "true")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return FakeResponse({
            "data": [{
                "public_slug": "graduate-analyst-1",
                "title": "Graduate Analyst",
                "company": "Example",
                "location": "Ahmedabad, India",
                "apply_url": "https://freehire.me/api/v1/go/graduate-analyst-1",
            }],
            "meta": {"total": 1, "limit": 50, "offset": 0},
        })

    monkeypatch.setattr(provider, "urlopen", fake_urlopen)
    jobs, meta = search_freehire(
        query="business analyst",
        city="Ahmedabad",
        category="business_analysis",
        seniority="intern,junior",
        employment_type="full_time,internship",
        work_mode="hybrid",
        posted_within_days=30,
        open_within_days=30,
        experience_years_max=1,
        limit=50,
    )

    params = parse_qs(urlparse(captured["url"]).query)
    assert "cities" in params and params["cities"] == ["Ahmedabad"]
    assert "countries" not in params
    assert params["seniority"] == ["intern,junior"]
    assert params["seniority_include_unspecified"] == ["true"]
    assert params["experience_years_max"] == ["1"]
    assert params["experience_include_unspecified"] == ["true"]
    assert params["employment_type"] == ["full_time,internship"]
    assert params["posted_within_days"] == ["30"]
    assert params["open_within_days"] == ["30"]
    assert params["work_mode"] == ["hybrid"]
    assert jobs[0]["title"] == "Graduate Analyst"
    assert meta["total"] == 1


def test_india_wide_search_uses_india_country_filter(monkeypatch):
    monkeypatch.setenv("FREEHIRE_PERSONAL_MODE", "true")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse({"data": [], "meta": {"total": 0}})

    monkeypatch.setattr(provider, "urlopen", fake_urlopen)
    search_freehire(query="data analyst", country_code="IN", city="")

    params = parse_qs(urlparse(captured["url"]).query)
    assert params["countries"] == ["IN"]
    assert "cities" not in params


@pytest.mark.parametrize("kwargs", [
    {"query": ""},
    {"query": "data analyst", "limit": 0},
    {"query": "data analyst", "limit": 101},
    {"query": "data analyst", "offset": 10000},
    {"query": "data analyst", "work_mode": "remote-ish"},
    {"query": "data analyst", "posted_within_days": 500},
    {"query": "data analyst", "open_within_days": 500},
])
def test_freehire_rejects_invalid_search_arguments(monkeypatch, kwargs):
    monkeypatch.setenv("FREEHIRE_PERSONAL_MODE", "true")
    with pytest.raises(FreehireConfigurationError):
        search_freehire(**kwargs)
