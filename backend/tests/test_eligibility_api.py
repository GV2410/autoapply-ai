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
    assert body["india_search"]["sources"]["himalayas"]["enabled"] is True
    assert body["india_search"]["sources"]["adzuna"]["enabled"] is False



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



def test_application_pipeline_is_idempotent_and_status_can_be_updated(client):
    job = client.post(
        "/api/jobs",
        json={"title": "Business Analyst", "company": "Example Co", "location": "Ahmedabad"},
    ).json()
    first = client.post("/api/applications", json={"job_id": job["id"], "status": "Saved"})
    second = client.post("/api/applications", json={"job_id": job["id"], "status": "Saved"})

    assert first.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert len(client.get("/api/applications").json()) == 1

    updated = client.patch(
        f"/api/applications/{first.json()['id']}",
        json={"status": "Applied", "notes": "Submitted through employer website"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "Applied"
    listed = client.get("/api/applications").json()
    assert listed[0]["notes"] == "Submitted through employer website"


def test_application_pipeline_rejects_unsupported_status(client):
    job = client.post("/api/jobs", json={"title": "Analyst", "company": "Example"}).json()
    response = client.post(
        "/api/applications",
        json={"job_id": job["id"], "status": "Maybe"},
    )
    assert response.status_code == 422


def test_job_list_returns_clean_text_for_legacy_html_descriptions(client):
    client.post(
        "/api/jobs",
        json={
            "title": "Graduate Analyst",
            "company": "Example Co",
            "description": "<p><strong>Responsibilities:</strong> Analyse data &amp; build reports.</p>",
        },
    )

    listed = client.get("/api/jobs").json()
    assert listed[0]["description"] == "Responsibilities: Analyse data & build reports."
    assert "<p>" not in listed[0]["description"]


def test_job_analysis_returns_evidence_and_only_applies_when_requested(client):
    created = client.post(
        "/api/jobs",
        json={
            "title": "Graduate Business Analyst",
            "company": "Example India",
            "description": (
                "<p>2027 Batch. Undergraduate degree in Data Science or Statistics.</p>"
                "<p>Minimum 7.0 CGPA out of 10. Freshers welcome.</p>"
                "<p>Skills: Excel, SQL and Power BI. Hybrid role.</p>"
            ),
        },
    ).json()
    job_id = created["id"]

    preview = client.post(
        f"/api/jobs/{job_id}/analyse",
        json={"apply_suggestions": False},
    )
    assert preview.status_code == 200
    preview_data = preview.json()
    assert preview_data["applied_fields"] == []
    assert "Undergraduate" in preview_data["extracted"]["degree_levels"]
    assert "Data Science" in preview_data["extracted"]["disciplines"]
    assert preview_data["extracted"]["graduation_years"] == ["2027"]
    assert preview_data["extracted"]["min_cgpa"] == 7.0
    assert preview_data["extracted"]["evidence"]

    applied = client.post(
        f"/api/jobs/{job_id}/analyse",
        json={"apply_suggestions": True},
    )
    assert applied.status_code == 200
    applied_data = applied.json()
    assert {"degree_levels", "disciplines", "graduation_years", "cgpa", "skills"}.issubset(
        set(applied_data["applied_fields"])
    )

    eligibility = client.get(f"/api/jobs/{job_id}/eligibility").json()
    assert eligibility["overall_status"] == "needs_confirmation"


def test_job_analysis_does_not_overwrite_manual_criteria(client):
    created = client.post(
        "/api/jobs",
        json={
            "title": "Analyst",
            "company": "Example",
            "description": "Undergraduate degree in Data Science. Python and SQL required.",
            "eligible_degree_levels": ["Postgraduate"],
        },
    ).json()

    result = client.post(
        f"/api/jobs/{created['id']}/analyse",
        json={"apply_suggestions": True},
    )
    assert result.status_code == 200
    assert "degree_levels" not in result.json()["applied_fields"]
    saved = client.get("/api/jobs").json()[0]
    assert saved["eligible_degree_levels"] == ["Postgraduate"]



def test_preparation_studio_generates_and_preserves_editable_application_drafts(client):
    client.put(
        "/api/candidate",
        json={
            "full_name": "Gwal Buddhadev",
            "email": "gwal@example.com",
            "education": "BSc Data Science",
            "skills": "Python, SQL, Excel",
            "graduation_year": "2027",
        },
    )
    job = client.post(
        "/api/jobs",
        json={
            "title": "Graduate Business Analyst",
            "company": "Example India",
            "location": "Ahmedabad",
            "url": "https://careers.example.com/jobs/123",
            "skills": ["SQL", "Excel"],
            "description": "Graduate role requiring SQL and Excel skills.",
        },
    ).json()
    application = client.post(
        "/api/applications",
        json={"job_id": job["id"], "status": "Saved"},
    ).json()
    application_id = application["id"]

    initial = client.get(f"/api/applications/{application_id}/preparation")
    assert initial.status_code == 200
    assert initial.json()["readiness"]["percentage"] >= 0

    generated = client.post(
        f"/api/applications/{application_id}/preparation/generate",
        json={"regenerate": False},
    )
    assert generated.status_code == 200
    generated_data = generated.json()
    assert "Graduate Business Analyst" in generated_data["cover_letter_draft"]
    assert len(generated_data["application_answers"]) == 3
    assert generated_data["preserved_existing_drafts"] is False

    edited_letter = generated_data["cover_letter_draft"] + "\n\nCandidate-edited paragraph."
    answer = generated_data["application_answers"][0]
    updated = client.put(
        f"/api/applications/{application_id}/preparation",
        json={
            "cover_letter_draft": edited_letter,
            "answer_updates": [{"id": answer["id"], "answer": "My edited introduction."}],
            "review_flags": {
                "requirements_reviewed": True,
                "cover_letter_reviewed": True,
            },
        },
    )
    assert updated.status_code == 200
    assert updated.json()["cover_letter_draft"] == edited_letter
    assert updated.json()["application_answers"][0]["answer"] == "My edited introduction."
    assert updated.json()["readiness"]["completed"] >= 2

    second_generate = client.post(
        f"/api/applications/{application_id}/preparation/generate",
        json={"regenerate": False},
    )
    assert second_generate.status_code == 200
    assert second_generate.json()["preserved_existing_drafts"] is True
    assert second_generate.json()["cover_letter_draft"] == edited_letter

    explicit_regenerate = client.post(
        f"/api/applications/{application_id}/preparation/generate",
        json={"regenerate": True},
    )
    assert explicit_regenerate.status_code == 200
    assert explicit_regenerate.json()["preserved_existing_drafts"] is False
    assert "Candidate-edited paragraph." not in explicit_regenerate.json()["cover_letter_draft"]


def test_preparation_update_rejects_unknown_checklist_flags(client):
    job = client.post("/api/jobs", json={"title": "Analyst", "company": "Example"}).json()
    application = client.post("/api/applications", json={"job_id": job["id"]}).json()
    response = client.put(
        f"/api/applications/{application['id']}/preparation",
        json={"review_flags": {"fake_submitted": True}},
    )
    assert response.status_code == 422


def test_preparation_studio_returns_404_for_unknown_application(client):
    assert client.get("/api/applications/99999/preparation").status_code == 404
    assert client.post(
        "/api/applications/99999/preparation/generate",
        json={"regenerate": False},
    ).status_code == 404



def test_candidate_story_bank_create_list_and_delete(client):
    client.put(
        "/api/candidate",
        json={
            "full_name": "Example Candidate",
            "voice_preference": "direct",
            "voice_sample": "I prefer short, straightforward sentences.",
        },
    )
    created = client.post(
        "/api/candidate/stories",
        json={
            "category": "internship",
            "title": "Operations reporting internship",
            "situation": "The team had separate spreadsheets and could not track weekly changes.",
            "actions": "I cleaned the files, joined the tables and built a weekly report in Excel.",
            "result": "The team could review the same weekly numbers in one place.",
            "learning": "I learned to check data quality before sharing metrics.",
            "skills": ["Excel", "data cleaning", "reporting"],
        },
    )
    assert created.status_code == 200
    story_id = created.json()["id"]

    listed = client.get("/api/candidate/stories")
    assert listed.status_code == 200
    assert listed.json()[0]["title"] == "Operations reporting internship"
    assert listed.json()[0]["skills"] == ["Excel", "data cleaning", "reporting"]

    removed = client.delete(f"/api/candidate/stories/{story_id}")
    assert removed.status_code == 200
    assert client.get("/api/candidate/stories").json() == []


def test_india_aggregated_search_merges_providers_and_deduplicates(client, monkeypatch):
    from app.job_sources import adzuna_provider, freehire_provider, google_jobs_provider, himalayas_provider

    monkeypatch.setattr(freehire_provider, "freehire_enabled", lambda: False)
    monkeypatch.setattr(google_jobs_provider, "google_jobs_enabled", lambda: False)
    monkeypatch.setattr(adzuna_provider, "adzuna_enabled", lambda: True)

    adzuna_item = {
        "title": "Graduate Business Analyst",
        "company": "Example India",
        "location": "Ahmedabad, Gujarat",
        "description": "Work with Excel and SQL.",
        "url": "https://adzuna.example/jobs/123",
        "source": "Adzuna",
        "source_type": "aggregator",
        "source_url": "https://www.adzuna.in/",
        "external_id": "adzuna-123",
        "posted_at": "2026-12-27T00:00:00Z",
        "employment_type": "full_time",
        "work_mode": "",
        "seniority": "",
        "skills": [],
        "salary_min": 400000,
        "salary_max": 600000,
        "salary_currency": "INR",
        "salary_period": "",
    }
    himalayas_item = {
        "title": "Remote Data Analyst Intern",
        "company": "Remote Example",
        "location": "Remote · India eligible",
        "description": "Support reporting and data analysis.",
        "url": "https://company.example/careers/remote-intern",
        "source": "Himalayas",
        "source_type": "remote_api",
        "source_url": "https://himalayas.app",
        "external_id": "himalayas-456",
        "posted_at": "2026-12-26T00:00:00+00:00",
        "application_deadline": "",
        "work_mode": "remote",
        "employment_type": "internship",
        "seniority": "Entry-level",
        "skills": ["SQL", "reporting"],
        "salary_min": None,
        "salary_max": None,
        "salary_currency": "",
        "salary_period": "",
    }
    monkeypatch.setattr(adzuna_provider, "search_adzuna", lambda **kwargs: ([adzuna_item], {"provider": "Adzuna", "count": 1}))
    monkeypatch.setattr(himalayas_provider, "search_himalayas", lambda **kwargs: ([himalayas_item], {"provider": "Himalayas", "count": 1}))

    payload = {
        "query": "Business Analyst",
        "country_code": "IN",
        "city": "Ahmedabad",
        "seniority": "intern,junior",
        "employment_type": "full_time,internship",
        "work_mode": "",
        "posted_within_days": 30,
        "experience_years_max": 2,
        "limit": 20,
        "offset": 0,
    }
    response = client.post("/api/jobs/discover/india", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["found"] == 2
    assert data["added"] == 2
    assert data["successful_sources"] == ["Adzuna", "Himalayas"]
    assert data["sources"]["Freehire"]["status"] == "not_configured"

    # Same source records are recognised on a repeated search and their freshness is refreshed.
    second = client.post("/api/jobs/discover/india", json=payload)
    assert second.status_code == 200
    assert second.json()["added"] == 0
    assert second.json()["skipped"] == 2

    saved = client.get("/api/jobs").json()
    assert len(saved) == 2
    assert all(item["last_seen_at"] for item in saved)
    assert any(item["salary_min"] == 400000 for item in saved)


def test_india_aggregated_search_keeps_success_when_one_provider_fails(client, monkeypatch):
    from app.job_sources import adzuna_provider, freehire_provider, google_jobs_provider, himalayas_provider

    monkeypatch.setattr(freehire_provider, "freehire_enabled", lambda: False)
    monkeypatch.setattr(google_jobs_provider, "google_jobs_enabled", lambda: False)
    monkeypatch.setattr(adzuna_provider, "adzuna_enabled", lambda: True)
    monkeypatch.setattr(
        adzuna_provider,
        "search_adzuna",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("Adzuna temporarily unavailable")),
    )
    monkeypatch.setattr(himalayas_provider, "search_himalayas", lambda **kwargs: ([], {"provider": "Himalayas", "count": 0}))

    response = client.post("/api/jobs/discover/india", json={"query": "Data Analyst", "city": "Ahmedabad"})
    assert response.status_code == 200
    assert response.json()["sources"]["Adzuna"]["status"] == "error"
    assert response.json()["sources"]["Himalayas"]["status"] == "success"


def test_humanize_endpoint_requires_explicit_local_processing_consent(client, monkeypatch):
    job = client.post("/api/jobs", json={"title": "Analyst", "company": "Example"}).json()
    application = client.post("/api/applications", json={"job_id": job["id"]}).json()
    response = client.post(
        f"/api/applications/{application['id']}/preparation/humanize",
        json={"confirm_local_processing": False},
    )
    assert response.status_code == 400


def test_humanize_endpoint_saves_only_validated_local_rewrite(client, monkeypatch):
    client.put(
        "/api/candidate",
        json={
            "full_name": "Example Candidate",
            "education": "BSc Data Science",
            "skills": "SQL, Excel",
            "voice_preference": "direct",
            "voice_sample": "I like direct, clear wording.",
        },
    )
    job = client.post("/api/jobs", json={"title": "Business Analyst", "company": "Example"}).json()
    application = client.post("/api/applications", json={"job_id": job["id"]}).json()

    from app import ollama_writer
    monkeypatch.setattr(
        ollama_writer,
        "humanize_application_materials",
        lambda **kwargs: {
            "cover_letter_draft": "Hello. Here is a direct, specific draft.",
            "application_answers": [
                {"id": "tell-us-about-yourself", "question": "Tell us about yourself.", "answer": "I study data science and have worked with SQL.", "evidence": ["BSc Data Science"]},
                {"id": "why-this-role", "question": "Why this role?", "answer": "The role connects with the reporting work I want to do.", "evidence": ["Business Analyst"]},
                {"id": "relevant-skills", "question": "Relevant skills?", "answer": "I have used SQL and Excel in my studies.", "evidence": ["SQL", "Excel"]},
            ],
            "writing_method": "local_ollama",
            "model": "qwen3:1.7b",
            "notice": "Rewritten on this PC.",
        },
    )
    response = client.post(
        f"/api/applications/{application['id']}/preparation/humanize",
        json={"confirm_local_processing": True},
    )
    assert response.status_code == 200
    assert response.json()["cover_letter_draft"] == "Hello. Here is a direct, specific draft."
    assert response.json()["writing_method"] == "local_ollama"
    assert response.json()["application_answers"][0]["answer"].startswith("I study data science")



def test_expired_himalayas_listing_is_hidden_from_discovery_but_remains_in_pipeline(client):
    expired = client.post(
        "/api/jobs",
        json={
            "title": "Expired Remote Analyst",
            "company": "Remote Example",
            "location": "Remote · India eligible",
            "url": "https://employer.example/expired",
            "source": "Himalayas",
            "source_type": "remote_api",
            "source_url": "https://himalayas.app",
            "work_mode": "remote",
            "application_deadline": "2026-01-01T00:00:00+00:00",
        },
    ).json()
    active = client.post(
        "/api/jobs",
        json={
            "title": "Open Remote Analyst",
            "company": "Remote Example",
            "location": "Remote · India eligible",
            "url": "https://employer.example/open",
            "source": "Himalayas",
            "source_type": "remote_api",
            "source_url": "https://himalayas.app",
            "work_mode": "remote",
            "application_deadline": "2099-01-01T00:00:00+00:00",
        },
    ).json()
    tracked = client.post(
        "/api/applications",
        json={"job_id": expired["id"], "status": "Saved"},
    )
    assert tracked.status_code == 200

    discovered = client.get("/api/jobs").json()
    assert [item["title"] for item in discovered] == ["Open Remote Analyst"]
    pipeline = client.get("/api/applications").json()
    assert pipeline[0]["job_title"] == "Expired Remote Analyst"



def test_india_search_paginates_himalayas_even_when_page_is_short(client, monkeypatch):
    from app.job_sources import adzuna_provider, freehire_provider, google_jobs_provider, himalayas_provider

    monkeypatch.setattr(freehire_provider, "freehire_enabled", lambda: False)
    monkeypatch.setattr(google_jobs_provider, "google_jobs_enabled", lambda: False)
    monkeypatch.setattr(adzuna_provider, "adzuna_enabled", lambda: False)
    job = {
        "title": "Remote Analyst Intern",
        "company": "Remote Example",
        "location": "Remote · India eligible",
        "description": "Support analysis and reporting.",
        "url": "https://employer.example/remote-analyst",
        "source": "Himalayas",
        "source_type": "remote_api",
        "source_url": "https://himalayas.app",
        "external_id": "him-short-page",
        "posted_at": "2026-12-26T00:00:00+00:00",
        "application_deadline": "2099-01-01T00:00:00+00:00",
        "work_mode": "remote",
        "employment_type": "internship",
        "seniority": "Entry-level",
        "skills": ["SQL"],
        "salary_min": None,
        "salary_max": None,
        "salary_currency": "",
        "salary_period": "",
    }
    monkeypatch.setattr(
        himalayas_provider,
        "search_himalayas",
        lambda **kwargs: ([job], {"provider": "Himalayas", "count": 1, "page": kwargs["page"], "page_has_results": True}),
    )

    response = client.post(
        "/api/jobs/discover/india",
        json={"query": "Data Analyst", "city": "Ahmedabad", "limit": 20, "offset": 0},
    )
    assert response.status_code == 200
    assert response.json()["found"] == 1
    assert response.json()["page"]["has_more"] is True


def test_india_search_uses_provider_page_sizes_consistently(client, monkeypatch):
    from app.job_sources import adzuna_provider, freehire_provider, google_jobs_provider, himalayas_provider

    monkeypatch.setattr(freehire_provider, "freehire_enabled", lambda: False)
    monkeypatch.setattr(google_jobs_provider, "google_jobs_enabled", lambda: False)
    monkeypatch.setattr(adzuna_provider, "adzuna_enabled", lambda: True)
    captured = {}

    def fake_adzuna(**kwargs):
        captured.update(kwargs)
        return [], {"provider": "Adzuna", "count": 100, "page": kwargs["page"], "results_per_page": kwargs["limit"]}

    monkeypatch.setattr(adzuna_provider, "search_adzuna", fake_adzuna)
    monkeypatch.setattr(himalayas_provider, "search_himalayas", lambda **kwargs: ([], {"provider": "Himalayas", "count": 0, "page": kwargs["page"], "page_has_results": False}))

    response = client.post(
        "/api/jobs/discover/india",
        json={"query": "Analyst", "limit": 20, "offset": 20},
    )
    assert response.status_code == 200
    assert captured["limit"] == 20
    assert captured["page"] == 2
    assert response.json()["page"]["has_more"] is True



def test_dashboard_summary_returns_exact_counts_and_profile_completeness(client):
    client.put(
        "/api/candidate",
        json={
            "full_name": "Example Candidate",
            "email": "candidate@example.com",
            "location": "Ahmedabad",
            "target_roles": "Business Analyst",
            "skills": "SQL, Excel",
            "education": "BSc Data Science",
            "graduation_year": "2027",
            "degree_level": "Undergraduate",
            "discipline": "Data Science",
        },
    )
    active_job = client.post(
        "/api/jobs",
        json={"title": "Analyst", "company": "Example", "location": "Ahmedabad"},
    ).json()
    expired_job = client.post(
        "/api/jobs",
        json={
            "title": "Expired remote job",
            "company": "Remote Example",
            "location": "Remote · India eligible",
            "url": "https://employer.example/expired",
            "source": "Himalayas",
            "application_deadline": "2026-01-01T00:00:00+00:00",
        },
    ).json()

    client.post("/api/applications", json={"job_id": active_job["id"], "status": "Saved"})
    client.post("/api/applications", json={"job_id": expired_job["id"], "status": "Applied"})

    summary = client.get("/api/dashboard/summary")
    assert summary.status_code == 200
    data = summary.json()
    assert data["jobs_in_workspace"] == 1
    assert data["saved_opportunities"] == 1
    assert data["active_applications"] == 1
    assert data["total_pipeline_entries"] == 2
    assert data["profile_completeness"]["percentage"] == 100
    assert set(data["tracked_job_ids"]) == {active_job["id"], expired_job["id"]}
    assert data["pipeline_status_counts"]["Applied"] == 1



def test_india_search_passes_role_family_to_freehire_provider(client, monkeypatch):
    from app.job_sources import adzuna_provider, freehire_provider, google_jobs_provider, himalayas_provider

    monkeypatch.setattr(freehire_provider, "freehire_enabled", lambda: True)
    monkeypatch.setattr(adzuna_provider, "adzuna_enabled", lambda: False)
    monkeypatch.setattr(google_jobs_provider, "google_jobs_enabled", lambda: False)
    captured = {}

    def fake_freehire(**kwargs):
        captured.update(kwargs)
        return [], {"total": 0}

    monkeypatch.setattr(freehire_provider, "search_freehire", fake_freehire)
    monkeypatch.setattr(
        himalayas_provider,
        "search_himalayas",
        lambda **kwargs: ([], {"page": kwargs["page"], "page_has_results": False}),
    )

    response = client.post(
        "/api/jobs/discover/india",
        json={
            "query": "Business Analyst",
            "category": "business_analysis",
            "limit": 20,
        },
    )
    assert response.status_code == 200
    assert captured["category"] == "business_analysis"



def test_application_notes_and_status_are_saved_through_pipeline_api(client):
    job = client.post(
        "/api/jobs",
        json={"title": "Business Analyst", "company": "Example India"},
    ).json()
    application = client.post(
        "/api/applications",
        json={"job_id": job["id"], "status": "Saved"},
    ).json()

    note_text = "Recruiter screen: confirm interview availability next Tuesday."
    note_response = client.patch(
        f"/api/applications/{application['id']}",
        json={"notes": note_text},
    )
    assert note_response.status_code == 200
    assert note_response.json()["notes"] == note_text

    status_response = client.patch(
        f"/api/applications/{application['id']}",
        json={"status": "Applied"},
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "Applied"
    assert status_response.json()["notes"] == note_text

    reloaded = client.get("/api/applications").json()[0]
    assert reloaded["notes"] == note_text
    assert reloaded["status"] == "Applied"
