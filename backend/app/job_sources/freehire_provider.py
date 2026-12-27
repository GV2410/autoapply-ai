"""India-first Freehire catalogue connector.

Freehire's public read API is available for personal, non-commercial use.
A product that stores or displays these listings to other users requires
an API plan under Freehire's data licence.
"""
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..text_utils import clean_job_text

BASE_URL = "https://freehire.me/api/v1/jobs/search"
PROJECT_USER_AGENT = "AutoApplyAI/0.7 (+https://github.com/GV2410/autoapply-ai)"


class FreehireConfigurationError(ValueError):
    pass


def freehire_enabled() -> bool:
    personal_mode = os.getenv("FREEHIRE_PERSONAL_MODE", "false").strip().lower() == "true"
    api_key = bool(os.getenv("FREEHIRE_API_KEY", "").strip())
    return personal_mode or api_key


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    return str(value).strip()


def normalize_freehire_job(item: dict[str, Any]) -> dict[str, Any]:
    """Normalize the documented Freehire job shape into AutoApply's Job schema."""
    # Some API responses wrap a posting in a job member; accept both shapes.
    job = item.get("job") if isinstance(item.get("job"), dict) else item
    public_slug = _as_text(job.get("public_slug"))
    apply_url = _as_text(job.get("apply_url"))
    original_url = _as_text(job.get("url"))
    source_url = _as_text(job.get("source_url")) or original_url
    url = apply_url or source_url or (
        f"https://freehire.me/jobs/{public_slug}" if public_slug else ""
    )

    skills_value = job.get("skills") or []
    skills = (
        [str(skill).strip() for skill in skills_value if str(skill).strip()]
        if isinstance(skills_value, list)
        else []
    )
    description = clean_job_text(_as_text(job.get("description") or job.get("summary")))
    if skills:
        description = (description + "\n\nSkills: " + ", ".join(skills)).strip()

    return {
        "title": _as_text(job.get("title")),
        "company": _as_text(job.get("company")),
        "location": _as_text(job.get("location")) or ", ".join(
            part for part in [_as_text(job.get("cities")), _as_text(job.get("countries"))] if part
        ) or "Not specified",
        "description": description,
        "url": url,
        "source": "Freehire" + (
            f" · {_as_text(job.get('source'))}" if _as_text(job.get("source")) else ""
        ),
        "source_type": _as_text(job.get("source_type")),
        "source_url": source_url,
        "external_id": public_slug or _as_text(job.get("external_id")),
        "posted_at": _as_text(job.get("posted_at")),
        "application_deadline": _as_text(job.get("application_deadline")),
        "work_mode": _as_text(job.get("work_mode")),
        "employment_type": _as_text(job.get("employment_type")),
        "seniority": _as_text(job.get("seniority")),
        "skills": skills,
    }


def search_freehire(
    *,
    query: str,
    country_code: str = "IN",
    city: str = "",
    category: str = "",
    seniority: str = "intern,junior",
    employment_type: str = "full_time,internship",
    work_mode: str = "",
    posted_within_days: int | None = 30,
    open_within_days: int | None = 30,
    experience_years_max: int | None = 1,
    include_unspecified_seniority: bool = True,
    include_unspecified_experience: bool = True,
    source_type: str = "",
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Search open jobs; city is used instead of country because Freehire ORs geo facets."""
    if not freehire_enabled():
        raise FreehireConfigurationError(
            "India-wide Freehire search is disabled. Set FREEHIRE_PERSONAL_MODE=true "
            "for local personal/non-commercial use, or configure an API-plan key for "
            "a product use permitted by Freehire's data licence."
        )
    query = query.strip()
    if not query:
        raise FreehireConfigurationError("Enter a job title or skill keyword.")
    if country_code and (
        len(country_code.strip()) != 2 or not country_code.strip().isalpha()
    ):
        raise FreehireConfigurationError("country_code must be a two-letter code such as IN.")
    if not 1 <= limit <= 100:
        raise FreehireConfigurationError("limit must be between 1 and 100.")
    if not 0 <= offset <= 9900 or offset + limit > 10000:
        raise FreehireConfigurationError("offset plus limit must not exceed 10,000.")
    if posted_within_days is not None and not 1 <= posted_within_days <= 365:
        raise FreehireConfigurationError("posted_within_days must be between 1 and 365.")
    if open_within_days is not None and not 1 <= open_within_days <= 365:
        raise FreehireConfigurationError("open_within_days must be between 1 and 365.")
    if experience_years_max is not None and not 0 <= experience_years_max <= 20:
        raise FreehireConfigurationError("experience_years_max must be between 0 and 20.")
    if work_mode and work_mode not in {"remote", "hybrid", "onsite"}:
        raise FreehireConfigurationError("work_mode must be remote, hybrid or onsite.")

    params: dict[str, str | int] = {
        "q": query,
        "limit": limit,
        "offset": offset,
        "sort": "posted_at",
        "order": "desc",
    }

    # Freehire's geography facets are ORed, not ANDed. Use a city OR a country
    # filter, never both; this avoids accidentally widening a city search to all India.
    if city.strip():
        params["cities"] = city.strip()
    elif country_code.strip():
        params["countries"] = country_code.strip().upper()

    for key, value in (
        ("category", category),
        ("seniority", seniority),
        ("employment_type", employment_type),
        ("work_mode", work_mode),
        ("source_type", source_type),
    ):
        if value.strip():
            params[key] = value.strip()

    if seniority.strip() and include_unspecified_seniority:
        params["seniority_include_unspecified"] = "true"
    if experience_years_max is not None:
        params["experience_years_max"] = experience_years_max
        if include_unspecified_experience:
            params["experience_include_unspecified"] = "true"
    if posted_within_days is not None:
        params["posted_within_days"] = posted_within_days
    if open_within_days is not None:
        params["open_within_days"] = open_within_days

    headers = {"User-Agent": PROJECT_USER_AGENT, "Accept": "application/json"}
    api_key = os.getenv("FREEHIRE_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = Request(BASE_URL + "?" + urlencode(params), headers=headers, method="GET")
    try:
        with urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 429:
            raise RuntimeError("Freehire rate limit reached. Pause before retrying.") from exc
        if exc.code == 403:
            raise FreehireConfigurationError(
                "Freehire denied this request. Check the API key and whether its plan permits this use."
            ) from exc
        raise RuntimeError(f"Freehire API returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Could not retrieve India job listings from Freehire.") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Freehire returned an unexpected response shape.")
    if payload.get("error"):
        raise RuntimeError(str(payload["error"]))

    data = payload.get("data", [])
    if not isinstance(data, list):
        raise RuntimeError("Freehire returned an unexpected response shape.")

    jobs: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        normalized = normalize_freehire_job(item)
        if normalized["title"] and normalized["company"] and normalized["url"]:
            jobs.append(normalized)

    meta = payload.get("meta", {}) if isinstance(payload.get("meta", {}), dict) else {}
    return jobs, meta
