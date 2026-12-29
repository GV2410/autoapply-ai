"""Explainable, conservative resume-to-job compatibility scoring."""
from __future__ import annotations

import re
from typing import Optional

from .job_intelligence import analyse_job_description
from .skill_catalog import custom_skill_key, detect_skill_map, detect_skill_keys, display_skill_labels


STOP = {
    "with", "from", "that", "this", "your", "will", "have", "and", "the",
    "for", "are", "you", "our", "job", "role", "years", "year", "work",
    "using", "use", "ability", "strong", "good", "excellent", "required",
    "preferred", "candidate", "responsibilities", "requirements"
}

# A title or a list of a few keywords is not enough to produce a percentage.
# Return an explicit insufficient-data state instead of manufacturing a score.
MIN_JOB_DESCRIPTION_CHARS = 35
MIN_JOB_DESCRIPTION_WORDS = 6


def terms(text: str) -> set[str]:
    """Return normalised word tokens while dropping common filler words."""
    return {
        word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{1,}", (text or "").lower())
        if word not in STOP
    }


def _contains_phrase(text: str, phrase: str) -> bool:
    text = (text or "").lower()
    phrase = phrase.lower()
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _detected_skills(text: str) -> set[str]:
    """Use the same shared catalogue as job-description extraction."""
    return detect_skill_keys(text)


def _role_score(candidate_roles: str, job_title: str) -> Optional[int]:
    if not candidate_roles.strip() or not job_title.strip():
        return None
    wanted = terms(candidate_roles)
    actual = terms(job_title)
    if not wanted or not actual:
        return None
    return round(100 * len(wanted & actual) / len(wanted))


def _education_score(candidate_education: str, resume_text: str, job_text: str) -> Optional[int]:
    jd = (job_text or "").lower()
    candidate = f"{candidate_education} {resume_text}".lower()
    requires_masters = any(x in jd for x in ("master's degree", "masters degree", "master degree", "postgraduate", "mba required", "msc required"))
    requires_bachelors = any(x in jd for x in ("bachelor's degree", "bachelors degree", "bachelor degree", "undergraduate degree", "bsc required", "b.com required"))
    requires_degree = "degree required" in jd or "degree in" in jd
    if not (requires_masters or requires_bachelors or requires_degree):
        return None
    has_masters = any(x in candidate for x in ("master", "mba", "msc", "m.sc", "postgraduate"))
    has_bachelors = any(x in candidate for x in ("bachelor", "bsc", "b.sc", "b.com", "bcom", "undergraduate", "graduation"))
    if requires_masters:
        return 100 if has_masters else 0
    if requires_bachelors or requires_degree:
        return 100 if (has_bachelors or has_masters) else 0
    return None


def _experience_score(resume_text: str, job_text: str) -> Optional[int]:
    jd = (job_text or "").lower()
    matches = re.findall(r"(\d+)\s*\+?\s*years?", jd)
    if not matches:
        return None
    required = max(int(value) for value in matches)
    candidate_years = re.findall(r"(\d+)\s*\+?\s*years?", (resume_text or "").lower())
    if not candidate_years:
        return None
    actual = max(int(value) for value in candidate_years)
    return 100 if actual >= required else 0


def _location_score(candidate_location: str, job_location: str) -> Optional[int]:
    candidate = (candidate_location or "").strip().lower()
    job = (job_location or "").strip().lower()
    if not candidate or not job or job in {"not specified", "not specified location"}:
        return None
    if "remote" in job:
        return 100
    return 100 if candidate in job or job in candidate else 0


def _empty_breakdown() -> dict:
    return {
        "skills": {"weight": 40, "score": None, "matched": [], "missing": []},
        "role": {"weight": 30, "score": None, "matched": [], "missing": []},
        "education": {"weight": 15, "score": None, "matched": [], "missing": []},
        "location": {"weight": 10, "score": None, "matched": [], "missing": []},
        "experience": {"weight": 5, "score": None, "matched": [], "missing": []},
    }


def _insufficient_result(job_text: str) -> dict:
    return {
        "score": None,
        "status": "insufficient_data",
        "matched_terms": [],
        "missing_terms": [],
        "matched_skills": [],
        "missing_skills": [],
        "developing_skills": [],
        "custom_skills": [],
        "unparsed_requirements": [],
        "coverage_notice": (
            "No reliable percentage can be calculated from an empty or very short description. "
            "Open the employer's original listing and review its full requirements."
        ),
        "breakdown": _empty_breakdown(),
        "dimensions_scored": 0,
        "notice": "Insufficient job description data — resume compatibility is N/A, not 0%.",
    }


def score_job(
    resume_text: str,
    job_text: str,
    *,
    candidate_skills: str = "",
    candidate_roles: str = "",
    candidate_education: str = "",
    candidate_location: str = "",
    job_title: str = "",
    job_location: str = "",
    candidate_skill_entries: list[dict] | None = None,
) -> dict:
    """Calculate a transparent compatibility score, or N/A where evidence is thin.

    Dimensions with insufficient information are omitted and remaining weights
    are re-normalised. Job descriptions below the minimum evidence threshold
    never receive a numeric score. A curated skill inventory is shared with the
    JD analyser so missing skills cannot disappear due to list drift.
    """
    description = (job_text or "").strip()
    description_words = re.findall(r"\b[\w+#./-]+\b", description)
    if len(description) < MIN_JOB_DESCRIPTION_CHARS or len(description_words) < MIN_JOB_DESCRIPTION_WORDS:
        return _insufficient_result(description)

    resume = f"{resume_text or ''} {candidate_skills or ''}"
    jd = f"{job_title or ''} {description}"
    skill_entries = candidate_skill_entries or []
    confirmed_entries = [
        entry for entry in skill_entries
        if str(entry.get("proficiency") or "beginner") != "learning"
    ]
    developing_entries = [
        entry for entry in skill_entries
        if str(entry.get("proficiency") or "beginner") == "learning"
    ]
    confirmed_profile_terms = " ".join(
        " ".join([str(entry.get("name") or ""), *[str(alias) for alias in (entry.get("aliases") or [])]])
        for entry in confirmed_entries
    )
    candidate_skill_map = detect_skill_map(
        f"{resume} {confirmed_profile_terms}",
        confirmed_entries,
    )
    required_skill_map = detect_skill_map(description, skill_entries)
    required_skill_set = set(required_skill_map)
    candidate_skill_set = set(candidate_skill_map)
    developing_skill_keys = {
        custom_skill_key(str(entry.get("name") or ""))
        for entry in developing_entries
        if entry.get("name")
    } & required_skill_set
    matched_skill_keys = candidate_skill_set & required_skill_set
    developing_skill_keys -= matched_skill_keys
    missing_skill_keys = required_skill_set - matched_skill_keys - developing_skill_keys
    matched_skills = sorted(
        {required_skill_map[key] for key in matched_skill_keys},
        key=str.casefold,
    )
    developing_skills = sorted(
        {required_skill_map[key] for key in developing_skill_keys},
        key=str.casefold,
    )
    missing_skills = sorted(
        {required_skill_map[key] for key in missing_skill_keys},
        key=str.casefold,
    )
    custom_skills = sorted(
        {
            required_skill_map[key]
            for key in required_skill_set
            if key.startswith("candidate:")
        },
        key=str.casefold,
    )

    skill_score = (
        round(100 * len(matched_skill_keys) / len(required_skill_set))
        if required_skill_set else None
    )

    matched_terms = sorted(terms(resume) & terms(description))
    missing_terms = sorted(terms(description) - terms(resume))
    breakdown = {
        "skills": {"weight": 40, "score": skill_score, "matched": matched_skills, "missing": missing_skills},
        "role": {"weight": 30, "score": _role_score(candidate_roles, job_title), "matched": [], "missing": []},
        "education": {"weight": 15, "score": _education_score(candidate_education, resume_text, description), "matched": [], "missing": []},
        "location": {"weight": 10, "score": _location_score(candidate_location, job_location), "matched": [], "missing": []},
        "experience": {"weight": 5, "score": _experience_score(resume_text, description), "matched": [], "missing": []},
    }
    available = [item for item in breakdown.values() if item["score"] is not None]
    if not available:
        overall = None
        status = "insufficient_data"
    else:
        total_weight = sum(item["weight"] for item in available)
        overall = round(sum(item["score"] * item["weight"] for item in available) / total_weight)
        status = "scored"

    analysis = analyse_job_description(description, custom_skill_entries=skill_entries)
    return {
        "score": overall,
        "status": status,
        "matched_terms": matched_terms[:25],
        "missing_terms": missing_terms[:25],
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "developing_skills": developing_skills,
        "custom_skills": custom_skills,
        "unparsed_requirements": analysis.get("unparsed_requirements", []),
        "coverage_notice": analysis.get("coverage_notice") or (
            "This score uses a curated skill dictionary. Compare the original job description for requirements the parser may not recognise."
        ),
        "breakdown": breakdown,
        "dimensions_scored": len(available),
        "notice": (
            "Heuristic compatibility indicator, not a hiring probability. "
            "Unavailable dimensions are excluded and remaining weights are normalised."
            if status == "scored"
            else "Insufficient profile evidence to calculate a reliable match percentage. Review the original job description."
        ),
    }
