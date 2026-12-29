"""Himalayas free public API adapter for remote jobs open to Indian candidates.

Himalayas requires no API key. The API's applicationLink is preserved as the
Apply destination; each listing also carries a visible source link to Himalayas.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone, timedelta
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..text_utils import clean_job_text

BASE_URL = "https://himalayas.app/jobs/api/search"
INDIA_UTC_OFFSET = 5.5
USER_AGENT = "AutoApplyAI/0.11 (+https://github.com/GV2410/autoapply-ai)"


class HimalayasProviderError(RuntimeError):
    pass


def _timestamp(value: Any) -> str:
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return ""


def _list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if value is None:
        return []
    return [str(value).strip()] if str(value).strip() else []


def _timezone_allows_india(values: Any) -> bool:
    if not isinstance(values, list) or not values:
        return True
    for value in values:
        try:
            if abs(float(value) - INDIA_UTC_OFFSET) < 0.01:
                return True
        except (TypeError, ValueError):
            text_value = str(value).strip().upper().replace("UTC", "").replace(" ", "")
            if text_value in {"+5:30", "+05:30", "5.5"}:
                return True
    return False


def normalize_himalayas_job(item: dict[str, Any]) -> dict[str, Any]:
    title = str(item.get("title") or "").strip()
    company = str(item.get("companyName") or "").strip()
    description = clean_job_text(str(item.get("description") or item.get("excerpt") or ""), max_chars=8000)
    restrictions = [part.upper() for part in _list(item.get("locationRestrictions"))]
    open_to_india = not restrictions or "IN" in restrictions or "INDIA" in restrictions

    location = "Remote · India eligible" if open_to_india else "Remote · restricted location"
    categories = _list(item.get("categories")) + _list(item.get("parentCategories"))
    seniority = ", ".join(_list(item.get("seniority")))
    employment = str(item.get("employmentType") or "").strip()
    employment_type = {
        "Full Time": "full_time",
        "Part Time": "part_time",
        "Intern": "internship",
        "Contractor": "contract",
        "Temporary": "temporary",
        "Volunteer": "volunteer",
    }.get(employment, employment.lower().replace(" ", "_"))

    salary_min = item.get("minSalary")
    salary_max = item.get("maxSalary")
    salary_currency = str(item.get("currency") or "").strip().upper()
    salary_period = str(
        item.get("salaryPeriod") or ("annual" if salary_min is not None or salary_max is not None else "")
    ).strip().lower()

    return {
        "title": title,
        "company": company or "Company not supplied",
        "location": location,
        "description": description,
        "url": str(item.get("applicationLink") or "").strip(),  # preserve unchanged per API terms
        "source": "Himalayas",
        "source_type": "remote_api",
        "source_url": "https://himalayas.app",
        "external_id": str(item.get("guid") or "").strip(),
        # Himalayas pubDate is an update timestamp, not an original posting date.
        "posted_at": _timestamp(item.get("pubDate")),
        "source_updated_at": _timestamp(item.get("pubDate")),
        "application_deadline": _timestamp(item.get("expiryDate")),
        "work_mode": "remote",
        "employment_type": employment_type,
        "seniority": seniority,
        "skills": categories[:30],
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_currency": salary_currency,
        "salary_period": salary_period,
    }


def search_himalayas(
    *,
    query: str,
    country_code: str = "IN",
    city: str = "",
    seniority: str = "Entry-level",
    employment_types: str = "Full Time,Intern",
    limit: int = 20,
    page: int = 1,
    updated_within_days: int | None = 30,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not query.strip():
        raise HimalayasProviderError("Enter a role or skill keyword.")
    if not 1 <= limit <= 20 or not 1 <= page <= 50:
        raise HimalayasProviderError("Himalayas supports pages 1–50 and at most 20 jobs per request.")
    if updated_within_days is not None and not 1 <= updated_within_days <= 365:
        raise HimalayasProviderError("updated_within_days must be between 1 and 365.")
    # Himalayas is a country-eligible remote source, not a city-level source.
    # Do not append city to the keyword query; it would hide relevant remote roles.
    params = {
        "q": query.strip(),
        "country": country_code.strip().upper(),
        "timezone": "UTC+05:30" if country_code.strip().upper() == "IN" else "",
        "seniority": seniority,
        "employment_type": employment_types,
        "sort": "recent",
        "page": page,
    }
    request = Request(
        BASE_URL + "?" + urlencode(params),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(request, timeout=25) as response:
            raw = response.read(5 * 1024 * 1024 + 1)
    except HTTPError as exc:
        if exc.code == 429:
            raise HimalayasProviderError("Himalayas rate limit reached. Pause before retrying.") from exc
        raise HimalayasProviderError(f"Himalayas returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        raise HimalayasProviderError("Could not reach the Himalayas remote-jobs API.") from exc
    if len(raw) > 5 * 1024 * 1024:
        raise HimalayasProviderError("Himalayas response exceeded the 5 MB safety limit.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HimalayasProviderError("Himalayas returned an unreadable response.") from exc
    if not isinstance(payload, dict):
        raise HimalayasProviderError("Himalayas returned an unexpected response.")
    rows = payload.get("jobs")
    if rows is None:
        rows = payload.get("data", [])
    if not isinstance(rows, list):
        raise HimalayasProviderError("Himalayas returned an unexpected results shape.")

    jobs = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        restrictions = [part.upper() for part in _list(item.get("locationRestrictions"))]
        if restrictions and "IN" not in restrictions and "INDIA" not in restrictions:
            continue
        if not _timezone_allows_india(item.get("timezoneRestrictions")):
            continue
        updated_at = _timestamp(item.get("pubDate"))
        if updated_within_days is not None and updated_at:
            try:
                updated_dt = datetime.fromisoformat(updated_at)
                if datetime.now(timezone.utc) - updated_dt > timedelta(days=updated_within_days):
                    continue
            except ValueError:
                pass
        normalized = normalize_himalayas_job(item)
        if not normalized["title"] or not normalized["url"]:
            continue
        jobs.append(normalized)
    return jobs[:limit], {
        "provider": "Himalayas",
        "country": country_code.upper(),
        "remote_only": True,
        "count": payload.get("totalCount", len(jobs)),
        "page": page,
        # The API docs explicitly say not to stop on a short page; stop only when
        # a raw API page contains no rows.
        "page_has_results": bool(rows),
        "freshness_basis": "last_updated",
    }
