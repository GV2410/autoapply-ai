"""Transparent eligibility checks using only explicit candidate facts and job criteria."""

from __future__ import annotations

import re
from typing import Any


def _get(value: Any, key: str, default=None):
    if value is None:
        return default
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def _normalise(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().casefold())


def _criteria_list(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        # Gracefully handle older/manual data that may have been stored as text.
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def evaluate_eligibility(candidate: Any, job: Any) -> dict:
    """Assess explicit hard criteria; missing facts are unconfirmed, never guessed."""
    checks: list[dict] = []
    mismatches = 0
    unconfirmed = 0

    def add_check(key: str, requirement: str, candidate_value: Any, result: str, explanation: str):
        nonlocal mismatches, unconfirmed
        checks.append({
            "key": key,
            "requirement": requirement,
            "candidate_value": candidate_value,
            "result": result,
            "explanation": explanation,
        })
        if result == "mismatch":
            mismatches += 1
        elif result == "unconfirmed":
            unconfirmed += 1

    degree_requirements = _criteria_list(_get(job, "eligible_degree_levels"))
    if degree_requirements:
        candidate_degree = str(_get(candidate, "degree_level", "") or "").strip()
        allowed = {_normalise(item) for item in degree_requirements}
        if not candidate_degree:
            add_check("degree_level", ", ".join(degree_requirements), None, "unconfirmed",
                      "Add your degree level to the Eligibility Passport.")
        elif "any" in allowed or _normalise(candidate_degree) in allowed:
            add_check("degree_level", ", ".join(degree_requirements), candidate_degree, "match",
                      "Your recorded degree level matches the listed criterion.")
        else:
            add_check("degree_level", ", ".join(degree_requirements), candidate_degree, "mismatch",
                      "Your recorded degree level does not match the listed criterion.")

    discipline_requirements = _criteria_list(_get(job, "eligible_disciplines"))
    if discipline_requirements:
        candidate_discipline = str(_get(candidate, "discipline", "") or "").strip()
        allowed = {_normalise(item) for item in discipline_requirements}
        if not candidate_discipline:
            add_check("discipline", ", ".join(discipline_requirements), None, "unconfirmed",
                      "Add your degree discipline to the Eligibility Passport.")
        elif "any" in allowed or _normalise(candidate_discipline) in allowed:
            add_check("discipline", ", ".join(discipline_requirements), candidate_discipline, "match",
                      "Your recorded discipline matches the listed criterion.")
        else:
            add_check("discipline", ", ".join(discipline_requirements), candidate_discipline, "mismatch",
                      "Your recorded discipline does not exactly match the listed criterion.")

    graduation_requirements = _criteria_list(_get(job, "graduation_years"))
    if graduation_requirements:
        candidate_year = str(_get(candidate, "graduation_year", "") or "").strip()
        allowed = {_normalise(item) for item in graduation_requirements}
        if not candidate_year:
            add_check("graduation_year", ", ".join(graduation_requirements), None, "unconfirmed",
                      "Add your expected graduation year to the profile.")
        elif _normalise(candidate_year) in allowed:
            add_check("graduation_year", ", ".join(graduation_requirements), candidate_year, "match",
                      "Your graduation year is included in the eligible batch.")
        else:
            add_check("graduation_year", ", ".join(graduation_requirements), candidate_year, "mismatch",
                      "Your graduation year is not included in the listed eligible batch.")

    min_cgpa = _get(job, "min_cgpa")
    if min_cgpa is not None:
        candidate_cgpa = _get(candidate, "cgpa")
        candidate_scale = _get(candidate, "cgpa_scale")
        required_scale = _get(job, "cgpa_scale")
        requirement = f"At least {min_cgpa}"
        if required_scale is not None:
            requirement += f" on a {required_scale} scale"
        if candidate_cgpa is None or candidate_scale is None:
            add_check("cgpa", requirement, candidate_cgpa, "unconfirmed",
                      "Enter both your CGPA and its scale; no value is assumed.")
        elif required_scale is None:
            add_check("cgpa", requirement, candidate_cgpa, "unconfirmed",
                      "The job's CGPA scale is not specified, so the values cannot be compared safely.")
        elif abs(float(candidate_scale) - float(required_scale)) > 1e-9:
            add_check("cgpa", requirement, f"{candidate_cgpa}/{candidate_scale}", "unconfirmed",
                      "The candidate and job use different grading scales; no automatic conversion is applied.")
        elif float(candidate_cgpa) >= float(min_cgpa):
            add_check("cgpa", requirement, f"{candidate_cgpa}/{candidate_scale}", "match",
                      "Your recorded CGPA meets the stated minimum on the same scale.")
        else:
            add_check("cgpa", requirement, f"{candidate_cgpa}/{candidate_scale}", "mismatch",
                      "Your recorded CGPA is below the stated minimum on the same scale.")

    if not checks:
        overall_status = "insufficient_information"
        label = "Not enough structured criteria"
        summary = "Add explicit eligibility criteria to this job before an eligibility assessment can be made."
    elif mismatches:
        overall_status = "potentially_ineligible"
        label = "Potentially ineligible"
        summary = "At least one recorded candidate fact does not meet a listed job criterion."
    elif unconfirmed:
        overall_status = "needs_confirmation"
        label = "Needs confirmation"
        summary = "Known criteria have no recorded mismatch, but some requirements cannot yet be verified."
    else:
        overall_status = "eligible_on_known_facts"
        label = "Eligible on known facts"
        summary = "All structured criteria entered for this job match the candidate facts currently on record."

    return {
        "overall_status": overall_status,
        "label": label,
        "summary": summary,
        "checks": checks,
        "disclaimer": "This checks only the structured criteria entered here. It does not guarantee employer eligibility or assess requirements that were not supplied.",
    }
