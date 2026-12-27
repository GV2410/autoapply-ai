import pytest

from app.job_sources import company_boards
from app.job_sources.company_boards import CompanyBoardError, discover_company_board


def test_greenhouse_board_url_normalizes_published_jobs(monkeypatch):
    def fake_fetch(url):
        assert url == "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"
        return {
            "jobs": [{
                "title": "Graduate Data Analyst",
                "company_name": "Acme Analytics",
                "location": {"name": "Mumbai"},
                "content": "<p>Python, SQL and Power BI</p>",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/123",
            }]
        }

    monkeypatch.setattr(company_boards, "_fetch_json", fake_fetch)
    jobs, meta = discover_company_board("https://boards.greenhouse.io/acme")

    assert meta["provider"] == "Greenhouse"
    assert jobs[0]["title"] == "Graduate Data Analyst"
    assert jobs[0]["company"] == "Acme Analytics"
    assert jobs[0]["location"] == "Mumbai"
    assert "Python, SQL and Power BI" in jobs[0]["description"]


def test_lever_eu_board_uses_eu_public_api(monkeypatch):
    def fake_fetch(url):
        assert url == "https://api.eu.lever.co/v0/postings/acme?mode=json"
        return [{
            "text": "Business Analyst Intern",
            "categories": {"location": "Remote, India"},
            "descriptionPlain": "Support analytics projects.",
            "hostedUrl": "https://jobs.eu.lever.co/acme/abc",
        }]

    monkeypatch.setattr(company_boards, "_fetch_json", fake_fetch)
    jobs, meta = discover_company_board("https://jobs.eu.lever.co/acme")

    assert meta["provider"] == "Lever"
    assert jobs[0]["title"] == "Business Analyst Intern"
    assert jobs[0]["location"] == "Remote, India"


def test_ashby_board_filters_unlisted_jobs(monkeypatch):
    def fake_fetch(url):
        assert url == "https://api.ashbyhq.com/posting-api/job-board/acme"
        return {"jobs": [
            {
                "title": "Data Analyst",
                "location": "Mumbai",
                "descriptionPlain": "SQL reporting.",
                "jobUrl": "https://jobs.ashbyhq.com/acme/1",
                "isListed": True,
            },
            {
                "title": "Hidden posting",
                "location": "Mumbai",
                "descriptionPlain": "Not public.",
                "jobUrl": "https://jobs.ashbyhq.com/acme/2",
                "isListed": False,
            },
        ]}

    monkeypatch.setattr(company_boards, "_fetch_json", fake_fetch)
    jobs, meta = discover_company_board("https://jobs.ashbyhq.com/acme")

    assert meta["provider"] == "Ashby"
    assert [job["title"] for job in jobs] == ["Data Analyst"]


def test_company_board_query_filters_without_calling_board_search_endpoint(monkeypatch):
    monkeypatch.setattr(company_boards, "_fetch_json", lambda _url: {
        "jobs": [
            {
                "title": "Graduate Data Analyst",
                "location": "Mumbai",
                "content": "Python and SQL.",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
            },
            {
                "title": "Finance Associate",
                "location": "Mumbai",
                "content": "Accounting.",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/2",
            },
        ]
    })
    jobs, _ = discover_company_board(
        "https://boards.greenhouse.io/acme", query="data analyst"
    )
    assert [job["title"] for job in jobs] == ["Graduate Data Analyst"]


@pytest.mark.parametrize("url", [
    "http://boards.greenhouse.io/acme",
    "https://evil.example/boards.greenhouse.io/acme",
    "https://jobs.lever.co",
    "https://jobs.ashbyhq.com/",
])
def test_rejects_unsupported_or_incomplete_company_board_urls(url):
    with pytest.raises(CompanyBoardError):
        discover_company_board(url)



def test_rejects_pasted_multiple_example_urls_before_network_request():
    with pytest.raises(CompanyBoardError, match="exactly one company-board URL"):
        discover_company_board(
            "https://boards.greenhouse.io/company "
            "https://jobs.lever.co/company https://jobs.ashbyhq.com/company"
        )


@pytest.mark.parametrize("url", [
    "https://boards.greenhouse.io/company",
    "https://jobs.lever.co/company",
    "https://jobs.ashbyhq.com/company",
])
def test_rejects_literal_company_placeholder(url):
    with pytest.raises(CompanyBoardError, match="example placeholder"):
        discover_company_board(url)


def test_accepts_real_ashby_demo_board_token():
    from app.job_sources.company_boards import _board_from_url

    assert _board_from_url("https://jobs.ashbyhq.com/ramp") == ("Ashby", "ramp")


def test_accepts_greenhouse_embed_board_url():
    from app.job_sources.company_boards import _board_from_url

    assert _board_from_url(
        "https://boards.greenhouse.io/embed/job_board?for=gitlab"
    ) == ("Greenhouse", "gitlab")
