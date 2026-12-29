"""Grounded application material preparation.

The default writer is deterministic and uses candidate-confirmed stories.
An optional local Ollama model can rewrite the drafts in the candidate's
voice. No remote LLM endpoint is used.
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


def _story_value(story: Any, key: str) -> Any:
    if isinstance(story, dict):
        return story.get(key)
    return getattr(story, key, None)


def _story_dict(story: Any) -> dict[str, Any]:
    return {
        key: _story_value(story, key)
        for key in ("id", "category", "title", "situation", "actions", "result", "learning", "skills")
    }


def _ensure_sentence(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else text + "."


def _story_action_sentence(value: str) -> str:
    """Turn common action fragments into readable first-person sentences."""
    text = (value or "").strip()
    if not text:
        return ""
    lowered = text.casefold()
    if re.match(r"^(i|we|my|our|the team|the group|as a team|while working|during)\b", lowered):
        return _ensure_sentence(text)
    if lowered.startswith("responsible for "):
        return _ensure_sentence("I was " + text)
    if lowered.startswith("working with "):
        return _ensure_sentence("I worked with " + text[len("working with "):])
    if lowered.startswith("leading "):
        return _ensure_sentence("I led " + text[len("leading "):])
    common_past_verbs = (
        "built", "created", "developed", "analysed", "analyzed", "managed",
        "used", "designed", "implemented", "automated", "cleaned", "combined",
        "prepared", "presented", "coordinated", "supported", "delivered",
        "reviewed", "researched", "wrote", "wrote", "tested", "integrated",
        "tracked", "organised", "organized", "led", "improved", "reduced",
        "handled", "worked", "collaborated", "conducted", "created",
    )
    first_word = re.match(r"([A-Za-z]+)\b", lowered)
    if first_word and first_word.group(1) in common_past_verbs:
        return _ensure_sentence("I " + text[0].lower() + text[1:])
    return _ensure_sentence("My contribution included " + text[0].lower() + text[1:])


def _story_outcome_sentence(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    lowered = text.casefold()
    if re.match(r"^(i|we|the|this|it|our|my|as a result)\b", lowered):
        return _ensure_sentence(text)
    result_verbs = (
        "improved", "reduced", "increased", "decreased", "enabled", "helped",
        "saved", "cut", "raised", "lowered", "delivered", "provided",
        "supported", "allowed", "made", "made it",
    )
    first_word = re.match(r"([A-Za-z]+)\b", lowered)
    if first_word and first_word.group(1) in result_verbs:
        return _ensure_sentence("This " + text[0].lower() + text[1:])
    return _ensure_sentence("The result was that " + text[0].lower() + text[1:])


def _story_learning_sentence(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return ""
    lowered = text.casefold()
    if re.match(r"^(i learned|i developed|this taught|i realised|i realized|i now)\b", lowered):
        return _ensure_sentence(text)
    if lowered.startswith(("how ", "that ", "why ", "when ", "what ", "where ")):
        return _ensure_sentence("I learned " + text[0].lower() + text[1:])
    return _ensure_sentence("I learned " + text[0].lower() + text[1:])


def _story_context_phrase(category: str) -> str:
    return {
        "internship": "During an internship",
        "project": "In a project",
        "leadership": "In a college leadership role",
        "coursework": "As part of my coursework",
        "freelance": "While working on a freelance assignment",
        "other": "In one example",
    }.get(str(category or "").casefold(), "In one example")


def _rank_stories(stories: list[Any], role_skills: list[str]) -> list[dict[str, Any]]:
    ranked = []
    for story in stories:
        item = _story_dict(story)
        story_skills = [str(value) for value in (item.get("skills") or [])]
        # Story titles are labels only. Relevance must come from the candidate's
        # actual situation/actions/results or explicitly recorded skills.
        searchable = " ".join([
            str(item.get("situation") or ""),
            str(item.get("actions") or ""),
            str(item.get("result") or ""),
            str(item.get("learning") or ""),
            " ".join(story_skills),
        ])
        overlap = [skill for skill in role_skills if _contains_term(searchable, skill)]
        item["matched_skills"] = overlap
        ranked.append((len(overlap), item))
    ranked.sort(key=lambda pair: (pair[0], bool(pair[1].get("result")), bool(pair[1].get("learning"))), reverse=True)
    return [item for _, item in ranked]


def build_resume_evidence(
    candidate: Any,
    job: Any,
    candidate_skill_entries: list[dict] | None = None,
) -> tuple[list[dict[str, str]], list[str]]:
    """Find exact resume excerpts that support job skills; never invent bullets."""
    resume = clean_job_text(candidate.resume_text or "", max_chars=30000)
    sentences = _sentences(resume)
    analysis = analyse_job_description(
        job.description or "",
        custom_skill_entries=candidate_skill_entries,
    )
    required_skills = _unique(list(job.skills or []) + list(analysis.get("skills") or []))
    suggestions: list[dict[str, str]] = []
    not_found: list[str] = []

    custom_by_name = {
        str(item.get("name") or "").strip().casefold(): item
        for item in (candidate_skill_entries or [])
        if item.get("name")
    }
    for skill in required_skills[:30]:
        custom_entry = custom_by_name.get(skill.casefold())
        match_terms = [skill]
        if custom_entry:
            aliases = custom_entry.get("aliases") or []
            if isinstance(aliases, str):
                aliases = [aliases]
            match_terms.extend(str(alias) for alias in aliases if str(alias).strip())
        match = next(
            (
                sentence for sentence in sentences
                if any(_contains_term(sentence, term) for term in match_terms)
            ),
            None,
        )
        if match:
            suggestions.append({
                "id": "skill-" + re.sub(r"[^a-z0-9]+", "-", skill.casefold()).strip("-"),
                "requirement": skill,
                "evidence_quote": match[:420],
                "action": "This is already in your CV. Consider moving it nearer to the top if it is relevant to this role.",
                "decision": "pending",
            })
        else:
            not_found.append(skill)

    return suggestions, not_found


def build_application_materials(
    candidate: Any,
    job: Any,
    stories: list[Any] | None = None,
    candidate_skill_entries: list[dict] | None = None,
) -> dict[str, Any]:
    """Create candidate-specific, editable material from profile, resume and story-bank facts."""
    name = (candidate.full_name or "").strip() or "[Your name]"
    education = (candidate.education or "").strip()
    graduation = (candidate.graduation_year or "").strip()
    skill_entries = candidate_skill_entries or []
    confirmed_entries = [
        item for item in skill_entries
        if str(item.get("proficiency") or "beginner") != "learning"
    ]
    skills = _unique(
        [part.strip() for part in re.split(r"[,;\n]", candidate.skills or "") if part.strip()]
        + [str(item.get("name") or "").strip() for item in confirmed_entries if item.get("name")]
    )
    evidence_suggestions, not_found = build_resume_evidence(candidate, job, skill_entries)

    education_phrase = education or "[Add your degree / education]"
    if graduation:
        education_phrase += f", expected graduation {graduation}"

    has_resume = bool((candidate.resume_text or "").strip())
    skill_phrase = ", ".join(skills[:8]) if skills else (
        "the skills detailed in my resume" if has_resume else "the skills I am developing"
    )
    analysis = analyse_job_description(
        job.description or "",
        custom_skill_entries=skill_entries,
    )
    required_skills = _unique(list(job.skills or []) + list(analysis.get("skills") or []))
    role_overlap = [
        skill for skill in required_skills
        if any(_contains_term(skill, candidate_skill) or _contains_term(candidate_skill, skill) for candidate_skill in skills)
    ]
    role_overlap = _unique(role_overlap)[:6]
    aligned_phrase = ", ".join(role_overlap or skills[:4]) or "the skills I have been developing"

    evidence_for_letter = [item["evidence_quote"] for item in evidence_suggestions[:2]]
    ordered_stories = _rank_stories(stories or [], required_skills or skills)
    # Never insert an unrelated story merely because it is the newest saved example.
    selected_story = next(
        (story for story in ordered_stories if story.get("matched_skills")),
        None,
    )

    if selected_story:
        situation_sentence = _ensure_sentence(str(selected_story.get("situation") or ""))
        action_sentence = _story_action_sentence(str(selected_story.get("actions") or ""))
        outcome_sentence = _story_outcome_sentence(str(selected_story.get("result") or ""))
        learning_sentence = _story_learning_sentence(str(selected_story.get("learning") or ""))
        story_skills = _unique(
            [str(value) for value in (selected_story.get("skills") or [])]
            + [str(value) for value in selected_story.get("matched_skills", [])]
        )
        story_skill_phrase = ", ".join(story_skills[:5]) or aligned_phrase
        story_intro = _story_context_phrase(str(selected_story.get("category") or "other"))
        story_context = " ".join(
            part for part in (situation_sentence, action_sentence, outcome_sentence, learning_sentence) if part
        )

        story_opening = ""
        if situation_sentence:
            lead = (
                situation_sentence
                if re.match(r"^(i|we|our|my|the team|the group)\b", situation_sentence, flags=re.I)
                else situation_sentence[0].lower() + situation_sentence[1:]
            )
            story_opening = story_intro + ", " + lead
        story_narrative = " ".join(
            part for part in (story_opening, action_sentence, outcome_sentence, learning_sentence) if part
        )
        about_answer = (
            f"I'm completing {education_phrase}. {story_narrative} "
            f"I have also been building my skills in {skill_phrase}. "
            f"I'm now looking for an early-career role where I can apply that experience in a practical setting."
        )
        why_answer = (
            f"The {job.title} role at {job.company} interests me because it involves work related to {aligned_phrase}. "
            f"{story_narrative} "
            f"I would like to build on that experience while contributing to the team's work."
        )
        skill_answer = (
            f"I can bring {story_skill_phrase} and a practical approach to learning. "
            f"{story_narrative}"
        ).strip()
        story_letter = story_narrative
        # Keep provenance useful in the UI without pasting internal Story Bank titles
        # into copy-ready cover letters or application answers.
        story_evidence = [situation_sentence, action_sentence, outcome_sentence, learning_sentence, story_skill_phrase]
    else:
        about_answer = (
            f"I'm completing {education_phrase}. My current focus is {skill_phrase}. "
            f"I'm looking for a first or early-career opportunity where I can apply those skills to real business problems, "
            f"learn from the team and build stronger practical experience."
        )
        why_answer = (
            f"The {job.title} role at {job.company} caught my attention because it connects with the areas I have been studying "
            f"and the skills I am developing, particularly {aligned_phrase}. "
            f"I would like to understand the work the team is doing and where someone at my stage could contribute."
        )
        has_resume = bool((candidate.resume_text or "").strip())
        if has_resume:
            skill_answer = (
                f"My profile lists {skill_phrase}. My uploaded CV may contain relevant examples; "
                f"I have not added a separate experience story to my Story Bank yet. "
                f"I would rather discuss a specific example I can explain properly than claim experience without context."
            )
        else:
            skill_answer = (
                f"My profile lists {skill_phrase}. I have not added a separate project or work story to my Story Bank yet. "
                f"I would rather give a specific example I can explain properly than claim experience without context."
            )
        story_letter = ""
        story_evidence = []

    has_resume = bool((candidate.resume_text or "").strip())
    resume_evidence_line = (
        "One relevant example already in my CV is: " + evidence_for_letter[0]
        if evidence_for_letter else ""
    )
    fallback_cover_paragraph = (
        "I have been developing these skills through my studies and the work described in my CV."
        if has_resume else
        f"My current focus is building a stronger foundation in {aligned_phrase} through my studies. "
        "I am keen to apply these skills in a practical setting and continue learning from an experienced team."
    )
    cover_letter = (
        f"Dear Hiring Team,\n\n"
        f"I'm applying for the {job.title} role at {job.company}. I'm completing {education_phrase}, "
        f"and my current profile highlights {aligned_phrase}.\n\n"
        f"{story_letter if story_letter else fallback_cover_paragraph}\n\n"
        f"{resume_evidence_line}\n\n"
        f"I would welcome the opportunity to discuss how my current skills and experience could support your team.\n\n"
        f"Regards,\n{name}"
    )

    answers = [
        {
            "id": "tell-us-about-yourself",
            "question": "Tell us about yourself.",
            "answer": about_answer,
            "evidence": [education_phrase, skill_phrase] + story_evidence[:3],
        },
        {
            "id": "why-this-role",
            "question": f"Why are you interested in the {job.title} role?",
            "answer": why_answer,
            "evidence": [job.title, job.company, aligned_phrase] + story_evidence[:3],
        },
        {
            "id": "relevant-skills",
            "question": "What relevant skills and experience would you bring?",
            "answer": skill_answer,
            "evidence": story_evidence[:5] or [skill_phrase],
        },
    ]

    voice_note = {
        "natural": "Natural wording based on the candidate's own details and examples.",
        "direct": "Direct and concise wording. Avoid lengthy introductions.",
        "warm": "Warm, approachable wording without exaggerated enthusiasm.",
        "confident": "Confident and specific wording without overclaiming.",
    }.get(getattr(candidate, "voice_preference", "natural"), "Natural wording.")

    return {
        "cover_letter_draft": cover_letter,
        "resume_suggestions": evidence_suggestions,
        "skills_without_resume_evidence": not_found,
        "application_answers": answers,
        "selected_story_id": selected_story.get("id") if selected_story else None,
        "story_bank_count": len(stories or []),
        "voice_note": voice_note,
        "notice": (
            "These drafts use your saved profile and the experience stories you entered. "
            + ("Exact CV excerpts are included where relevant. " if has_resume else "No CV was uploaded, so no CV-based experience is claimed. ")
            + "Review the detail, edit the wording so it sounds like you, and remove anything you cannot verify."
        ),
    }
