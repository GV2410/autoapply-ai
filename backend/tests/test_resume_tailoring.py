import os
from io import BytesIO
from types import SimpleNamespace
from docx import Document

os.environ.setdefault("DATABASE_URL", "sqlite://")

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.resume_tailoring import build_tailored_resume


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


def _source_resume_pdf():
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (48, 48),
        "Gwal Buddhadev\n"
        "PROFESSIONAL SUMMARY\n"
        "Data science undergraduate with experience in reporting and analysis.\n"
        "EDUCATION\n"
        "BSc Data Science, expected 2027.\n"
        "PROJECTS\n"
        "Built a Power BI dashboard and used Excel to review operations data.\n"
        "TECHNICAL SKILLS\n"
        "Python, SQL, Excel, Power BI\n"
        "INTERNSHIP EXPERIENCE\n"
        "Used SQL queries to prepare and check reporting data.",
        fontsize=10,
    )
    raw = document.tobytes()
    document.close()
    return raw


def _candidate_and_application(client, title="Graduate Business Analyst"):
    saved = client.put(
        "/api/candidate",
        json={
            "full_name": "Gwal Buddhadev",
            "email": "gwal@example.com",
            "phone": "+91 90000 00000",
            "location": "Ahmedabad, India",
            "education": "BSc Data Science",
            "graduation_year": "2027",
            "skills": "Python, SQL, Excel, Power BI",
            "linkedin_url": "https://www.linkedin.com/in/example",
        },
    )
    assert saved.status_code == 200

    upload = client.post(
        "/api/resume",
        files={"file": ("source-resume.pdf", _source_resume_pdf(), "application/pdf")},
    )
    assert upload.status_code == 200
    source_text = client.get("/api/candidate").json()["resume_text"]

    job = client.post(
        "/api/jobs",
        json={
            "title": title,
            "company": "Example India",
            "location": "Ahmedabad",
            "url": "https://careers.example.com/graduate-analyst",
            "description": "Graduate role requiring SQL, Excel and Power BI.",
            "skills": ["SQL", "Excel", "Power BI"],
        },
    )
    assert job.status_code == 200
    application = client.post(
        "/api/applications",
        json={"job_id": job.json()["id"], "status": "Saved"},
    )
    assert application.status_code == 200
    return application.json()["id"], source_text


def test_tailoring_reorders_whole_sections_and_preserves_source_paragraphs():
    candidate = SimpleNamespace(
        full_name="Example Candidate",
        email="candidate@example.com",
        phone="",
        location="Ahmedabad",
        linkedin_url="",
        github_url="",
        portfolio_url="",
        skills="SQL, Excel, Power BI",
        resume_text=(
            "PROFESSIONAL SUMMARY\n"
            "Graduate data science student.\n"
            "EDUCATION\n"
            "BSc Data Science, expected 2027.\n"
            "PROJECTS\n"
            "Built a Power BI dashboard using Excel data.\n"
            "TECHNICAL SKILLS\n"
            "SQL, Excel and Power BI."
        ),
    )
    job = SimpleNamespace(
        title="Graduate Business Analyst",
        company="Example India",
        skills=["SQL", "Power BI", "Excel"],
        description="Use SQL and Power BI to support business analysis.",
    )

    result = build_tailored_resume(candidate, job)

    headings = [section["heading"] for section in result["sections"]]
    assert headings[0] == "Professional Summary"
    assert headings.index("Technical Skills") < headings.index("Education")
    assert "SQL" in result["tailoring_notes"]["matched_job_skills"]
    assert all(section["included"] for section in result["sections"])
    assert result["tailoring_notes"]["source_resume_preserved"] is True
    assert "Built a Power BI dashboard using Excel data." in [
        paragraph for section in result["sections"] for paragraph in section["paragraphs"]
    ]


def test_resume_version_generation_edit_export_and_original_preservation(client):
    application_id, original_resume_text = _candidate_and_application(client)

    created = client.post(f"/api/applications/{application_id}/resume-versions")
    assert created.status_code == 200
    version = created.json()
    assert version["version_number"] == 1
    assert version["original_resume_modified"] is False
    assert version["header"]["full_name"] == "Gwal Buddhadev"
    assert version["source_resume_hash"]
    assert "SQL" in version["tailoring_notes"]["matched_job_skills"]

    edited_sections = [dict(section) for section in version["sections"]]
    edited_sections[0]["paragraphs"] = ["This is a candidate-written summary."]
    education_section = next(section for section in edited_sections if section["heading"] == "Education")
    education_section["included"] = False
    updated = client.put(
        f"/api/applications/{application_id}/resume-versions/{version['id']}",
        json={
            "summary": "Candidate-authored summary for this application.",
            "sections": edited_sections,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["summary"] == "Candidate-authored summary for this application."

    docx_response = client.get(
        f"/api/applications/{application_id}/resume-versions/{version['id']}/export.docx"
    )
    assert docx_response.status_code == 200
    assert docx_response.content[:2] == b"PK"
    assert "application/vnd.openxmlformats-officedocument.wordprocessingml.document" in docx_response.headers["content-type"]
    exported_docx = Document(BytesIO(docx_response.content))
    docx_text = " ".join(paragraph.text for paragraph in exported_docx.paragraphs)
    assert "Candidate-authored summary for this application." in docx_text
    assert "BSc Data Science, expected 2027." not in docx_text

    pdf_response = client.get(
        f"/api/applications/{application_id}/resume-versions/{version['id']}/export.pdf"
    )
    assert pdf_response.status_code == 200
    assert pdf_response.content.startswith(b"%PDF")
    assert pdf_response.headers["content-type"] == "application/pdf"
    pdf_document = fitz.open(stream=pdf_response.content, filetype="pdf")
    pdf_text = " ".join(page.get_text() for page in pdf_document)
    assert "Candidate-authored summary for this application." in pdf_text
    assert "BSc Data Science, expected 2027." not in pdf_text
    pdf_document.close()

    # The original extracted resume remains exactly the same after generation, editing and export.
    assert client.get("/api/candidate").json()["resume_text"] == original_resume_text

    history = client.get(f"/api/applications/{application_id}/resume-versions")
    assert history.status_code == 200
    assert len(history.json()["versions"]) == 1


def test_resume_versions_are_separate_per_application_and_keep_history(client):
    first_id, _ = _candidate_and_application(client, "Graduate Business Analyst")
    second_job = client.post(
        "/api/jobs",
        json={"title": "Data Analyst Intern", "company": "Another Employer"},
    ).json()
    second_app = client.post(
        "/api/applications",
        json={"job_id": second_job["id"], "status": "Saved"},
    ).json()["id"]

    v1 = client.post(f"/api/applications/{first_id}/resume-versions").json()
    v2 = client.post(f"/api/applications/{first_id}/resume-versions").json()
    other = client.post(f"/api/applications/{second_app}/resume-versions").json()

    assert v1["version_number"] == 1
    assert v2["version_number"] == 2
    assert other["version_number"] == 1
    assert other["application_id"] == second_app
    assert client.get(
        f"/api/applications/{second_app}/resume-versions/{v1['id']}"
    ).status_code == 404


def test_resume_version_generation_requires_uploaded_resume(client):
    job = client.post("/api/jobs", json={"title": "Analyst", "company": "Example"}).json()
    application = client.post(
        "/api/applications",
        json={"job_id": job["id"], "status": "Saved"},
    ).json()
    response = client.post(f"/api/applications/{application['id']}/resume-versions")
    assert response.status_code == 400
    assert "Upload a selectable-text PDF" in response.json()["detail"]
