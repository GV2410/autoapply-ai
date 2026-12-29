"""Deterministic, evidence-backed job description extraction.

The analyser uses a shared curated skill dictionary and explicit evidence. It
never treats its skill inventory as exhaustive; unrecognised requirements are
surfaced for manual review.
"""
from __future__ import annotations

import re
from typing import Any

from .skill_catalog import SKILL_LABELS, ALL_SKILL_ALIASES, detect_skill_map, is_known_skill_phrase
from .text_utils import clean_job_text


DISCIPLINES = [
    "Data Science", "Data Analytics", "Computer Science", "Information Technology",
    "Statistics", "Mathematics", "Economics", "Finance", "Accounting", "Commerce",
    "Business Administration", "Business Analytics", "Management", "Engineering",
    "Actuarial Science", "Operations Research",
]

_IGNORED_REQUIREMENTS = {
    "and", "or", "with", "in", "of", "the", "a", "an", "good", "strong",
    "excellent", "effective", "written", "verbal", "communication", "skills",
    "skill", "experience", "years", "year", "required", "preferred",
    "proficiency", "proficient", "knowledge", "familiarity", "ability",
    "problem solving", "problem-solving", "teamwork", "collaboration",
    "stakeholder management", "attention to detail", "analytical thinking",
    "bachelor degree", "bachelors degree", "masters degree", "degree",
}
_REQUIREMENT_LABEL = re.compile(
    r"\b(?:technical\s+)?(?:skills?|technologies|tech(?:nology)?\s+stack|"
    r"tools|frameworks|platforms|libraries|databases|programming\s+languages|"
    r"must[- ]have|nice[- ]to[- ]have|required\s+skills?)\b\s*[:\-–]\s*(.*)",
    flags=re.IGNORECASE,
)
def _unique(items: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _context(text: str, match: re.Match[str], radius: int = 85) -> str:
    start = max(0, match.start() - radius)
    end = min(len(text), match.end() + radius)
    return re.sub(r"\s+", " ", text[start:end]).strip()


def _looks_like_unmapped_technical_term(value: str, custom_skill_entries: list[dict] | None = None) -> bool:
    phrase = re.sub(r"\s+", " ", value.strip(" \t\r\n•*-:()[]{}"))
    # Remove sentence punctuation left on the final item in a labelled list.
    phrase = re.sub(r"[.,;:]+$", "", phrase).strip()
    if not phrase or len(phrase) > 70:
        return False
    lowered = phrase.casefold()
    if lowered in _IGNORED_REQUIREMENTS or is_known_skill_phrase(phrase):
        return False
    for entry in custom_skill_entries or []:
        known = [str(entry.get("name") or "")] + [str(item) for item in (entry.get("aliases") or [])]
        if any(lowered == item.strip().casefold() for item in known if item.strip()):
            return False
    words = re.findall(r"[A-Za-z][A-Za-z0-9+#./-]*", phrase)
    if not words or len(words) > 6:
        return False
    if all(word.casefold() in _IGNORED_REQUIREMENTS for word in words):
        return False
    # In labelled technical lists, proper nouns, acronyms, camel-case tokens,
    # versioned names and punctuation-bearing names are useful review signals.
    return bool(
        re.search(r"\d|[+#./]", phrase)
        or re.search(r"[a-z][A-Z]", phrase)
        or re.search(r"\b[A-Z]{2,}\b", phrase)
        or (len(words) <= 4 and any(word[:1].isupper() for word in words))
    )


def _unparsed_requirements(text: str, custom_skill_entries: list[dict] | None = None) -> list[str]:
    candidates: list[str] = []
    for line in text.splitlines():
        clean_line = re.sub(r"\s+", " ", line).strip()
        if not clean_line:
            continue
        candidate_text = ""
        labelled = _REQUIREMENT_LABEL.search(clean_line)
        if labelled:
            candidate_text = re.split(
                r"(?<=[.!?])\s+(?=[A-Za-z0-9])",
                labelled.group(1),
                maxsplit=1,
            )[0]
        # Deliberately do not infer unfamiliar skills from free-form prose such
        # as "experience with..." or "knowledge of...". Those phrases are too
        # broad and produced false positives in the authored India benchmark.
        # The UI still tells candidates to check the original job description.
        if not candidate_text:
            continue
        # Split common list separators without splitting names such as CI/CD.
        parts = re.split(r"\s*[,;|•]\s*|\s+\band\b\s+|\s+\bor\b\s+", candidate_text, flags=re.I)
        for part in parts:
            phrase = re.sub(r"\s+", " ", part.strip(" \t\r\n•*-:()[]{}"))
            phrase = re.sub(r"[.,;:]+$", "", phrase).strip()
            if _looks_like_unmapped_technical_term(phrase, custom_skill_entries):
                candidates.append(phrase)
    return _unique(candidates)[:20]


def _extract_cgpa(text: str) -> tuple[float | None, float | None, re.Match[str] | None]:
    score = r"(\d{1,2}(?:\.\d{1,2})?)"
    scale = r"(10(?:\.0)?|4(?:\.0)?|5(?:\.0)?)"
    patterns = [
        # Indian wording: "minimum 7.5 CGPA on a 10 scale".
        rf"\b(?:(?:minimum|min\.?|at least|not less than)\s*)?{score}\s*\+?\s*(?:cgpa|gpa)\s+on\s+(?:a\s+)?{scale}\s*(?:[- ]point)?\s*scale\b",
        # Conventional wording: "minimum 3.5/4.0 GPA" or "7.5 CGPA out of 10".
        rf"\b(?:minimum|min\.?|at least|not less than)?\s*{score}\s*\+?\s*(?:cgpa|gpa)?\s*(?:/|out of)\s*{scale}\b",
        # Common Indian shorthand: "7.5+ CGPA".
        rf"\b{score}\s*\+\s*(?:cgpa|gpa)\b",
        rf"\b(?:minimum|min\.?|at least|not less than)\s*{score}\s*(?:cgpa|gpa)\b",
        rf"\b(?:cgpa|gpa)\s*(?:of|:|>=|at least|minimum)?\s*{score}\s*\+?\b",
    ]
    for index, pattern in enumerate(patterns):
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            continue
        min_value = float(match.group(1))
        scale_value = float(match.group(2)) if index in (0, 1) and match.lastindex and match.lastindex >= 2 and match.group(2) else None
        return min_value, scale_value, match
    return None, None, None


def analyse_job_description(
    description: str,
    *,
    custom_skill_entries: list[dict] | None = None,
) -> dict[str, Any]:
    text = clean_job_text(description)
    lower = text.casefold()
    evidence: list[dict[str, str]] = []

    degree_levels: list[str] = []
    degree_patterns = [
        ("Postgraduate", r"\b(postgraduate|post[- ]graduate|master'?s degree|mba|m\.?\s?sc|m\.?\s?tech|m\.?\s?com|ph\.?\s?d|doctorate)\b"),
        ("Undergraduate", r"\b(undergraduate|undergrad|bachelor'?s degree|b\.?\s?sc|b\.?\s?tech|b\.?\s?com|b\.?\s?ba|b\.?\s?a)\b"),
        ("Diploma", r"\bdiploma\b"),
    ]
    for label, pattern in degree_patterns:
        match = re.search(pattern, lower, flags=re.I)
        if match:
            degree_levels.append(label)
            evidence.append({"field": "degree_level", "text": _context(text, match, 55)})

    disciplines: list[str] = []
    for discipline in DISCIPLINES:
        match = re.search(r"(?<![a-z0-9])" + re.escape(discipline) + r"(?![a-z0-9])", text, flags=re.I)
        if match:
            disciplines.append(discipline)
            if len(disciplines) <= 5:
                evidence.append({"field": "discipline", "text": _context(text, match, 45)})

    graduation_years: list[str] = []
    for line in text.splitlines():
        if re.search(r"\b(batch|graduat\w*|pass[- ]?out|year of completion|complet\w* in)\b", line, flags=re.I):
            graduation_years.extend(re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", line))
            evidence.append({"field": "graduation_years", "text": line.strip()[:180]})
    graduation_years = _unique(graduation_years)

    min_cgpa, cgpa_scale, cgpa_match = _extract_cgpa(text)
    if cgpa_match:
        evidence.append({"field": "cgpa", "text": _context(text, cgpa_match, 55)})

    skill_map = detect_skill_map(text, custom_skill_entries)
    skills = sorted(set(skill_map.values()), key=str.casefold)
    custom_skill_names = {
        str(entry.get("name") or "").strip()
        for entry in (custom_skill_entries or [])
        if entry.get("name")
    }
    custom_skills = sorted(
        [label for key, label in skill_map.items() if key.startswith("candidate:")],
        key=str.casefold,
    )
    unparsed = _unparsed_requirements(text, custom_skill_entries)
    for item in unparsed[:6]:
        evidence.append({"field": "unparsed_requirement", "text": item})

    experience = None
    experience_match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(?:\+|to|-)?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:relevant\s+)?experience\b",
        text,
        flags=re.I,
    )
    if experience_match:
        experience = experience_match.group(0)
        evidence.append({"field": "experience", "text": _context(text, experience_match, 55)})
    elif re.search(r"\b(fresher|freshers|entry[- ]level|recent graduate|no prior experience)\b", text, flags=re.I):
        experience = "Fresher / entry-level wording found"
        match = re.search(r"\b(fresher|freshers|entry[- ]level|recent graduate|no prior experience)\b", text, flags=re.I)
        evidence.append({"field": "experience", "text": _context(text, match, 55)})

    work_mode = ""
    for label, pattern in [
        ("remote", r"\b(remote|work from home|wfh)\b"),
        ("hybrid", r"\bhybrid\b"),
        ("onsite", r"\b(on[- ]site|on[- ]premises|work from office)\b"),
    ]:
        if re.search(pattern, lower):
            work_mode = label
            break

    employment_type = ""
    if re.search(r"\b(internship|intern\b|industrial training)\b", lower):
        employment_type = "internship"
    elif re.search(r"\b(full[- ]time|permanent role)\b", lower):
        employment_type = "full_time"
    elif re.search(r"\b(part[- ]time)\b", lower):
        employment_type = "part_time"
    elif re.search(r"\b(contract|contractual)\b", lower):
        employment_type = "contract"

    extracted_count = sum(bool(value) for value in [
        degree_levels, disciplines, graduation_years, min_cgpa is not None,
        skills, experience, work_mode, employment_type,
    ])
    confidence = "low" if extracted_count == 0 else "medium" if extracted_count < 4 else "high"

    return {
        "degree_levels": _unique(degree_levels),
        "disciplines": _unique(disciplines),
        "graduation_years": graduation_years,
        "min_cgpa": min_cgpa,
        "cgpa_scale": cgpa_scale,
        "skills": _unique(skills),
        "custom_skills": custom_skills,
        "unparsed_requirements": unparsed,
        "coverage_notice": (
            "This is a curated local skill dictionary, not an exhaustive parser. "
            "Compare the technical requirements with the employer's original description."
        ),
        "experience_text": experience,
        "work_mode": work_mode,
        "employment_type": employment_type,
        "confidence": confidence,
        "evidence": evidence[:18],
        "notice": "Rule-based extraction, not an employer-verified interpretation. Review the evidence and original listing before applying.",
    }
