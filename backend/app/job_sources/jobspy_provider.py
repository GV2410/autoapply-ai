"""Optional JobSpy adapter.

JobSpy is not installed by default. The adapter requires an explicit per-site
allowlist and never configures proxies or attempts to bypass access controls.
Review each source's terms and applicable law before enabling it.
"""
import math
import os
from typing import Any

SUPPORTED_SITES = {
    "linkedin", "indeed", "zip_recruiter", "glassdoor", "seek",
    "naukri", "hellowork", "bayt", "bdjobs", "google",
}
# These boards require explicit written platform authorisation for automated access.
# Use direct-search links unless the owner has a signed permission.
REQUIRES_PLATFORM_AUTHORIZATION = {"linkedin", "indeed", "naukri"}

class JobSourceConfigurationError(ValueError):
    pass

def configured_sites() -> set[str]:
    raw = os.getenv("JOBSPY_ALLOWED_SITES", "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}

def validate_sites(requested: list[str], allowed: set[str]) -> list[str]:
    sites = list(dict.fromkeys(item.strip().lower() for item in requested if item.strip()))
    if not sites:
        raise JobSourceConfigurationError("Select at least one job source.")
    unsupported = sorted(set(sites) - SUPPORTED_SITES)
    if unsupported:
        raise JobSourceConfigurationError("Unsupported JobSpy source(s): " + ", ".join(unsupported))
    restricted = sorted(set(sites) & REQUIRES_PLATFORM_AUTHORIZATION)
    authorized = {
        item.strip().lower()
        for item in os.getenv("JOBSPY_AUTHORIZED_SITES", "").split(",")
        if item.strip()
    }
    not_authorized = sorted(set(restricted) - authorized)
    if not_authorized:
        raise JobSourceConfigurationError(
            "Automated access to " + ", ".join(not_authorized) +
            " requires written platform authorisation. Use the direct platform-search links in AutoApply AI instead."
        )
    disabled = sorted(set(sites) - allowed)
    if disabled:
        raise JobSourceConfigurationError(
            "Source(s) are not enabled. Review their terms and explicitly add them to JOBSPY_ALLOWED_SITES: "
            + ", ".join(disabled)
        )
    return sites

def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()

def normalize_jobspy_row(row: dict[str, Any]) -> dict[str, str]:
    """Map JobSpy's documented dataframe fields into AutoApply's Job schema."""
    return {
        "title": _clean(row.get("title")),
        "company": _clean(row.get("company")),
        "location": _clean(row.get("location")) or "Not specified",
        "description": _clean(row.get("description")),
        "url": _clean(row.get("job_url")),
        "source": "JobSpy: " + (_clean(row.get("site")) or "unknown"),
    }

def discover_jobs(
    *,
    query: str,
    location: str,
    sites: list[str],
    results_wanted: int = 10,
    hours_old: int = 72,
) -> list[dict[str, str]]:
    """Search explicitly enabled public-source adapters through JobSpy."""
    allowed = configured_sites()
    selected = validate_sites(sites, allowed)
    if not query.strip():
        raise JobSourceConfigurationError("Search query cannot be empty.")
    if not 1 <= results_wanted <= 25:
        raise JobSourceConfigurationError("results_wanted must be between 1 and 25.")
    if not 1 <= hours_old <= 720:
        raise JobSourceConfigurationError("hours_old must be between 1 and 720.")

    try:
        from jobspy import scrape_jobs
    except ImportError as exc:
        raise RuntimeError(
            "Optional JobSpy integration is not installed. Install backend/requirements-jobspy.txt."
        ) from exc

    # No proxy settings, credential injection, CAPTCHA handling or browser bypass.
    frame = scrape_jobs(
        site_name=selected,
        search_term=query.strip(),
        location=location.strip() or None,
        results_wanted=results_wanted,
        hours_old=hours_old,
        country_indeed="India",
        fetch_description=False,
        verbose=0,
    )
    return [
        normalized
        for row in frame.to_dict(orient="records")
        if (normalized := normalize_jobspy_row(row))["title"] and normalized["company"]
    ]
