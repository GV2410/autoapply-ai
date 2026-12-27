import json
from urllib.parse import parse_qs, urlparse

import pytest

from app.job_sources import google_jobs_provider as provider
from app.job_sources.google_jobs_provider import (
    GoogleJobsConfigurationError,
    google_jobs_enabled,
    normalize_google_job,
    search_google_jobs,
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


def test_google_jobs_is_disabled_without_serpapi_key(monkeypatch):
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    assert google_jobs_enabled() is False
    with pytest.raises(GoogleJobsConfigurationError, match="SerpApi key"):
        search_google_jobs(query="data analyst")


def test_normalize_google_job_keeps_apply_and_source_links():
    job = normalize_google_job({
        "job_id": "abc123",
        "title": "Graduate Business Analyst",
        "company_name": "Example India",
        "location": "Mumbai, Maharashtra, India",
        "description": "Support reporting and stakeholder analysis.",
        "via": "Naukri",
        "share_link": "https://www.google.com/search?jobs=abc123",
        "apply_options": [{"title": "Apply on company site", "link": "https://careers.example/jobs/1"}],
        "detected_extensions": {
            "posted_at": "3 days ago",
            "schedule_type": "Full-time",
            "work_from_home": False,
        },
    })
    assert job["title"] == "Graduate Business Analyst"
    assert job["url"] == "https://careers.example/jobs/1"
    assert job["source_url"] == "https://www.google.com/search?jobs=abc123"
    assert job["source_type"] == "aggregator"
    assert job["posted_at"] == "3 days ago"
    assert job["employment_type"] == "Full-time"


def test_google_jobs_search_for_india_uses_india_locale_and_location(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "test-secret")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return FakeResponse({
            "jobs_results": [{
                "job_id": "1",
                "title": "Data Analyst",
                "company_name": "Example",
                "location": "Ahmedabad, India",
                "share_link": "https://google.example/job/1",
            }],
            "search_metadata": {"status": "Success"},
        })

    monkeypatch.setattr(provider, "urlopen", fake_urlopen)
    jobs, meta = search_google_jobs(
        query="data analyst fresher",
        location="Ahmedabad, Gujarat, India",
        limit=10,
    )

    params = parse_qs(urlparse(captured["url"]).query)
    assert params["engine"] == ["google_jobs"]
    assert params["q"] == ["data analyst fresher"]
    assert params["location"] == ["Ahmedabad, Gujarat, India"]
    assert params["gl"] == ["in"]
    assert params["hl"] == ["en"]
    assert params["api_key"] == ["test-secret"]
    assert len(jobs) == 1
    assert jobs[0]["company"] == "Example"
    assert meta["provider"] == "Google Jobs via SerpApi"
