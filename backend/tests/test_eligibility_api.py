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
        "eligible_degree_levels": ["Undergraduate"],
        "eligible_disciplines": ["Data Science", "Statistics"],
        "graduation_years": ["2027", "2028"],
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
