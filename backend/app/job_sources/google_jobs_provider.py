"""Optional Google Jobs search via SerpApi.

SerpApi offers a limited free monthly quota; set SERPAPI_API_KEY to enable it.
No direct scraping of LinkedIn, Naukri, Indeed or employer sites is performed here.
"""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://serpapi.com/search.json"
USER_AGENT = "AutoApplyAI/0.7 (+https://github.com/GV2410/autoapply-ai)"


class GoogleJobsConfigurationError(ValueError):
    pass


def google_jobs_enabled() -> bool:
    return bool(os.getenv("SERPAPI_API_KEY", "").strip())


def normalize_google_job(item: dict[str, Any]) -> dict[str, Any]:
    detected = item.get("detected_extensions") or {}
    if not isinstance(detected, dict):
        detected = {}
    apply_options = item.get("apply_options") or []
    apply_url = ""
    if isinstance(apply_options, list):
        for option in apply_options:
            if isinstance(option, dict) and option.get("link"):
                apply_url = str(option["link"]).strip()
                break

    share_url = str(item.get("share_link") or "").strip()
    via = str(item.get("via") or "").strip()
    job_type = str(detected.get("schedule_type") or "").strip()
    posted_at = str(detected.get("posted_at") or "").strip()
    source = "Google Jobs" + (f" · {via}" if via else "")

    return {
        "title": str(item.get("title") or "").strip(),
        "company": str(item.get("company_name") or "").strip(),
        "location": str(item.get("location") or "Not specified").strip(),
        "description": str(item.get("description") or "").strip(),
        "url": apply_url or share_url,
        "source": source,
        "source_type": "aggregator",
        "source_url": share_url,
        "external_id": str(item.get("job_id") or "").strip(),
        "posted_at": posted_at,
        "employment_type": job_type,
        "work_mode": "remote" if detected.get("work_from_home") else "",
        "skills": [],
    }


def search_google_jobs(
    *,
    query: str,
    location: str = "India",
    limit: int = 20,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    api_key = os.getenv("SERPAPI_API_KEY", "").strip()
    if not api_key:
        raise GoogleJobsConfigurationError(
            "Google Jobs search is not configured. Add a SerpApi key as SERPAPI_API_KEY in backend/.env. "
            "SerpApi currently advertises 250 free searches per month."
        )
    if not query.strip():
        raise GoogleJobsConfigurationError("Enter a job title or skill keyword.")
    if not 1 <= limit <= 50:
        raise GoogleJobsConfigurationError("limit must be between 1 and 50.")

    params = {
        "engine": "google_jobs",
        "q": query.strip(),
        "location": location.strip() or "India",
        "hl": "en",
        "gl": "in",
        "api_key": api_key,
    }
    request = Request(
        BASE_URL + "?" + urlencode(params),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 429:
            raise RuntimeError("Google Jobs search quota/rate limit reached. Try again later.") from exc
        raise RuntimeError(f"Google Jobs provider returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Could not retrieve Google Jobs results. Try again later.") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Google Jobs provider returned an unexpected response.")
    if payload.get("error"):
        raise RuntimeError(str(payload["error"]))

    raw_jobs = payload.get("jobs_results", [])
    if not isinstance(raw_jobs, list):
        raise RuntimeError("Google Jobs provider returned an unexpected results shape.")

    jobs = []
    for item in raw_jobs:
        if not isinstance(item, dict):
            continue
        normalized = normalize_google_job(item)
        if normalized["title"] and normalized["company"] and normalized["url"]:
            jobs.append(normalized)

    return jobs[:limit], {
        "provider": "Google Jobs via SerpApi",
        "search_metadata": payload.get("search_metadata", {}),
        "total_results": len(jobs),
    }
