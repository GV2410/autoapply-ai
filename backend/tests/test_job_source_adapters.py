from app.job_sources.adzuna_provider import normalize_adzuna_job
from app.job_sources.himalayas_provider import normalize_himalayas_job


def test_adzuna_normalizer_preserves_source_url_salary_and_metadata():
    result = normalize_adzuna_job({
        "id": "adz-1",
        "title": "Graduate Analyst",
        "company": {"display_name": "Example Co"},
        "location": {"display_name": "Ahmedabad, Gujarat"},
        "description": "Excel and SQL reporting.",
        "redirect_url": "https://adzuna.example/apply/1",
        "salary_min": 400000,
        "salary_max": 600000,
        "created": "2026-12-25T10:00:00Z",
        "category": {"label": "Analytics"},
        "contract_type": "permanent",
    })

    assert result["title"] == "Graduate Analyst"
    assert result["company"] == "Example Co"
    assert result["url"] == "https://adzuna.example/apply/1"
    assert result["salary_min"] == 400000
    assert result["salary_max"] == 600000
    assert result["salary_currency"] == "INR"
    assert result["external_id"] == "adz-1"


def test_himalayas_normalizer_keeps_application_url_unchanged_and_source_visible():
    item = {
        "guid": "him-1",
        "title": "Remote Analyst Intern",
        "companyName": "Example Remote",
        "description": "<p>Support data analysis.</p>",
        "applicationLink": "https://employer.example/apply/him-1",
        "locationRestrictions": ["IN"],
        "employmentType": "Intern",
        "seniority": ["Entry-level"],
        "categories": ["Analytics"],
        "pubDate": 1798280000,
        "expiryDate": 1799000000,
    }
    result = normalize_himalayas_job(item)

    assert result["url"] == item["applicationLink"]
    assert result["source_url"] == "https://himalayas.app"
    assert result["work_mode"] == "remote"
    assert result["employment_type"] == "internship"
    assert result["location"] == "Remote · India eligible"
    assert "himalayas_open_to_india" not in result
