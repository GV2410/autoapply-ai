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



def test_himalayas_timezone_filter_excludes_jobs_that_do_not_allow_ist():
    from app.job_sources.himalayas_provider import _timezone_allows_india

    assert _timezone_allows_india([])
    assert _timezone_allows_india([5.5])
    assert _timezone_allows_india(["UTC+05:30"])
    assert not _timezone_allows_india([-5, -4])
    assert not _timezone_allows_india([8])


def test_himalayas_search_uses_country_filter_and_page_without_city_rewriting(monkeypatch):
    import json
    from urllib.request import Request

    from app.job_sources import himalayas_provider

    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit):
            return json.dumps({
                "totalCount": 1,
                "jobs": [{
                    "guid": "him-2",
                    "title": "Remote Analyst",
                    "companyName": "Example",
                    "description": "Work on reporting.",
                    "applicationLink": "https://employer.example/apply/2",
                    "locationRestrictions": ["India"],
                    "timezoneRestrictions": [5.5],
                    "employmentType": "Full Time",
                    "seniority": ["Entry-level"],
                    "categories": ["Analytics"],
                    "pubDate": 1798280000,
                    "expiryDate": 1799000000,
                }],
            }).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(himalayas_provider, "urlopen", fake_urlopen)
    jobs, meta = himalayas_provider.search_himalayas(
        query="Business Analyst",
        country_code="IN",
        city="Ahmedabad",
        limit=20,
        page=2,
    )

    assert len(jobs) == 1
    assert meta["page"] == 2
    assert "page=2" in captured["url"]
    assert "country=IN" in captured["url"]
    assert "timezone=UTC%2B05%3A30" in captured["url"]
    assert "q=Business+Analyst" in captured["url"]
    assert "Ahmedabad" not in captured["url"]
    assert meta["page_has_results"] is True



def test_himalayas_freshness_uses_last_updated_timestamp_and_keeps_raw_page_state(monkeypatch):
    import json
    import time

    from app.job_sources import himalayas_provider

    fresh_timestamp = time.time() - 5 * 86400
    old_timestamp = time.time() - 45 * 86400

    def listing(guid, timestamp):
        return {
            "guid": guid,
            "title": "Remote Analyst",
            "companyName": "Example",
            "description": "Work on reporting.",
            "applicationLink": f"https://employer.example/{guid}",
            "locationRestrictions": ["India"],
            "timezoneRestrictions": [5.5],
            "employmentType": "Full Time",
            "seniority": ["Entry-level"],
            "categories": ["Analytics"],
            "pubDate": timestamp,
            "expiryDate": 2099000000,
        }

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, limit):
            return json.dumps({
                "totalCount": 2,
                "jobs": [
                    listing("fresh", fresh_timestamp),
                    listing("old", old_timestamp),
                ],
            }).encode("utf-8")

    monkeypatch.setattr(himalayas_provider, "urlopen", lambda request, timeout: FakeResponse())
    jobs, meta = himalayas_provider.search_himalayas(
        query="Analyst",
        country_code="IN",
        updated_within_days=30,
    )

    assert [job["external_id"] for job in jobs] == ["fresh"]
    assert meta["page_has_results"] is True
    assert meta["freshness_basis"] == "last_updated"
