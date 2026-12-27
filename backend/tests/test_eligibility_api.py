import os

os.environ.setdefault("DATABASE_URL", "sqlite://")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_candidate_passport_and_job_criteria_flow_through_api(client):
    candidate = {
        "full_name": "Example Candidate",
        "email": "candidate@example.com",
        "graduation_year": "2027",
        "degree_level": "Undergraduate",
        "discipline": "Data Science",
        "cgpa": 7.8,
        "cgpa_scale": 10,
    }
    saved_candidate = client.put("/api/candidate", json=candidate)
    assert saved_candidate.status_code == 200

    job = {
        "title": "Graduate Data Analyst",
        "company": "Example Employer",
        "eligible_degree_levels": ["Undergraduate degree in Data Science", "Statistics or a related discipline"],
        "graduation_years": ["Expected graduation in 2027 or 2028"],
        "min_cgpa": 7.0,
        "cgpa_scale": 10,
    }
    created_job = client.post("/api/jobs", json=job)
    assert created_job.status_code == 200
    job_id = created_job.json()["id"]

    assessment = client.get(f"/api/jobs/{job_id}/eligibility")
    assert assessment.status_code == 200
    result = assessment.json()
    assert result["overall_status"] == "eligible_on_known_facts"
    assert len(result["checks"]) == 4
    assert all(check["result"] == "match" for check in result["checks"])


def test_missing_candidate_fields_are_reported_as_unconfirmed(client):
    client.put(
        "/api/candidate",
        json={"full_name": "Example Candidate", "graduation_year": "2027"},
    )
    created_job = client.post(
        "/api/jobs",
        json={
            "title": "Graduate Analyst",
            "company": "Example Employer",
            "eligible_degree_levels": ["Undergraduate"],
            "min_cgpa": 7.0,
            "cgpa_scale": 10,
        },
    )
    job_id = created_job.json()["id"]

    result = client.get(f"/api/jobs/{job_id}/eligibility").json()
    assert result["overall_status"] == "needs_confirmation"
    assert all(check["result"] == "unconfirmed" for check in result["checks"])


def test_job_without_structured_criteria_does_not_claim_eligibility(client):
    created_job = client.post(
        "/api/jobs",
        json={"title": "Analyst", "company": "Example Employer"},
    )
    result = client.get(
        f"/api/jobs/{created_job.json()['id']}/eligibility"
    ).json()

    assert result["overall_status"] == "insufficient_information"
    assert result["checks"] == []


def test_candidate_cgpa_above_scale_is_rejected(client):
    response = client.put(
        "/api/candidate",
        json={"cgpa": 11, "cgpa_scale": 10},
    )
    assert response.status_code == 422



def test_company_board_discovery_endpoint_saves_normalized_jobs(client, monkeypatch):
    from app.job_sources import company_boards

    monkeypatch.setattr(
        company_boards,
        "discover_company_board",
        lambda career_url, query="", limit=30: (
            [{
                "title": "Graduate Data Analyst",
                "company": "Example Analytics",
                "location": "Mumbai",
                "description": "Python and SQL.",
                "url": "https://boards.greenhouse.io/example/jobs/123",
                "source": "Greenhouse",
            }],
            {"provider": "Greenhouse", "board": "example", "endpoint_type": "public_postings"},
        ),
    )
    response = client.post(
        "/api/jobs/discover/company-board",
        json={"career_url": "https://boards.greenhouse.io/example", "query": "data"},
    )

    assert response.status_code == 200
    assert response.json()["found"] == 1
    assert response.json()["added"] == 1
    saved = client.get("/api/jobs").json()
    assert saved[0]["title"] == "Graduate Data Analyst"
    assert saved[0]["source"] == "Greenhouse"


def test_job_source_status_does_not_expose_secrets(client, monkeypatch):
    monkeypatch.setenv("FREEHIRE_PERSONAL_MODE", "true")
    monkeypatch.setenv("FREEHIRE_API_KEY", "secret-do-not-return")
    monkeypatch.setenv("JOBSPY_ALLOWED_SITES", "seek")
    monkeypatch.delenv("JOBSPY_AUTHORIZED_SITES", raising=False)

    response = client.get("/api/jobs/sources")

    assert response.status_code == 200
    body = response.json()
    assert body["freehire"]["enabled"] is True
    assert body["jobspy"]["allowed_sites"] == ["seek"]
    assert "secret-do-not-return" not in response.text
    assert body["company_board_apis"] == ["Greenhouse", "Lever", "Ashby"]



def test_india_freehire_search_saves_rich_listing_metadata(client, monkeypatch):
    from app.job_sources import freehire_provider

    captured = {}

    def fake_search(**kwargs):
        captured.update(kwargs)
        return ([{
            "title": "Graduate Business Analyst",
            "company": "Example India",
            "location": "Ahmedabad, India",
            "description": "SQL, Excel and stakeholder reporting.",
            "url": "https://freehire.me/api/v1/go/graduate-business-analyst",
            "source": "Freehire · greenhouse",
            "source_type": "ats",
            "source_url": "https://boards.greenhouse.io/example/jobs/1",
            "external_id": "graduate-business-analyst-1",
            "posted_at": "2026-12-24T00:00:00Z",
            "application_deadline": "",
            "work_mode": "hybrid",
            "employment_type": "full_time",
            "seniority": "junior",
            "skills": ["sql", "excel"],
        }], {"total": 1, "limit": 50, "offset": 0})

    monkeypatch.setattr(freehire_provider, "search_freehire", fake_search)
    response = client.post(
        "/api/jobs/discover/freehire",
        json={
            "query": "business analyst",
            "country_code": "IN",
            "city": "Ahmedabad",
            "category": "business_analysis",
            "seniority": "intern,junior",
            "employment_type": "full_time,internship",
            "work_mode": "hybrid",
            "posted_within_days": 30,
            "experience_years_max": 1,
            "limit": 50,
            "offset": 0,
        },
    )

    assert response.status_code == 200
    assert response.json()["found"] == 1
    assert response.json()["added"] == 1
    assert captured["country_code"] == "IN"
    assert captured["city"] == "Ahmedabad"
    assert captured["open_within_days"] == 30
    saved = client.get("/api/jobs").json()[0]
    assert saved["source_type"] == "ats"
    assert saved["source_url"] == "https://boards.greenhouse.io/example/jobs/1"
    assert saved["posted_at"] == "2026-12-24T00:00:00Z"
    assert saved["skills"] == ["sql", "excel"]


def test_google_jobs_endpoint_saves_search_results(client, monkeypatch):
    from app.job_sources import google_jobs_provider

    monkeypatch.setattr(
        google_jobs_provider,
        "search_google_jobs",
        lambda **kwargs: (
            [{
                "title": "Financial Analyst",
                "company": "Example Bank",
                "location": "Mumbai, India",
                "description": "Financial reporting and analysis.",
                "url": "https://careers.example.com/jobs/fin-1",
                "source": "Google Jobs · Company careers",
                "source_type": "aggregator",
                "source_url": "https://google.example/jobs/1",
                "external_id": "google-job-1",
                "posted_at": "2 days ago",
                "application_deadline": "",
                "work_mode": "",
                "employment_type": "Full-time",
                "seniority": "",
                "skills": [],
            }],
            {"provider": "Google Jobs via SerpApi", "total_results": 1},
        ),
    )
    response = client.post(
        "/api/jobs/discover/google",
        json={"query": "financial analyst fresher", "location": "India", "limit": 20},
    )

    assert response.status_code == 200
    assert response.json()["found"] == 1
    saved = client.get("/api/jobs").json()[0]
    assert saved["company"] == "Example Bank"
    assert saved["source_type"] == "aggregator"
    assert saved["source_url"] == "https://google.example/jobs/1"


def test_source_status_reports_google_jobs_without_exposing_key(client, monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "serpapi-test-secret")
    response = client.get("/api/jobs/sources")

    assert response.status_code == 200
    assert response.json()["google_jobs"]["enabled"] is True
    assert "serpapi-test-secret" not in response.text
