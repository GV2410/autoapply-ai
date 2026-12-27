"""Transparent eligibility checks using only explicit candidate facts and job criteria."""

from __future__ import annotations

import re
from typing import Any

DISCIPLINES = (
    "Data Science", "Data Analytics", "Computer Science", "Information Technology",
    "Statistics", "Mathematics", "Economics", "Finance", "Accounting", "Commerce",
    "Business Administration", "Business Analytics", "Management", "Engineering",
    "Actuarial Science", "Operations Research", "Physics", "Chemistry",
)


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
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(part).strip() for part in value if str(part).strip()]
    return []


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = _normalise(item)
        if key and key not in seen:
            seen.add(key)
            output.append(item)
    return output


def _extract_degree_levels(values: list[str]) -> tuple[list[str], list[str]]:
    """Map common JD phrases to known degree levels; preserve unparsed phrases."""
    found: list[str] = []
    unparsed: list[str] = []
    for raw in values:
        text = _normalise(raw)
        if text in {"any", "any degree", "all degrees"}:
            found.append("Any")
        else:
            matched = False
            if re.search(r"\b(postgraduate|post graduate|post-graduate|master'?s?|mba|m\.?\s?sc|m\.?\s?tech|m\.?\s?com|doctorate|ph\.?\s?d)\b", text):
                found.append("Postgraduate")
                matched = True
            if re.search(r"\b(undergraduate|undergrad|bachelor'?s?|b\.?\s?sc|b\.?\s?tech|b\.?\s?com|b\.?\s?ba|b\.?\s?a)\b", text):
                found.append("Undergraduate")
                matched = True
            if re.search(r"\bdiploma\b", text):
                found.append("Diploma")
                matched = True
            if not matched:
                unparsed.append(raw)
    return _unique(found), unparsed


def _extract_disciplines(values: list[str]) -> tuple[list[str], list[str]]:
    found: list[str] = []
    unparsed: list[str] = []
    for raw in values:
        text = _normalise(raw)
        if text in {"any", "any discipline", "all disciplines", "related discipline", "relevant discipline"}:
            found.append("Any")
            continue
        matches = [
            discipline for discipline in DISCIPLINES
            if re.search(r"(?<![a-z0-9])" + re.escape(_normalise(discipline)) + r"(?![a-z0-9])", text)
        ]
        if matches:
            found.extend(matches)
        else:
            unparsed.append(raw)
    return _unique(found), unparsed


def _extract_years(values: list[str]) -> tuple[list[str], list[str]]:
    found: list[str] = []
    unparsed: list[str] = []
    for raw in values:
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", raw)
        if years:
            found.extend(years)
        else:
            unparsed.append(raw)
    return _unique(found), unparsed


def evaluate_eligibility(candidate: Any, job: Any) -> dict:
    """Assess explicit hard criteria; missing or unparseable facts stay unconfirmed."""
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

    raw_degree = _criteria_list(_get(job, "eligible_degree_levels"))
    degree_requirements, degree_unparsed = _extract_degree_levels(raw_degree)
    if raw_degree:
        candidate_degree = str(_get(candidate, "degree_level", "") or "").strip()
        if not degree_requirements:
            add_check(
                "degree_level", ", ".join(raw_degree), candidate_degree or None, "unconfirmed",
                "This degree requirement is written as free text and could not be safely classified. Review it in the job criteria."
            )
        elif not candidate_degree:
            add_check("degree_level", ", ".join(degree_requirements), None, "unconfirmed",
                      "Add your degree level to the Eligibility Passport.")
        elif "Any" in degree_requirements or _normalise(candidate_degree) in {_normalise(item) for item in degree_requirements}:
            add_check("degree_level", ", ".join(degree_requirements), candidate_degree, "match",
                      "Your recorded degree level matches the recognised degree requirement.")
        else:
            add_check("degree_level", ", ".join(degree_requirements), candidate_degree, "mismatch",
                      "Your recorded degree level does not match the recognised degree requirement.")

    raw_disciplines = _criteria_list(_get(job, "eligible_disciplines"))
    # A common JD format combines degree and discipline in one sentence:
    # "Undergraduate degree in Data Science, Statistics or a related discipline".
    combined_degree_phrases = [
        item for item in raw_degree
        if re.search(r"\b(in|major|discipline|field of)\b", item, flags=re.IGNORECASE)
    ]
    discipline_input = raw_disciplines + combined_degree_phrases
    discipline_requirements, discipline_unparsed = _extract_disciplines(discipline_input)
    if raw_disciplines or discipline_requirements:
        candidate_discipline = str(_get(candidate, "discipline", "") or "").strip()
        if not discipline_requirements:
            add_check(
                "discipline", ", ".join(raw_disciplines or combined_degree_phrases),
                candidate_discipline or None, "unconfirmed",
                "The discipline requirement could not be safely extracted. Review the original job wording."
            )
        elif not candidate_discipline:
            add_check("discipline", ", ".join(discipline_requirements), None, "unconfirmed",
                      "Add your degree discipline to the Eligibility Passport.")
        elif "Any" in discipline_requirements or _normalise(candidate_discipline) in {_normalise(item) for item in discipline_requirements}:
            add_check("discipline", ", ".join(discipline_requirements), candidate_discipline, "match",
                      "Your recorded discipline matches one of the recognised listed disciplines.")
        else:
            add_check("discipline", ", ".join(discipline_requirements), candidate_discipline, "mismatch",
                      "Your recorded discipline does not match the recognised listed disciplines.")

    raw_years = _criteria_list(_get(job, "graduation_years"))
    graduation_requirements, years_unparsed = _extract_years(raw_years)
    if raw_years:
        candidate_year = str(_get(candidate, "graduation_year", "") or "").strip()
        if not graduation_requirements:
            add_check(
                "graduation_year", ", ".join(raw_years), candidate_year or None, "unconfirmed",
                "No graduation year could be extracted safely from this requirement. Review the original job wording."
            )
        elif not candidate_year:
            add_check("graduation_year", ", ".join(graduation_requirements), None, "unconfirmed",
                      "Add your expected graduation year to the profile.")
        elif _normalise(candidate_year) in {_normalise(item) for item in graduation_requirements}:
            add_check("graduation_year", ", ".join(graduation_requirements), candidate_year, "match",
                      "Your graduation year is included in the recognised eligible batch.")
        else:
            add_check("graduation_year", ", ".join(graduation_requirements), candidate_year, "mismatch",
                      "Your graduation year is not included in the recognised eligible batch.")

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
        summary = "At least one recorded candidate fact does not meet a recognised listed criterion."
    elif unconfirmed:
        overall_status = "needs_confirmation"
        label = "Needs confirmation"
        summary = "No known mismatch was found, but some requirements could not be verified or parsed safely."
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
