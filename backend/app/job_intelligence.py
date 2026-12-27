"""Deterministic, evidence-backed job description extraction.

This deliberately avoids inventing requirements. Only recognised phrases are
returned, and callers must present extracted criteria for user confirmation.
"""
from __future__ import annotations

import re
from typing import Any

from .text_utils import clean_job_text

KNOWN_SKILLS = [
    "Python", "SQL", "Excel", "Power BI", "Tableau", "Looker", "R",
    "Java", "JavaScript", "C++", "Machine Learning", "Statistics",
    "Financial Modelling", "Financial Analysis", "Accounting", "Valuation",
    "Data Analysis", "Data Visualisation", "Data Visualization", "ETL",
    "PowerPoint", "Google Sheets", "Salesforce", "HubSpot", "SAP",
    "Market Research", "Business Analysis", "Stakeholder Management",
    "Communication", "Project Management", "Agile", "Jira",
]

DISCIPLINES = [
    "Data Science", "Data Analytics", "Computer Science", "Information Technology",
    "Statistics", "Mathematics", "Economics", "Finance", "Accounting", "Commerce",
    "Business Administration", "Business Analytics", "Management", "Engineering",
    "Actuarial Science", "Operations Research",
]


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


def analyse_job_description(description: str) -> dict[str, Any]:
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

    min_cgpa = None
    cgpa_scale = None
    cgpa_patterns = [
        r"\b(?:minimum|min\.?|at least|not less than)\s*(\d(?:\.\d{1,2})?)\s*(?:cgpa|gpa)?\s*(?:/|out of)\s*(10|4|5)\b",
        r"\b(?:minimum|min\.?|at least)\s*(\d(?:\.\d{1,2})?)\s*(?:cgpa|gpa)\b",
        r"\b(?:cgpa|gpa)\s*(?:of|:|>=|at least|minimum)?\s*(\d(?:\.\d{1,2})?)\s*(?:/|out of)\s*(10|4|5)\b",
    ]
    for pattern in cgpa_patterns:
        match = re.search(pattern, text, flags=re.I)
        if match:
            min_cgpa = float(match.group(1))
            if match.lastindex and match.lastindex >= 2 and match.group(2):
                cgpa_scale = float(match.group(2))
            evidence.append({"field": "cgpa", "text": _context(text, match, 55)})
            break

    skills: list[str] = []
    for skill in KNOWN_SKILLS:
        if re.search(r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])", text, flags=re.I):
            skills.append(skill)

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
        "experience_text": experience,
        "work_mode": work_mode,
        "employment_type": employment_type,
        "confidence": confidence,
        "evidence": evidence[:12],
        "notice": "Rule-based extraction, not an employer-verified interpretation. Review the evidence before applying these criteria.",
    }
