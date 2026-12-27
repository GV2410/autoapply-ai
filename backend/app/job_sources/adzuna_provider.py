"""Adzuna job-search API adapter for personal India job search.

Adzuna requires an app_id and app_key. Credentials are read only from the
backend environment and are never returned by the status endpoint.
"""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..text_utils import clean_job_text

BASE_URL = "https://api.adzuna.com/v1/api"
USER_AGENT = "AutoApplyAI/0.11 (+https://github.com/GV2410/autoapply-ai)"


class AdzunaConfigurationError(ValueError):
    pass


def adzuna_enabled() -> bool:
    return bool(os.getenv("ADZUNA_APP_ID", "").strip() and os.getenv("ADZUNA_APP_KEY", "").strip())


def normalize_adzuna_job(item: dict[str, Any]) -> dict[str, Any]:
    company = item.get("company") if isinstance(item.get("company"), dict) else {}
    location = item.get("location") if isinstance(item.get("location"), dict) else {}
    category = item.get("category") if isinstance(item.get("category"), dict) else {}
    contract_type = str(item.get("contract_type") or "").strip().lower()
    title = str(item.get("title") or "").strip()
    description = clean_job_text(str(item.get("description") or ""), max_chars=6000)
    location_name = str(location.get("display_name") or "India").strip()
    combined = f"{title} {description} {location_name}".lower()

    work_mode = ""
    if "remote" in combined or "work from home" in combined:
        work_mode = "remote"
    elif "hybrid" in combined:
        work_mode = "hybrid"

    employment_type = ""
    if "intern" in combined or "internship" in combined:
        employment_type = "internship"
    elif contract_type in {"permanent", "full_time", "full-time"}:
        employment_type = "full_time"
    elif contract_type:
        employment_type = contract_type.replace("-", "_")

    created = str(item.get("created") or "").strip()
    if created.endswith("Z"):
        posted_at = created
    else:
        posted_at = created

    return {
        "title": title,
        "company": str(company.get("display_name") or "Company not supplied").strip(),
        "location": location_name,
        "description": description,
        "url": str(item.get("redirect_url") or "").strip(),
        "source": "Adzuna",
        "source_type": "aggregator",
        "source_url": "https://www.adzuna.in/",
        "external_id": str(item.get("id") or "").strip(),
        "posted_at": posted_at,
        "employment_type": employment_type,
        "work_mode": work_mode,
        "seniority": "",
        "skills": [str(category.get("label")).strip()] if category.get("label") else [],
        "salary_min": item.get("salary_min"),
        "salary_max": item.get("salary_max"),
        "salary_currency": "INR",
        "salary_period": "",
    }


def search_adzuna(
    *,
    query: str,
    city: str = "",
    country_code: str = "in",
    page: int = 1,
    limit: int = 20,
    max_days_old: int = 30,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise AdzunaConfigurationError(
            "Adzuna is not configured. Add ADZUNA_APP_ID and ADZUNA_APP_KEY to backend/.env. "
            "Adzuna provides free developer access for evaluation and permits personal job search subject to its terms."
        )
    if not query.strip():
        raise AdzunaConfigurationError("Enter a role or skill keyword.")
    if not 1 <= page <= 50 or not 1 <= limit <= 50 or not 1 <= max_days_old <= 365:
        raise AdzunaConfigurationError("Use page 1–50, limit 1–50 and freshness 1–365 days.")
    country = country_code.strip().lower()
    if not country.isalpha() or len(country) != 2:
        raise AdzunaConfigurationError("Use a two-letter country code such as in.")

    params = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": limit,
        "what": query.strip(),
        "where": city.strip() or "India",
        "sort_by": "date",
        "max_days_old": max_days_old,
        "content-type": "application/json",
    }
    url = f"{BASE_URL}/jobs/{country}/search/{page}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, method="GET")
    try:
        with urlopen(request, timeout=25) as response:
            raw = response.read(5 * 1024 * 1024 + 1)
    except HTTPError as exc:
        if exc.code == 429:
            raise RuntimeError("Adzuna rate limit reached. Wait before searching again.") from exc
        if exc.code in {401, 403}:
            raise AdzunaConfigurationError("Adzuna rejected the key or this request. Check the app ID/key and account limits.") from exc
        raise RuntimeError(f"Adzuna returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("Could not reach Adzuna. Try again later.") from exc
    if len(raw) > 5 * 1024 * 1024:
        raise RuntimeError("Adzuna response exceeded the 5 MB safety limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Adzuna returned an unreadable response.") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("Adzuna returned an unexpected response.")
    if payload.get("exception"):
        raise RuntimeError(str(payload["exception"]))

    rows = payload.get("results", [])
    if not isinstance(rows, list):
        raise RuntimeError("Adzuna returned an unexpected results shape.")
    jobs = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        normalized = normalize_adzuna_job(item)
        if normalized["title"] and normalized["company"] and normalized["url"]:
            jobs.append(normalized)
    return jobs, {
        "provider": "Adzuna",
        "count": payload.get("count"),
        "page": page,
        "results_per_page": limit,
        "country": country.upper(),
    }
