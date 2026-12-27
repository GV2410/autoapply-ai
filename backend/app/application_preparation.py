"""Evidence-grounded material preparation for a saved job application.

The first implementation is intentionally deterministic. It may reorder or
surface facts already present in the candidate profile/resume, but it never
creates an achievement, qualification, project or employment claim.
"""
from __future__ import annotations

import re
from typing import Any

from .job_intelligence import analyse_job_description
from .text_utils import clean_job_text


def _sentences(value: str) -> list[str]:
    text = clean_job_text(value, max_chars=30000)
    chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [part.strip(" \t\r\n•*-") for part in chunks if len(part.strip(" \t\r\n•*-")) >= 18]


def _contains_term(text: str, term: str) -> bool:
    return bool(re.search(
        r"(?<![a-z0-9])" + re.escape(term.strip()) + r"(?![a-z0-9])",
        text,
        flags=re.IGNORECASE,
    ))


def _unique(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value.casefold() not in seen:
            seen.add(value.casefold())
            result.append(value)
    return result


def build_resume_evidence(candidate: Any, job: Any) -> tuple[list[dict[str, str]], list[str]]:
    """Find exact resume excerpts that support job skills; never invent bullets."""
    resume = clean_job_text(candidate.resume_text or "", max_chars=30000)
    sentences = _sentences(resume)
    analysis = analyse_job_description(job.description or "")
    required_skills = _unique(list(job.skills or []) + list(analysis.get("skills") or []))
    suggestions: list[dict[str, str]] = []
    not_found: list[str] = []

    for skill in required_skills[:30]:
        match = next((sentence for sentence in sentences if _contains_term(sentence, skill)), None)
        if match:
            suggestions.append({
                "id": "skill-" + re.sub(r"[^a-z0-9]+", "-", skill.casefold()).strip("-"),
                "requirement": skill,
                "evidence_quote": match[:420],
                "action": "Consider moving this existing evidence closer to the top of your CV for this application. Keep the wording factual.",
                "decision": "pending",
            })
        else:
            not_found.append(skill)

    return suggestions, not_found


def build_application_materials(candidate: Any, job: Any) -> dict[str, Any]:
    """Create editable drafts using only user/profile/resume facts already recorded."""
    name = (candidate.full_name or "").strip() or "[Your name]"
    education = (candidate.education or "").strip()
    graduation = (candidate.graduation_year or "").strip()
    skills = [part.strip() for part in re.split(r"[,;\n]", candidate.skills or "") if part.strip()]
    resume = clean_job_text(candidate.resume_text or "", max_chars=30000)
    resume_sentences = _sentences(resume)
    evidence_suggestions, not_found = build_resume_evidence(candidate, job)

    education_phrase = education or "[Add your degree / education]"
    if graduation:
        education_phrase += f", expected graduation {graduation}"

    skill_phrase = ", ".join(skills[:8]) if skills else "the skills detailed in my resume"
    role_overlap = [
        skill for skill in (job.skills or [])
        if any(_contains_term(skill, candidate_skill) or _contains_term(candidate_skill, skill) for candidate_skill in skills)
    ]
    role_overlap = _unique(role_overlap)[:6]
    aligned_phrase = ", ".join(role_overlap or skills[:4]) or "my academic background and relevant skills"

    evidence_for_letter = [
        item["evidence_quote"] for item in evidence_suggestions[:2]
    ]
    evidence_sentence = ""
    if evidence_for_letter:
        evidence_sentence = (
            "\n\nExamples already documented in my resume include:\n"
            + "\n".join(f"- {quote}" for quote in evidence_for_letter)
        )

    cover_letter = (
        "Dear Hiring Team,\n\n"
        f"I am writing to express my interest in the {job.title} opportunity at {job.company}. "
        f"My background includes {education_phrase}, and my profile lists skills such as {skill_phrase}.\n\n"
        f"I am interested in this role because it would allow me to apply and continue developing "
        f"my capabilities in areas relevant to {job.title}. The skills from my background that appear "
        f"most relevant to this opportunity include {aligned_phrase}."
        f"{evidence_sentence}\n\n"
        "I would welcome the opportunity to discuss how my background aligns with the requirements "
        "of the role. Thank you for your time and consideration.\n\n"
        f"Sincerely,\n{name}"
    )

    about_answer = (
        f"I am {name}. My educational background is {education_phrase}. "
        f"My profile lists skills including {skill_phrase}. "
        "I am looking to apply these skills in an early-career role where I can contribute, learn "
        "and build practical experience."
    )

    why_answer = (
        f"I am interested in the {job.title} role at {job.company} because it aligns with my interest "
        f"in this area and provides an opportunity to apply skills relevant to the position. "
        f"The areas from my current background that appear most relevant are {aligned_phrase}. "
        "I would like to understand the team's expectations and how I could contribute."
    )

    skill_answer = (
        f"The skills listed in my profile that are relevant to this role include {skill_phrase}. "
        + (
            "My resume contains the following supporting examples: "
            + " | ".join(evidence_for_letter)
            if evidence_for_letter else
            "I have not yet identified a matching resume excerpt for the specific requirements; "
            "I will review my resume and add a verified example before using this answer."
        )
    )

    answers = [
        {
            "id": "tell-us-about-yourself",
            "question": "Tell us about yourself.",
            "answer": about_answer,
            "evidence": [education_phrase, skill_phrase],
        },
        {
            "id": "why-this-role",
            "question": f"Why are you interested in the {job.title} role?",
            "answer": why_answer,
            "evidence": [job.title, job.company, aligned_phrase],
        },
        {
            "id": "relevant-skills",
            "question": "What relevant skills and experience would you bring?",
            "answer": skill_answer,
            "evidence": evidence_for_letter or [skill_phrase],
        },
    ]

    return {
        "cover_letter_draft": cover_letter,
        "resume_suggestions": evidence_suggestions,
        "skills_without_resume_evidence": not_found,
        "application_answers": answers,
        "notice": (
            "Drafts use only your saved profile and resume text. Check every statement, edit the wording "
            "to your voice, and remove anything you cannot personally verify before using it."
        ),
    }
