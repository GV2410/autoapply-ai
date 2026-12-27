"""Optional Freehire catalogue client.

No-key access is intended for personal and non-commercial use only.
For a product offered to other users, configure an API-plan key and ensure
the applicable Freehire data licence permits the intended use.
"""
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://freehire.me/api/v1/jobs/search"
PROJECT_USER_AGENT = "AutoApplyAI/0.1 (+https://github.com/GV2410/autoapply-ai)"

class FreehireConfigurationError(ValueError):
    pass

def freehire_enabled() -> bool:
    personal_mode = os.getenv("FREEHIRE_PERSONAL_MODE", "false").strip().lower() == "true"
    api_key = bool(os.getenv("FREEHIRE_API_KEY", "").strip())
    return personal_mode or api_key

def normalize_freehire_job(item: dict[str, Any]) -> dict[str, str]:
    slug = str(item.get("public_slug") or "").strip()
    apply_url = str(item.get("apply_url") or "").strip()
    url = apply_url or (f"https://freehire.me/jobs/{slug}" if slug else str(item.get("url") or "").strip())
    location = str(item.get("location") or "").strip() or "Not specified"
    description = str(item.get("description") or "").strip()
    skills = item.get("skills") or []
    if isinstance(skills, list) and skills:
        description = (description + "\n\nSkills: " + ", ".join(map(str, skills))).strip()
    return {
        "title": str(item.get("title") or "").strip(),
        "company": str(item.get("company") or "").strip(),
        "location": location,
        "description": description,
        "url": url,
        "source": "Freehire",
    }

def search_freehire(
    *,
    query: str,
    country_code: str = "IN",
    category: str = "",
    seniority: str = "",
    employment_type: str = "",
    limit: int = 20,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if not freehire_enabled():
        raise FreehireConfigurationError(
            "Freehire search is disabled. Set FREEHIRE_PERSONAL_MODE=true for local personal/non-commercial use, "
            "or configure a valid API-plan key for a product use permitted by Freehire's data licence."
        )
    if not query.strip():
        raise FreehireConfigurationError("Search query cannot be empty.")
    if not 1 <= limit <= 50:
        raise FreehireConfigurationError("limit must be between 1 and 50.")
    if country_code and not country_code.strip().isalpha():
        raise FreehireConfigurationError("country_code must be an alphabetic country code such as IN.")

    params: dict[str, str | int] = {"q": query.strip(), "limit": limit}
    if country_code.strip():
        params["countries"] = country_code.strip().upper()
    if category.strip():
        params["category"] = category.strip()
    if seniority.strip():
        params["seniority"] = seniority.strip()
    if employment_type.strip():
        params["employment_type"] = employment_type.strip()

    headers = {"User-Agent": PROJECT_USER_AGENT, "Accept": "application/json"}
    api_key = os.getenv("FREEHIRE_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    request = Request(BASE_URL + "?" + urlencode(params), headers=headers, method="GET")
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 429:
            raise RuntimeError("Freehire rate limit reached. Wait before retrying.") from exc
        raise RuntimeError(f"Freehire API returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Could not retrieve job listings from Freehire.") from exc

    data = payload.get("data", [])
    if not isinstance(data, list):
        raise RuntimeError("Freehire returned an unexpected response shape.")
    jobs = [
        normalized
        for item in data
        if isinstance(item, dict)
        if (normalized := normalize_freehire_job(item))["title"] and normalized["company"]
    ]
    meta = payload.get("meta", {}) if isinstance(payload.get("meta", {}), dict) else {}
    return jobs, meta
