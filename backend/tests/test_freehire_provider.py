from app.job_sources.freehire_provider import (
    FreehireConfigurationError,
    freehire_enabled,
    normalize_freehire_job,
    search_freehire,
)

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
    try:
        search_freehire(query="data analyst")
    except FreehireConfigurationError as exc:
        assert "personal/non-commercial" in str(exc)
    else:
        raise AssertionError("Freehire personal-use gate should be enforced")

def test_freehire_normalizes_listing_and_application_url():
    job = normalize_freehire_job({
        "public_slug": "data-analyst-acme-123",
        "title": "Data Analyst",
        "company": "Acme",
        "location": "India",
        "apply_url": "https://freehire.me/api/v1/go/data-analyst-acme-123",
        "skills": ["sql", "python"],
        "description": "Analyse reporting data.",
    })
    assert job["title"] == "Data Analyst"
    assert job["url"].startswith("https://freehire.me/api/v1/go/")
    assert "sql, python" in job["description"]
