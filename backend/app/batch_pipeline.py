"""Local-first batch review and optional AI augmentation.

The default path uses AutoApply's deterministic match score and explicit
eligibility checks. Batch runs operate only on jobs already saved in the local
workspace; they never scrape LinkedIn or submit applications.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .eligibility import evaluate_eligibility
from .matching import score_job

_BATCH_RUNS: dict[str, dict[str, Any]] = {}
_MAX_HISTORY = 20


def chunk_items(items: list[Any], batch_size: int = 5) -> list[list[Any]]:
    size = max(1, min(int(batch_size), 5))
    return [items[index:index + size] for index in range(0, len(items), size)]


def get_batch_run(run_id: str) -> dict[str, Any] | None:
    return _BATCH_RUNS.get(run_id)


def list_batch_runs() -> list[dict[str, Any]]:
    return [
        {
            "run_id": item["run_id"],
            "status": item["status"],
            "created_at": item["created_at"],
            "total": item["total"],
            "processed": item["processed"],
            "prioritise": item["prioritise"],
            "consider": item["consider"],
            "skip": item["skip"],
            "errors": item["errors"],
            "options": item["options"],
        }
        for item in sorted(_BATCH_RUNS.values(), key=lambda value: value["created_at"], reverse=True)[:_MAX_HISTORY]
    ]


def _candidate_value(candidate: Any, key: str, default: Any = "") -> Any:
    if isinstance(candidate, dict):
        return candidate.get(key, default)
    return getattr(candidate, key, default)


def _job_value(job: Any, key: str, default: Any = "") -> Any:
    if isinstance(job, dict):
        return job.get(key, default)
    return getattr(job, key, default)


def _decision(score: dict[str, Any], eligibility: dict[str, Any]) -> tuple[str, str]:
    if eligibility.get("overall_status") == "potentially_ineligible":
        return "skip", "A recorded candidate fact appears to conflict with an explicit job criterion."
    dimensions = int(score.get("dimensions_scored") or 0)
    value = int(score.get("score") or 0)
    if dimensions == 0:
        return "review", "There is not enough candidate/job information for a useful compatibility score."
    if value >= 70:
        return "prioritise", "Strong heuristic alignment. Review the original listing and all eligibility requirements."
    if value >= 45:
        return "consider", "Some alignment is present. Review missing skills and any unconfirmed requirements."
    return "skip", "The current profile shows limited overlap. Revisit this if the profile or job description is incomplete."


def run_batch_review(
    *,
    jobs: list[Any],
    candidate: Any,
    batch_size: int = 5,
    use_ai_relevance: bool = False,
    use_ai_tailoring: bool = False,
    relevance_fn=None,
    tailor_fn=None,
    candidate_skill_entries: list[dict] | None = None,
) -> dict[str, Any]:
    from .openai_assistant import check_job_relevance, tailor_resume_with_openai

    if use_ai_relevance or use_ai_tailoring:
        if relevance_fn is None:
            relevance_fn = check_job_relevance
        if tailor_fn is None:
            tailor_fn = tailor_resume_with_openai

    run_id = uuid4().hex[:12]
    record: dict[str, Any] = {
        "run_id": run_id,
        "status": "running",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
        "total": len(jobs),
        "batch_size": min(max(1, int(batch_size)), 5),
        "processed": 0,
        "prioritise": 0,
        "consider": 0,
        "review": 0,
        "skip": 0,
        "errors": 0,
        "options": {
            "use_ai_relevance": bool(use_ai_relevance),
            "use_ai_tailoring": bool(use_ai_tailoring),
        },
        "results": [],
    }
    _BATCH_RUNS[run_id] = record
    while len(_BATCH_RUNS) > _MAX_HISTORY:
        oldest = min(_BATCH_RUNS, key=lambda key: _BATCH_RUNS[key]["created_at"])
        _BATCH_RUNS.pop(oldest, None)

    resume_text = str(_candidate_value(candidate, "resume_text", "") or "")
    for batch_number, batch in enumerate(chunk_items(jobs, record["batch_size"]), start=1):
        for job in batch:
            item: dict[str, Any] = {
                "batch": batch_number,
                "job_id": int(_job_value(job, "id", 0) or 0),
                "title": str(_job_value(job, "title", "")),
                "company": str(_job_value(job, "company", "")),
                "location": str(_job_value(job, "location", "")),
                "job_url": str(_job_value(job, "url", "")),
                "source": str(_job_value(job, "source", "")),
                "decision": "review",
                "decision_reason": "",
                "score": None,
                "dimensions_scored": 0,
                "matched_skills": [],
                "missing_skills": [],
                "developing_skills": [],
                "custom_skills": [],
                "eligibility": {},
                "ai_relevance": None,
                "ai_tailoring": None,
                "error": None,
            }
            try:
                match = score_job(
                    resume_text,
                    str(_job_value(job, "description", "") or ""),
                    candidate_skills=str(_candidate_value(candidate, "skills", "") or ""),
                    candidate_roles=str(_candidate_value(candidate, "target_roles", "") or ""),
                    candidate_education=str(_candidate_value(candidate, "education", "") or ""),
                    candidate_location=str(_candidate_value(candidate, "location", "") or ""),
                    job_title=item["title"],
                    job_location=item["location"],
                    candidate_skill_entries=candidate_skill_entries,
                )
                eligibility = evaluate_eligibility(candidate, job)
                decision, reason = _decision(match, eligibility)
                item.update({
                    "score": match.get("score"),
                    "dimensions_scored": match.get("dimensions_scored", 0),
                    "matched_skills": match.get("matched_skills", []),
                    "missing_skills": match.get("missing_skills", []),
                    "developing_skills": match.get("developing_skills", []),
                    "custom_skills": match.get("custom_skills", []),
                    "eligibility": eligibility,
                    "decision": decision,
                    "decision_reason": reason,
                })

                if use_ai_relevance:
                    ai = relevance_fn(
                        resume_text=resume_text,
                        job_description=str(_job_value(job, "description", "") or ""),
                        job_title=item["title"],
                        company=item["company"],
                        candidate_location=str(_candidate_value(candidate, "location", "") or ""),
                    )
                    item["ai_relevance"] = ai
                    if not ai.get("verdict") and decision == "prioritise":
                        item["decision"] = "consider"
                        item["decision_reason"] += " AI gave a lower-confidence fit signal; human review is recommended."

                if use_ai_tailoring and item["decision"] in {"prioritise", "consider", "review"}:
                    tailored = tailor_fn(
                        resume_text=resume_text,
                        job_description=str(_job_value(job, "description", "") or ""),
                        job_title=item["title"],
                        company=item["company"],
                    )
                    item["ai_tailoring"] = tailored

            except Exception as exc:
                item["error"] = str(exc)[:500]
                record["errors"] += 1
                if item["decision"] == "review":
                    item["decision_reason"] = "The item needs manual review because one of its checks failed."

            record["processed"] += 1
            record["results"].append(item)
            record[item["decision"]] = record.get(item["decision"], 0) + 1

    record["status"] = "completed"
    record["completed_at"] = datetime.now(timezone.utc).isoformat()
    return record
