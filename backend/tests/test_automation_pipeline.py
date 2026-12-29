import os
os.environ.setdefault("DATABASE_URL", "sqlite://")

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Candidate, Job


@pytest.fixture
def client_and_session():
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
    db = TestingSessionLocal()
    try:
        with TestClient(app) as test_client:
            yield test_client, db
    finally:
        db.close()
        app.dependency_overrides.clear()
        engine.dispose()


def seed_candidate(db, **overrides):
    values = {
        "full_name": "Batch Test Candidate",
        "email": "batch@example.com",
        "location": "Ahmedabad",
        "target_roles": "Business Analyst",
        "skills": "SQL, Excel, Python",
        "education": "BSc Data Science",
        "degree_level": "Undergraduate",
        "discipline": "Data Science",
        "graduation_year": "2027",
        "cgpa": 7.8,
        "cgpa_scale": 10,
        "resume_text": (
            "PROFILE\nBSc Data Science student.\n\n"
            "SKILLS\nSQL, Excel, Python.\n\n"
            "PROJECTS\nBuilt a data analysis dashboard using SQL and Excel."
        ),
    }
    values.update(overrides)
    candidate = Candidate(**values)
    db.add(candidate)
    db.commit()
    db.refresh(candidate)
    return candidate


def seed_job(db, **overrides):
    values = {
        "title": "Graduate Business Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "Entry-level Business Analyst role using SQL and Excel for business reporting.",
        "url": "https://careers.example.com/graduate-analyst",
        "source": "Test source",
        "skills": ["SQL", "Excel"],
    }
    values.update(overrides)
    job = Job(**values)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_local_batch_review_and_commit_creates_pipeline_preparation_and_resume_version(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db)

    review = client.post("/api/pipeline/batch-review", json={
        "max_items": 10,
        "batch_size": 5,
        "only_untracked": True,
    })
    assert review.status_code == 200, review.text
    record = review.json()
    assert record["status"] == "completed"
    assert record["total"] == 1
    assert record["processed"] == 1
    assert record["options"]["use_ai_relevance"] is False
    assert record["external_ai_notice"].startswith("Local-only")
    item = record["results"][0]
    assert item["job_id"] == job.id
    assert item["decision"] == "prioritise"
    assert item["score"] is not None
    assert item["eligibility"]["overall_status"] == "insufficient_information"

    # Review alone must not create a pipeline entry.
    assert client.get("/api/applications").json() == []

    committed = client.post("/api/pipeline/batch-commit", json={
        "run_id": record["run_id"],
        "job_ids": [job.id],
        "create_preparation_drafts": True,
        "create_resume_versions": True,
        "export_google_docs": False,
    })
    assert committed.status_code == 200, committed.text
    result = committed.json()
    assert result["committed"] == 1
    row = result["results"][0]
    assert row["created_application"] is True
    assert row["application_status"] == "Saved"
    assert row["preparation"] == "created"
    assert row["resume_version_id"] is not None

    applications = client.get("/api/applications").json()
    assert len(applications) == 1
    assert applications[0]["status"] == "Saved"
    preparation = client.get(f"/api/applications/{applications[0]['id']}/preparation").json()
    assert "Graduate Business Analyst" in preparation["cover_letter_draft"]
    assert preparation["writing_method"] == "fact_based"

    versions = client.get(f"/api/applications/{applications[0]['id']}/resume-versions")
    assert versions.status_code == 200
    assert len(versions.json()["versions"]) == 1


def test_batch_commit_is_idempotent_and_preserves_existing_application_status(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db)
    existing = client.post("/api/applications", json={"job_id": job.id, "status": "Interview"}).json()

    review = client.post("/api/pipeline/batch-review", json={"job_ids": [job.id]})
    assert review.status_code == 200
    run_id = review.json()["run_id"]

    payload = {
        "run_id": run_id,
        "job_ids": [job.id],
        "create_preparation_drafts": True,
        "create_resume_versions": True,
    }
    first = client.post("/api/pipeline/batch-commit", json=payload)
    second = client.post("/api/pipeline/batch-commit", json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["results"][0]["created_application"] is False
    assert first.json()["results"][0]["application_status"] == "Interview"
    assert second.json()["results"][0]["resume_version_id"] == first.json()["results"][0]["resume_version_id"]
    assert len(client.get("/api/applications").json()) == 1
    versions = client.get(f"/api/applications/{existing['id']}/resume-versions").json()
    assert len(versions["versions"]) == 1


def test_batch_hard_eligibility_mismatch_is_skipped_and_cannot_be_committed(client_and_session):
    client, db = client_and_session
    seed_candidate(db, cgpa=6.0)
    job = seed_job(db, min_cgpa=7.0, cgpa_scale=10)

    review = client.post("/api/pipeline/batch-review", json={"job_ids": [job.id]})
    assert review.status_code == 200
    result = review.json()["results"][0]
    assert result["decision"] == "skip"
    assert result["eligibility"]["overall_status"] == "potentially_ineligible"

    rejected = client.post("/api/pipeline/batch-commit", json={
        "run_id": review.json()["run_id"],
        "job_ids": [job.id],
    })
    assert rejected.status_code == 400
    assert client.get("/api/applications").json() == []


def test_ai_flags_require_per_run_external_processing_consent(client_and_session, monkeypatch):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db)

    missing_consent = client.post("/api/pipeline/batch-review", json={
        "job_ids": [job.id],
        "use_ai_relevance": True,
    })
    assert missing_consent.status_code == 422

    monkeypatch.setenv("OPENAI_ENABLED", "false")
    with_consent_but_disabled = client.post("/api/pipeline/batch-review", json={
        "job_ids": [job.id],
        "use_ai_relevance": True,
        "confirm_external_ai_processing": True,
    })
    assert with_consent_but_disabled.status_code == 400
    assert "OpenAI is disabled or missing an API key" in with_consent_but_disabled.json()["detail"]


def test_batch_review_limits_jobs_and_defaults_to_untracked(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    jobs = [seed_job(db, title=f"Business Analyst {i}", url=f"https://example.com/jobs/{i}") for i in range(7)]
    client.post("/api/applications", json={"job_id": jobs[0].id, "status": "Saved"})

    result = client.post("/api/pipeline/batch-review", json={
        "max_items": 5,
        "batch_size": 5,
        "only_untracked": True,
    })
    assert result.status_code == 200
    assert result.json()["total"] == 5
    assert all(item["job_id"] != jobs[0].id for item in result.json()["results"])
    assert {item["batch"] for item in result.json()["results"]} == {1}


def test_integration_status_never_returns_secrets(client_and_session, monkeypatch):
    client, _ = client_and_session
    monkeypatch.setenv("OPENAI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-secret-xyz")
    monkeypatch.setenv("GOOGLE_WORKSPACE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_ACCESS_TOKEN", "google-secret-xyz")

    response = client.get("/api/integrations/status")
    assert response.status_code == 200
    assert "openai-secret-xyz" not in response.text
    assert "google-secret-xyz" not in response.text
    body = response.json()
    assert body["local_batch_review"]["enabled"] is True
    assert body["linkedin_scraping"]["enabled"] is False
    assert body["application_submission"]["enabled"] is False


def test_google_doc_import_requires_confirmation_before_replacing_local_resume(client_and_session, monkeypatch):
    client, db = client_and_session
    candidate = seed_candidate(db)
    monkeypatch.setenv("GOOGLE_WORKSPACE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_ACCESS_TOKEN", "test-token")

    response = client.post("/api/integrations/google-docs/import-resume", json={
        "document_id_or_url": "https://docs.google.com/document/d/abcdefghijklmno123456789/edit",
    })
    assert response.status_code == 409
    assert "Confirm replacement" in response.json()["detail"]


def test_google_sheet_sync_uses_safe_raw_values_and_single_append(client_and_session, monkeypatch):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db, title="=HYPERLINK(\"https://evil.example\",\"open\")")
    monkeypatch.setenv("GOOGLE_WORKSPACE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_ACCESS_TOKEN", "test-token")

    from app import google_workspace_sync
    captured = {}

    def fake_request(url, *, method="GET", body=None):
        captured.update({"url": url, "method": method, "body": body})
        return {"updates": {"updatedRows": len(body["values"]), "updatedRange": "Sheet1!A2:M2"}}

    monkeypatch.setattr(google_workspace_sync, "_google_request", fake_request)
    response = client.post("/api/integrations/google-sheets/sync", json={
        "job_ids": [job.id],
        "spreadsheet_id_or_url": "abcdefghijklmno123456789",
    })
    assert response.status_code == 200, response.text
    assert captured["method"] == "POST"
    assert "valueInputOption=RAW" in captured["url"]
    assert captured["body"]["values"][0][1] == '=HYPERLINK("https://evil.example","open")'
    assert response.json()["synced"] == 1


def test_tracker_csv_neutralises_formula_prefixes(client_and_session):
    client, db = client_and_session
    seed_job(db, title="=1+1")
    response = client.get("/api/jobs/export-tracker.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "'=1+1" in response.text


def test_openai_adapter_status_does_not_expose_api_key(monkeypatch):
    from app.openai_assistant import openai_status
    monkeypatch.setenv("OPENAI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-expose")
    result = openai_status()
    assert result["enabled"] is True
    assert "do-not-expose" not in str(result)


def test_google_id_parser_rejects_non_google_hosts():
    from app.google_workspace_sync import GoogleWorkspaceConfigurationError, extract_google_id
    with pytest.raises(GoogleWorkspaceConfigurationError):
        extract_google_id("https://docs.google.com.evil.example/document/d/abcdefghijklmno123456789/edit")
    with pytest.raises(GoogleWorkspaceConfigurationError):
        extract_google_id("http://docs.google.com/document/d/abcdefghijklmno123456789/edit")


def test_google_append_range_rejects_injection_and_keeps_raw(monkeypatch):
    from app import google_workspace_sync
    monkeypatch.setenv("GOOGLE_WORKSPACE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_ACCESS_TOKEN", "test-token")
    captured = {}

    def fake_request(url, *, method="GET", body=None):
        captured.update({"url": url, "method": method, "body": body})
        return {"updates": {"updatedRows": 1, "updatedRange": "Sheet1!A2:M2"}}

    monkeypatch.setattr(google_workspace_sync, "_google_request", fake_request)
    result = google_workspace_sync.append_rows_to_google_sheet(
        [["=1+1"]],
        spreadsheet_id_or_url="abcdefghijklmno123456789",
    )
    assert "valueInputOption=RAW" in captured["url"]
    assert captured["body"]["values"] == [["=1+1"]]
    assert result["updated_rows"] == 1
    with pytest.raises(google_workspace_sync.GoogleWorkspaceConfigurationError):
        google_workspace_sync.append_rows_to_google_sheet(
            [["data"]],
            spreadsheet_id_or_url="abcdefghijklmno123456789",
            sheet_range="Sheet1!A:M&valueInputOption=USER_ENTERED",
        )



def test_quick_prep_creates_application_drafts_and_resume_version_in_one_action(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db)

    first = client.post(f"/api/jobs/{job.id}/quick-prep")
    assert first.status_code == 200, first.text
    result = first.json()
    assert result["created_application"] is True
    assert result["application_status"] == "Saved"
    assert result["preparation_ready"] is True
    assert result["resume_version_created_or_reused"] is True
    assert result["resume_version_id"] is not None
    assert result["external_services_used"] == []
    assert result["cost"].startswith("No external API calls")

    apps = client.get("/api/applications").json()
    assert len(apps) == 1
    preparation = client.get(f"/api/applications/{result['application_id']}/preparation").json()
    assert preparation["cover_letter_draft"]
    assert len(preparation["application_answers"]) == 3

    versions = client.get(f"/api/applications/{result['application_id']}/resume-versions").json()["versions"]
    assert len(versions) == 1

    second = client.post(f"/api/jobs/{job.id}/quick-prep")
    assert second.status_code == 200, second.text
    again = second.json()
    assert again["created_application"] is False
    assert again["application_id"] == result["application_id"]
    assert again["resume_version_id"] == result["resume_version_id"]
    assert len(client.get("/api/applications").json()) == 1
    assert len(client.get(f"/api/applications/{result['application_id']}/resume-versions").json()["versions"]) == 1


def test_quick_prep_without_resume_still_creates_drafts_and_preserves_status(client_and_session):
    client, db = client_and_session
    seed_candidate(db, resume_text="")
    job = seed_job(db)
    existing = client.post("/api/applications", json={"job_id": job.id, "status": "Interview"}).json()

    response = client.post(f"/api/jobs/{job.id}/quick-prep")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["created_application"] is False
    assert result["application_id"] == existing["id"]
    assert result["application_status"] == "Interview"
    assert result["preparation_ready"] is True
    assert result["resume_version_id"] is None
    assert "Upload a selectable-text resume" in result["resume_notice"]
    preparation = client.get(f"/api/applications/{result['application_id']}/preparation").json()
    assert "work described in my CV" not in preparation["cover_letter_draft"]
    assert "uploaded CV may contain" not in str(preparation["application_answers"])
    assert "Upload a selectable-text resume" in result["resume_notice"]


def test_match_endpoint_returns_na_for_job_with_no_description(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(db, description="")

    response = client.get(f"/api/jobs/{job.id}/match")
    assert response.status_code == 200
    result = response.json()
    assert result["score"] is None
    assert result["status"] == "insufficient_data"
    assert "N/A" in result["notice"]


def test_analyse_applies_cgpa_scale_from_indian_job_description(client_and_session):
    client, db = client_and_session
    seed_candidate(db, cgpa=8.2, cgpa_scale=10)
    job = seed_job(
        db,
        description="Graduate analyst position. Minimum 7.5 CGPA on a 10 scale. Skills include Python and SQL.",
    )

    response = client.post(f"/api/jobs/{job.id}/analyse", json={"apply_suggestions": True})
    assert response.status_code == 200
    extracted = response.json()["extracted"]
    assert extracted["min_cgpa"] == 7.5
    assert extracted["cgpa_scale"] == 10.0

    eligibility = client.get(f"/api/jobs/{job.id}/eligibility").json()
    cgpa_check = next(item for item in eligibility["checks"] if item["key"] == "cgpa")
    assert cgpa_check["result"] == "match"


def test_integration_status_exposes_free_local_alternatives(client_and_session, monkeypatch):
    client, _ = client_and_session
    from app import ollama_writer
    monkeypatch.setattr(ollama_writer, "local_writer_status", lambda: {
        "provider": "Ollama (local)", "available": False, "server_running": False,
        "model": "qwen3:1.7b", "detail": "Not installed."
    })
    response = client.get("/api/integrations/status")
    assert response.status_code == 200
    result = response.json()
    assert result["local_batch_review"]["enabled"] is True
    assert result["local_batch_review"]["cost"] == "free_local"
    assert result["local_resume_export"]["enabled"] is True
    assert result["local_tracker_csv"]["enabled"] is True
    assert result["openai"]["enabled"] is False
    assert result["openai"]["cost"] == "paid_metered_api"
    assert result["google_workspace"]["enabled"] is False
    assert result["linkedin_scraping"]["enabled"] is False



def test_candidate_custom_skill_profile_crud_and_match_integration(client_and_session):
    client, db = client_and_session
    seed_candidate(db, resume_text="")
    job = seed_job(
        db,
        description=(
            "Graduate reporting analyst role. Technical skills include Dataiku DSS for data preparation "
            "and SQL for repeatable weekly reporting across finance operations."
        ),
    )

    created = client.post("/api/candidate/skills", json={
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "category": "analytics",
        "proficiency": "intermediate",
        "evidence_type": "project",
        "evidence_note": "Used in a university reporting project.",
    })
    assert created.status_code == 200, created.text
    skill = created.json()
    assert skill["name"] == "Dataiku"
    assert skill["aliases"] == ["Dataiku DSS"]
    assert skill["evidence_type"] == "project"

    listed = client.get("/api/candidate/skills").json()
    assert len(listed) == 1
    assert listed[0]["id"] == skill["id"]

    analysed = client.post(f"/api/jobs/{job.id}/analyse", json={"apply_suggestions": False})
    assert analysed.status_code == 200, analysed.text
    assert "Dataiku" in analysed.json()["extracted"]["skills"]
    assert "Dataiku" in analysed.json()["extracted"]["custom_skills"]
    assert "Dataiku DSS" not in analysed.json()["extracted"]["unparsed_requirements"]

    match = client.get(f"/api/jobs/{job.id}/match")
    assert match.status_code == 200, match.text
    assert "Dataiku" in match.json()["matched_skills"]
    assert match.json()["custom_skills"] == ["Dataiku"]

    updated = client.put(f"/api/candidate/skills/{skill['id']}", json={
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "category": "analytics",
        "proficiency": "learning",
        "evidence_type": "self_study",
        "evidence_note": "Following an introductory course.",
    })
    assert updated.status_code == 200, updated.text
    developing_match = client.get(f"/api/jobs/{job.id}/match").json()
    assert "Dataiku" not in developing_match["matched_skills"]
    assert developing_match["developing_skills"] == ["Dataiku"]
    assert developing_match["missing_skills"] == []

    deleted = client.delete(f"/api/candidate/skills/{skill['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get("/api/candidate/skills").json() == []


def test_candidate_skill_api_rejects_builtin_and_duplicate_aliases(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    builtin = client.post("/api/candidate/skills", json={"name": "Python"})
    assert builtin.status_code == 409
    assert "built-in skill catalogue" in builtin.json()["detail"]

    created = client.post("/api/candidate/skills", json={
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
    })
    assert created.status_code == 200
    duplicate = client.post("/api/candidate/skills", json={
        "name": "Dataiku DSS",
        "aliases": ["Dataiku"],
    })
    assert duplicate.status_code == 409


def test_batch_review_uses_candidate_custom_skill_aliases(client_and_session):
    client, db = client_and_session
    seed_candidate(db)
    job = seed_job(
        db,
        description=(
            "Graduate reporting analyst role. Technical skills include Dataiku DSS and SQL. "
            "Prepare and validate weekly reporting datasets for finance teams."
        ),
    )
    skill = client.post("/api/candidate/skills", json={
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "proficiency": "advanced",
        "evidence_type": "project",
    })
    assert skill.status_code == 200, skill.text

    response = client.post("/api/pipeline/batch-review", json={"job_ids": [job.id]})
    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert "Dataiku" in result["matched_skills"]
    assert result["developing_skills"] == []



def test_candidate_skill_api_requires_a_candidate_profile(client_and_session):
    client, _ = client_and_session
    assert client.get("/api/candidate/skills").json() == []
    response = client.post("/api/candidate/skills", json={"name": "Dataiku"})
    assert response.status_code == 400
    assert "Save your candidate profile" in response.json()["detail"]



def test_job_list_and_trust_endpoint_expose_source_freshness_and_review_signals(client_and_session):
    client, db = client_and_session
    job = seed_job(
        db,
        source="Manual",
        source_type="",
        source_url="",
        posted_at="",
        description="",
    )

    listed = client.get("/api/jobs")
    assert listed.status_code == 200
    result = next(item for item in listed.json() if item["id"] == job.id)
    assert "trust_report" in result
    assert result["trust_report"]["freshness"]["posting_status"] == "Employer posting date not supplied"
    assert result["trust_report"]["provenance"]["category"] == "manual"
    assert any(signal["code"] == "thin_description" for signal in result["trust_report"]["review"]["signals"])
    assert "first_seen_at" in result
    assert "alternate_sources" in result

    detail = client.get(f"/api/jobs/{job.id}/trust")
    assert detail.status_code == 200
    assert detail.json()["review"]["disclaimer"].startswith("Rule-based review signals")
