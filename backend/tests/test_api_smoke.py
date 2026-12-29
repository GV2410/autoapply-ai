import os

def test_fastapi_app_imports_and_registers_discovery_routes(monkeypatch):
    # Use an in-memory SQLite database for the module import smoke test.
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    from app.main import app

    paths = {route.path for route in app.routes if hasattr(route, "path")}
    assert "/api/jobs/discover" in paths
    assert "/api/jobs/discover/india" in paths
    assert "/api/candidate/skills" in paths
    assert "/api/candidate/skills/{skill_id}" in paths
    assert "/api/candidate/stories" in paths
    assert "/api/candidate/stories/{story_id}" in paths
    assert "/api/ai/local-status" in paths
    assert "/api/applications/{application_id}/preparation/humanize" in paths
    assert "/api/jobs/discover/freehire" in paths
    assert "/api/jobs/import-csv" in paths
    assert "/api/extension/profile" in paths
    assert "/test-application" in paths
    assert "/api/health" in paths
    assert "/api/dashboard/summary" in paths
    assert "/api/jobs/{job_id}/eligibility" in paths
    assert "/api/jobs/{job_id}/trust" in paths
    assert "/api/jobs/discover/company-board" in paths
    assert "/api/jobs/discover/freehire" in paths
    assert "/api/jobs/discover/google" in paths
    assert "/api/jobs/sources" in paths
    assert "/api/jobs/{job_id}/analyse" in paths
    assert "/api/applications/{application_id}" in paths
    assert "/api/applications/{application_id}/preparation" in paths
    assert "/api/applications/{application_id}/preparation/generate" in paths
