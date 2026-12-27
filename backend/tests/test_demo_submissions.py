import os

# Ensure importing the application during test collection does not create a local file DB.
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


def valid_payload():
    return {
        "first_name": "Gwal",
        "last_name": "Buddhadev",
        "email": "GWAL@example.com",
        "phone": "+91 9000000000",
        "city": "Mumbai",
        "graduation_year": "2027",
        "education": "BSc Data Science",
        "linkedin_url": "https://linkedin.com/in/example",
        "github_url": "https://github.com/example",
        "portfolio_url": "",
        "skills": "Python, SQL, Power BI",
        "current_company": "Must not be stored",
        "password": "must-not-be-stored",
    }


def test_demo_submission_is_saved_locally_and_listed_separately(client):
    response = client.post("/api/demo-submissions", json=valid_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "saved_locally"
    assert body["confirmation_id"].startswith("AA-DEMO-")
    assert "No employer was contacted" in body["message"]

    history = client.get("/api/demo-submissions")
    assert history.status_code == 200
    items = history.json()
    assert len(items) == 1
    assert items[0]["full_name"] == "Gwal Buddhadev"
    assert items[0]["email"] == "gwal@example.com"
    assert items[0]["confirmation_id"] == body["confirmation_id"]
    assert "password" not in items[0]
    assert "skills" not in items[0]


def test_demo_submission_rejects_invalid_email(client):
    payload = valid_payload()
    payload["email"] = "not-an-email"
    response = client.post("/api/demo-submissions", json=payload)
    assert response.status_code == 422


def test_demo_submission_requires_first_and_last_name(client):
    payload = valid_payload()
    payload["first_name"] = " "
    response = client.post("/api/demo-submissions", json=payload)
    assert response.status_code == 422
