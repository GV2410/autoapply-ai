"""Deterministic, evidence-preserving resume tailoring.

This module does not invent resume bullets or claim new qualifications. It
parses the extracted source resume into sections, ranks whole sections using
job-relevant keyword overlap, and preserves every source paragraph unchanged.
The original uploaded resume_text is never modified.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from .job_intelligence import analyse_job_description
from .text_utils import clean_job_text


SECTION_ALIASES = {
    "summary": "Professional Summary",
    "professional summary": "Professional Summary",
    "profile": "Profile",
    "career objective": "Career Objective",
    "objective": "Career Objective",
    "professional experience": "Professional Experience",
    "work experience": "Work Experience",
    "experience": "Experience",
    "employment history": "Professional Experience",
    "internships": "Internships",
    "internship experience": "Internships",
    "projects": "Projects",
    "academic projects": "Projects",
    "personal projects": "Projects",
    "key projects": "Projects",
    "technical skills": "Technical Skills",
    "skills": "Skills",
    "core skills": "Skills",
    "key skills": "Skills",
    "education": "Education",
    "academic background": "Education",
    "certifications": "Certifications",
    "certificates": "Certifications",
    "achievements": "Achievements",
    "awards": "Achievements",
    "leadership": "Leadership & Activities",
    "leadership and activities": "Leadership & Activities",
    "positions of responsibility": "Leadership & Activities",
    "extracurricular activities": "Leadership & Activities",
    "volunteering": "Volunteering",
    "volunteer experience": "Volunteering",
    "publications": "Publications",
    "languages": "Languages",
    "additional information": "Additional Information",
    "interests": "Interests",
    "references": "References",
}

SECTION_PRIORITY = {
    "Professional Summary": 0,
    "Profile": 1,
    "Career Objective": 2,
    "Professional Experience": 3,
    "Work Experience": 3,
    "Experience": 3,
    "Internships": 4,
    "Projects": 5,
    "Technical Skills": 6,
    "Skills": 6,
    "Education": 7,
    "Certifications": 8,
    "Achievements": 9,
    "Leadership & Activities": 10,
    "Volunteering": 11,
    "Publications": 12,
    "Languages": 13,
    "Additional Information": 14,
    "Interests": 15,
    "References": 16,
}


def _normalise_heading(line: str) -> str:
    value = line.strip().strip(":").strip()
    value = re.sub(r"^\d{1,2}\s*[.)\-:]\s*", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.casefold()


def _heading_for(line: str) -> str | None:
    normalised = _normalise_heading(line)
    if normalised in SECTION_ALIASES:
        return SECTION_ALIASES[normalised]
    # Accept headings with a trailing colon only; avoid interpreting prose as headings.
    if len(line.strip()) <= 42 and line.strip().endswith(":"):
        trimmed = line.strip().rstrip(":").casefold()
        return SECTION_ALIASES.get(trimmed)
    return None


def _unique(values: list[str]) -> list[str]:
    result = []
    seen = set()
    for value in values:
        clean = str(value or "").strip()
        if clean and clean.casefold() not in seen:
            seen.add(clean.casefold())
            result.append(clean)
    return result


def _contains_term(text: str, term: str) -> bool:
    candidate = term.strip()
    if not candidate:
        return False
    # Use word boundaries for ordinary terms; preserve multi-word technology names.
    return bool(re.search(
        r"(?<![a-z0-9])" + re.escape(candidate) + r"(?![a-z0-9])",
        text,
        flags=re.IGNORECASE,
    ))


def _split_resume_sections(source_text: str) -> list[dict[str, Any]]:
    cleaned = clean_job_text(source_text or "", max_chars=50000)
    lines = [line.rstrip() for line in cleaned.replace("\r\n", "\n").replace("\r", "\n").split("\n")]

    sections: list[dict[str, Any]] = []
    current_heading = "Profile"
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_lines, current_heading
        paragraphs = [line.strip() for line in current_lines if line.strip()]
        if paragraphs:
            index = len(sections) + 1
            slug = re.sub(r"[^a-z0-9]+", "-", current_heading.casefold()).strip("-") or "section"
            sections.append({
                "id": f"{slug}-{index}",
                "heading": current_heading,
                "paragraphs": paragraphs,
                "included": True,
                "matched_skills": [],
                "relevance_score": 0,
            })
        current_lines = []

    for line in lines:
        value = line.strip()
        if not value:
            if current_lines and current_lines[-1] != "":
                current_lines.append("")
            continue
        heading = _heading_for(value)
        if heading:
            flush()
            current_heading = heading
        else:
            current_lines.append(value)

    flush()
    if not sections:
        paragraphs = [line.strip() for line in lines if line.strip()]
        if paragraphs:
            sections.append({
                "id": "resume-content-1",
                "heading": "Resume Content",
                "paragraphs": paragraphs,
                "included": True,
                "matched_skills": [],
                "relevance_score": 0,
            })
    return sections


def build_tailored_resume(candidate: Any, job: Any, resume_decisions: list[dict] | None = None) -> dict[str, Any]:
    """Build a new per-application resume structure without changing source resume text."""
    source_text = clean_job_text(candidate.resume_text or "", max_chars=50000)
    if not source_text.strip():
        raise ValueError("Upload a selectable-text PDF resume before creating a tailored version.")

    job_analysis = analyse_job_description(job.description or "")
    required_skills = _unique(
        list(job.skills or []) + list(job_analysis.get("skills") or [])
    )[:40]
    source_skills = [item.strip() for item in re.split(r"[,;\n]", candidate.skills or "") if item.strip()]
    # Only surface candidate-declared skills in notes when the uploaded resume also contains them.
    resume_terms = _unique(required_skills + source_skills)
    sections = _split_resume_sections(source_text)

    prioritised_skills = [
        str(item.get("requirement") or "").strip()
        for item in (resume_decisions or [])
        if item.get("decision") == "prioritise" and item.get("requirement")
    ]
    prioritised_skills = [skill for skill in prioritised_skills if _contains_term(source_text, skill)]
    matched_skills = [
        skill for skill in required_skills
        if _contains_term(source_text, skill)
    ]
    not_evidenced = [
        skill for skill in required_skills
        if not _contains_term(source_text, skill)
    ]

    for section in sections:
        section_text = "\n".join(section["paragraphs"])
        section_matches = [skill for skill in resume_terms if _contains_term(section_text, skill)]
        section["matched_skills"] = section_matches
        # A transparent count of matched terms is used only to order entire sections.
        section["relevance_score"] = len([
            skill for skill in required_skills if _contains_term(section_text, skill)
        ])
        section["candidate_prioritised_matches"] = [
            skill for skill in prioritised_skills if _contains_term(section_text, skill)
        ]

    # Keep summary/profile first. Reorder only entire sections; paragraph content and
    # paragraph ordering inside each section are preserved byte-for-byte after PDF text extraction.
    sections.sort(key=lambda section: (
        0 if section["heading"] in {"Professional Summary", "Profile", "Career Objective"} else 1,
        -len(section.get("candidate_prioritised_matches", [])),
        -int(section.get("relevance_score", 0)),
        SECTION_PRIORITY.get(section["heading"], 50),
    ))

    evidence = []
    for section in sections:
        for paragraph in section["paragraphs"]:
            matches = [skill for skill in required_skills if _contains_term(paragraph, skill)]
            if matches:
                evidence.append({
                    "section": section["heading"],
                    "excerpt": paragraph[:500],
                    "matched_skills": matches,
                })
    evidence = evidence[:50]

    header = {
        "full_name": (candidate.full_name or "").strip(),
        "email": (candidate.email or "").strip(),
        "phone": (candidate.phone or "").strip(),
        "location": (candidate.location or "").strip(),
        "linkedin_url": (candidate.linkedin_url or "").strip(),
        "github_url": (candidate.github_url or "").strip(),
        "portfolio_url": (candidate.portfolio_url or "").strip(),
    }
    source_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()

    return {
        "role_title": job.title or "",
        "company": job.company or "",
        "header": header,
        "summary": "",
        "sections": sections,
        "tailoring_notes": {
            "matched_job_skills": matched_skills,
            "candidate_prioritised_skills": prioritised_skills,
            "skills_not_found_in_resume_text": not_evidenced,
            "section_order": [section["heading"] for section in sections],
            "evidence": evidence,
            "changes": [
                "Created a separate copy for this application.",
                "Reordered whole resume sections using exact job-skill overlap.",
                "Preserved all source paragraphs and their order within each section.",
                "No new achievements, metrics, dates, qualifications or skills were generated.",
            ],
            "source_resume_preserved": True,
        },
        "source_resume_hash": source_hash,
    }
