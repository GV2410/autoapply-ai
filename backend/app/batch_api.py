"""Local-first batch automation API and optional Google Workspace actions.

Job sourcing happens in the existing permitted discovery connectors. This router
only processes jobs already stored in the AutoApply workspace. It never scrapes
LinkedIn and never submits an employer application.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from hashlib import sha256
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .database import get_db
from .models import (
    Application, ApplicationPreparation, Candidate, CandidateSkill, CandidateStory,
    Job, ResumeVersion,
)
from .schemas import (
    BatchReviewIn, BatchCommitIn, GoogleDocImportIn, GoogleSheetsSyncIn,
)
from .text_utils import clean_job_text


router = APIRouter()


def _himalayas_expired(job: Job) -> bool:
    if job.source != "Himalayas" or not job.application_deadline:
        return False
    try:
        expiry = datetime.fromisoformat(str(job.application_deadline).replace("Z", "+00:00"))
        if expiry.tzinfo is not None:
            expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)
        return expiry <= datetime.utcnow()
    except (TypeError, ValueError, OverflowError):
        return False


def _job_payload(job: Job) -> dict:
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "description": clean_job_text(job.description or ""),
        "url": job.url,
        "source": job.source,
        "source_url": job.source_url,
        "seniority": job.seniority,
        "posted_at": job.posted_at,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_currency": job.salary_currency,
        "salary_period": job.salary_period,
    }


def _get_or_create_preparation(application: Application, db: Session) -> ApplicationPreparation:
    record = db.query(ApplicationPreparation).filter(
        ApplicationPreparation.application_id == application.id
    ).first()
    if not record:
        record = ApplicationPreparation(
            application_id=application.id,
            cover_letter_draft="",
            resume_suggestions=[],
            application_answers=[],
            skills_without_resume_evidence=[],
            review_flags={},
        )
        db.add(record)
        db.flush()
    return record


def _create_resume_version(
    *,
    application: Application,
    candidate: Candidate,
    job: Job,
    result: dict,
    db: Session,
) -> tuple[ResumeVersion | None, str]:
    if not (candidate.resume_text or "").strip():
        return None, "Upload or import a readable resume before creating a tailored version."

    source_hash = sha256(candidate.resume_text.encode("utf-8")).hexdigest()
    ai_draft = result.get("ai_tailoring")
    if isinstance(ai_draft, dict) and ai_draft.get("sections"):
        method = "openai_draft"
        sections = ai_draft["sections"]
        summary = str(ai_draft.get("summary") or "")[:4000]
        notes = {
            "method": method,
            "missing_keywords": ai_draft.get("missing_keywords") or [],
            "grounding_notice": ai_draft.get("grounding_notice") or
                "AI-generated draft. Verify every sentence against the original CV before use.",
            "source_resume_preserved": True,
        }
    else:
        from .resume_tailoring import build_tailored_resume
        preparation = _get_or_create_preparation(application, db)
        tailored = build_tailored_resume(candidate, job, preparation.resume_suggestions or [])
        method = "fact_based"
        sections = tailored.get("sections") or []
        summary = str(tailored.get("summary") or "")[:4000]
        notes = dict(tailored.get("tailoring_notes") or {})
        notes["method"] = method

    all_versions = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.application_id == application.id)
        .order_by(ResumeVersion.version_number.desc())
        .all()
    )
    for previous in all_versions:
        if (
            previous.source_resume_hash == source_hash
            and (previous.tailoring_notes or {}).get("method") == method
        ):
            return previous, "An equivalent version already exists for this source CV; reused it."

    header = {
        "full_name": (candidate.full_name or "").strip(),
        "email": (candidate.email or "").strip(),
        "phone": (candidate.phone or "").strip(),
        "location": (candidate.location or "").strip(),
        "linkedin_url": (candidate.linkedin_url or "").strip(),
        "github_url": (candidate.github_url or "").strip(),
        "portfolio_url": (candidate.portfolio_url or "").strip(),
    }
    version = ResumeVersion(
        application_id=application.id,
        version_number=(all_versions[0].version_number + 1) if all_versions else 1,
        role_title=job.title or "",
        company=job.company or "",
        header=header,
        summary=summary,
        sections=sections,
        tailoring_notes=notes,
        source_resume_hash=source_hash,
    )
    db.add(version)
    db.flush()
    return version, "Created a separate application-specific draft. Review every section before use."


def _resume_as_text(version: ResumeVersion) -> str:
    lines = [
        str((version.header or {}).get("full_name") or ""),
        str((version.header or {}).get("email") or ""),
        str((version.header or {}).get("phone") or ""),
        str((version.header or {}).get("location") or ""),
        "",
        str(version.summary or ""),
    ]
    for section in version.sections or []:
        if not section.get("included", True):
            continue
        lines.append("")
        lines.append(str(section.get("heading") or ""))
        lines.extend(str(value) for value in section.get("paragraphs") or [])
    return "\n".join(lines).strip()


@router.post("/api/jobs/{job_id}/quick-prep")
def quick_prep_job(job_id: int, db: Session = Depends(get_db)):
    """Save a job, create local drafts and tailor a resume in one idempotent action."""
    from .application_preparation import build_application_materials

    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found.")
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before using Quick Prep.")

    try:
        application = db.query(Application).filter(Application.job_id == job_id).first()
        created_application = False
        if not application:
            application = Application(job_id=job_id, status="Saved", notes="")
            db.add(application)
            db.flush()
            created_application = True

        preparation = _get_or_create_preparation(application, db)
        preparation_created = False
        if not (preparation.cover_letter_draft or "").strip() or not preparation.application_answers:
            stories = db.query(CandidateStory).filter(
                CandidateStory.candidate_id == candidate.id
            ).order_by(CandidateStory.created_at.desc()).all()
            candidate_skill_entries = [
                {"name": item.name, "aliases": item.aliases or [], "proficiency": item.proficiency}
                for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
            ]
            materials = build_application_materials(
                candidate, job, stories, candidate_skill_entries=candidate_skill_entries
            )
            if not (preparation.cover_letter_draft or "").strip():
                preparation.cover_letter_draft = materials["cover_letter_draft"]
            if not preparation.application_answers:
                preparation.application_answers = materials["application_answers"]
            if not preparation.resume_suggestions:
                preparation.resume_suggestions = materials["resume_suggestions"]
            if not preparation.skills_without_resume_evidence:
                preparation.skills_without_resume_evidence = materials["skills_without_resume_evidence"]
            preparation.writing_method = preparation.writing_method or "fact_based"
            preparation.generated_at = preparation.generated_at or datetime.utcnow()
            preparation_created = True

        resume_version = None
        resume_notice = "Upload a selectable-text resume to create a tailored resume version. Your application drafts are ready."
        if (candidate.resume_text or "").strip():
            latest = (
                db.query(ResumeVersion)
                .filter(ResumeVersion.application_id == application.id)
                .order_by(ResumeVersion.version_number.desc())
                .first()
            )
            resume_version, resume_notice = _create_resume_version(
                application=application,
                candidate=candidate,
                job=job,
                result={},
                db=db,
            )

        db.commit()
        if resume_version:
            db.refresh(resume_version)
        db.refresh(application)
        db.refresh(preparation)
        return {
            "job_id": job.id,
            "application_id": application.id,
            "application_status": application.status,
            "created_application": created_application,
            "preparation_created": preparation_created,
            "preparation_ready": bool(preparation.cover_letter_draft and preparation.application_answers),
            "resume_version_id": resume_version.id if resume_version else None,
            "resume_version_created_or_reused": bool(resume_version),
            "resume_notice": resume_notice,
            "notice": (
                "Quick Prep completed. The role is saved, editable drafts are ready, and a separate resume version "
                "was created or reused where a readable CV was available. Review everything before applying."
            ),
            "external_services_used": [],
            "cost": "No external API calls or paid services were used.",
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, "Quick Prep could not complete. No employer was contacted; review the job and retry.") from exc


@router.get("/api/integrations/status")
def integration_status():
    from .openai_assistant import openai_status
    from .google_workspace_sync import google_workspace_status
    from .ollama_writer import local_writer_status

    local_writer = local_writer_status()
    openai = openai_status()
    google = google_workspace_status()
    return {
        "local_batch_review": {
            "enabled": True,
            "cost": "free_local",
            "detail": "Review saved jobs using your profile, the shared skill catalogue, explainable matching and eligibility rules.",
        },
        "local_resume_export": {
            "enabled": True,
            "cost": "free_local",
            "formats": ["DOCX", "PDF"],
            "detail": "Generate tailored resume files locally. The original resume is preserved.",
        },
        "local_tracker_csv": {
            "enabled": True,
            "cost": "free_local",
            "detail": "Download a spreadsheet-safe CSV tracker without Google Sheets.",
        },
        "local_ollama": {
            **local_writer,
            "cost": "free_local",
            "detail": local_writer.get("detail") or "Optional local rewriting. No cloud API fee.",
        },
        "openai": {
            **openai,
            "cost": "paid_metered_api",
            "free_alternative": "local_ollama",
        },
        "google_workspace": {
            **google,
            "cost": "user_account_and_oauth",
            "free_alternative": "local_resume_export_and_tracker_csv",
        },
        "linkedin_scraping": {
            "enabled": False,
            "cost": "not_available",
            "detail": "The ZIP's Apify LinkedIn scraper is intentionally excluded. Use native LinkedIn search or an officially authorised integration.",
        },
        "application_submission": {
            "enabled": False,
            "detail": "The workflow never submits employer applications. Candidates review and submit themselves.",
        },
    }

@router.get("/api/pipeline/batch-runs")
def list_batch_runs():
    from .batch_pipeline import list_batch_runs as get_runs
    return get_runs()


@router.get("/api/pipeline/batch-runs/{run_id}")
def get_batch_run_detail(run_id: str):
    from .batch_pipeline import get_batch_run
    record = get_batch_run(run_id)
    if not record:
        raise HTTPException(404, "Batch run not found. In-memory history is cleared when the backend restarts.")
    return record


@router.post("/api/pipeline/batch-review")
def run_batch_review(payload: BatchReviewIn, db: Session = Depends(get_db)):
    from .batch_pipeline import run_batch_review as execute_review
    from .openai_assistant import openai_enabled

    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before running a batch review.")

    external_ai = payload.use_ai_relevance or payload.use_ai_tailoring
    if external_ai:
        if not payload.confirm_external_ai_processing:
            raise HTTPException(400, "Confirm external AI processing before sharing resume/job text with OpenAI.")
        if not openai_enabled():
            raise HTTPException(400, "OpenAI is disabled or missing an API key. Use local-only review or configure it first.")
        if not (candidate.resume_text or "").strip():
            raise HTTPException(400, "Upload a readable resume before using external AI options.")

    if payload.job_ids:
        found = db.query(Job).filter(Job.id.in_(payload.job_ids)).all()
        found_by_id = {job.id: job for job in found}
        missing = [job_id for job_id in payload.job_ids if job_id not in found_by_id]
        if missing:
            raise HTTPException(404, "Some selected jobs no longer exist: " + ", ".join(map(str, missing)))
        selected = [found_by_id[job_id] for job_id in payload.job_ids]
    else:
        selected = db.query(Job).order_by(Job.created_at.desc()).all()
        selected = [job for job in selected if not _himalayas_expired(job)]
        if payload.only_untracked:
            tracked = {row[0] for row in db.query(Application.job_id).all()}
            selected = [job for job in selected if job.id not in tracked]
        selected = selected[:payload.max_items]

    selected = [job for job in selected if not _himalayas_expired(job)]

    if not selected:
        raise HTTPException(400, "No active jobs matched this selection. Discover or import current jobs first.")

    candidate_skill_entries = [
        {
            "name": item.name,
            "aliases": item.aliases or [],
            "proficiency": item.proficiency,
            "evidence_type": item.evidence_type,
            "evidence_note": item.evidence_note or "",
        }
        for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
    ]
    record = execute_review(
        jobs=selected,
        candidate=candidate,
        candidate_skill_entries=candidate_skill_entries,
        batch_size=payload.batch_size,
        use_ai_relevance=payload.use_ai_relevance,
        use_ai_tailoring=payload.use_ai_tailoring,
    )
    record["selected_source"] = "local_workspace"
    record["notice"] = (
        "Review only: no applications were created and no employer was contacted. "
        "Select individual jobs before saving anything to your pipeline."
    )
    record["external_ai_notice"] = (
        "Resume and selected job descriptions were sent to OpenAI for the requested AI steps."
        if external_ai else
        "Local-only mode: no candidate/job content was sent to an external AI provider."
    )
    return record


@router.post("/api/pipeline/batch-commit")
def commit_batch_review(payload: BatchCommitIn, db: Session = Depends(get_db)):
    from .batch_pipeline import get_batch_run
    from .application_preparation import build_application_materials
    from .google_workspace_sync import google_workspace_enabled, create_google_doc_with_content

    record = get_batch_run(payload.run_id)
    if not record or record.get("status") != "completed":
        raise HTTPException(404, "Completed batch run not found. Run the review again.")

    results_by_id = {
        int(item.get("job_id") or 0): item
        for item in record.get("results", [])
    }
    allowed_decisions = {"prioritise", "consider", "review"}
    if any(
        job_id not in results_by_id
        or results_by_id[job_id].get("decision") not in allowed_decisions
        for job_id in payload.job_ids
    ):
        raise HTTPException(400, "Skipped or unreviewable jobs cannot be saved to the pipeline.")

    if payload.export_google_docs and not google_workspace_enabled():
        raise HTTPException(400, "Google Docs export is not configured. Disable export or configure Google Workspace.")

    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Candidate profile not found.")
    stories = db.query(CandidateStory).filter(
        CandidateStory.candidate_id == candidate.id
    ).order_by(CandidateStory.created_at.desc()).all()

    committed = []
    docs_to_create = []
    for job_id in payload.job_ids:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            continue
        result = results_by_id[job_id]
        application = db.query(Application).filter(Application.job_id == job_id).first()
        created_application = False
        if not application:
            application = Application(job_id=job_id, status="Saved", notes="")
            db.add(application)
            db.flush()
            created_application = True

        preparation_state = "not_requested"
        if payload.create_preparation_drafts:
            preparation = _get_or_create_preparation(application, db)
            if not (preparation.cover_letter_draft or "").strip():
                candidate_skill_entries = [
                    {"name": item.name, "aliases": item.aliases or [], "proficiency": item.proficiency}
                    for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
                ]
                material = build_application_materials(
                    candidate, job, stories, candidate_skill_entries=candidate_skill_entries
                )
                preparation.cover_letter_draft = material["cover_letter_draft"]
                preparation.resume_suggestions = material.get("resume_suggestions", [])
                preparation.application_answers = material.get("application_answers", [])
                preparation.skills_without_resume_evidence = material.get("skills_without_resume_evidence", [])
                preparation.writing_method = "fact_based"
                preparation.generated_at = datetime.utcnow()
                preparation_state = "created"
            else:
                preparation_state = "existing drafts preserved"

        version_id = None
        version_message = "Resume version not requested."
        existing_doc_url = ""
        if payload.create_resume_versions:
            version, version_message = _create_resume_version(
                application=application,
                candidate=candidate,
                job=job,
                result=result,
                db=db,
            )
            if version:
                version_id = version.id
                existing_doc_url = str((version.tailoring_notes or {}).get("google_doc_url") or "")
                if payload.export_google_docs and not existing_doc_url:
                    entry = {"job_id": job_id}
                    docs_to_create.append((entry, version, job.title or "AutoApply resume", job.company or "Application"))

        committed.append({
            "job_id": job_id,
            "title": job.title,
            "company": job.company,
            "application_id": application.id,
            "created_application": created_application,
            "application_status": application.status,
            "preparation": preparation_state,
            "resume_version_id": version_id,
            "resume_notice": version_message,
            "google_doc_url": existing_doc_url,
            "decision": result.get("decision"),
            "score": result.get("score"),
        })

    db.commit()

    for entry, version, role_title, company in docs_to_create:
        try:
            doc = create_google_doc_with_content(
                f"AutoApply CV — {company} — {role_title}",
                _resume_as_text(version),
            )
            notes = dict(version.tailoring_notes or {})
            notes["google_doc_url"] = doc["document_url"]
            notes["google_doc_id"] = doc["document_id"]
            version.tailoring_notes = notes
            row = next((item for item in committed if item["job_id"] == entry["job_id"]), None)
            if row:
                row["google_doc_url"] = doc["document_url"]
        except Exception as exc:
            row = next((item for item in committed if item["job_id"] == entry["job_id"]), None)
            if row:
                row["google_doc_error"] = str(exc)[:400]
    if docs_to_create:
        db.commit()

    return {
        "run_id": payload.run_id,
        "committed": len(committed),
        "results": committed,
        "notice": (
            "Selected jobs were added to or reused in the pipeline. Existing application statuses were "
            "preserved. Nothing was submitted to an employer."
        ),
    }


@router.post("/api/integrations/google-docs/import-resume")
def import_resume_from_google_docs(payload: GoogleDocImportIn, db: Session = Depends(get_db)):
    from .google_workspace_sync import (
        GoogleWorkspaceConfigurationError, GoogleWorkspaceError,
        fetch_google_doc_text, google_workspace_enabled,
    )
    if not google_workspace_enabled():
        raise HTTPException(400, "Google Workspace is disabled or no access token is configured.")

    candidate = db.query(Candidate).first()
    if candidate and (candidate.resume_text or "").strip() and not payload.confirm_replace_existing_resume:
        raise HTTPException(
            409,
            "A resume is already saved. Confirm replacement before importing Google Doc text.",
        )
    try:
        document = fetch_google_doc_text(payload.document_id_or_url)
    except (GoogleWorkspaceConfigurationError, GoogleWorkspaceError) as exc:
        raise HTTPException(400, str(exc)) from exc

    if not candidate:
        candidate = Candidate()
        db.add(candidate)
    candidate.resume_text = document["text"][:50000]
    db.commit()
    return {
        "imported": True,
        "document_title": document["title"],
        "document_url": document["document_url"],
        "characters": len(candidate.resume_text),
        "notice": "Google Doc text was copied into the local profile. The original Google Doc was not modified.",
    }


@router.post("/api/integrations/google-sheets/sync")
def sync_selected_jobs_to_google_sheets(payload: GoogleSheetsSyncIn, db: Session = Depends(get_db)):
    from .google_workspace_sync import (
        GoogleWorkspaceConfigurationError, GoogleWorkspaceError,
        append_rows_to_google_sheet, google_workspace_enabled, job_to_tracker_row,
    )
    from .batch_pipeline import get_batch_run

    if not google_workspace_enabled():
        raise HTTPException(400, "Google Workspace is disabled or no access token is configured.")
    jobs = db.query(Job).filter(Job.id.in_(payload.job_ids)).all()
    by_id = {job.id: job for job in jobs}
    missing = [job_id for job_id in payload.job_ids if job_id not in by_id]
    if missing:
        raise HTTPException(404, "Some selected jobs no longer exist: " + ", ".join(map(str, missing)))

    run_results = {}
    if payload.run_id:
        run = get_batch_run(payload.run_id)
        if not run:
            raise HTTPException(404, "Batch run not found or expired after backend restart.")
        run_results = {int(item.get("job_id") or 0): item for item in run.get("results", [])}

    rows = []
    for job_id in payload.job_ids:
        job = by_id[job_id]
        item = run_results.get(job_id) or {}
        app_record = db.query(Application).filter(Application.job_id == job_id).first()
        version = None
        if app_record:
            version = (
                db.query(ResumeVersion)
                .filter(ResumeVersion.application_id == app_record.id)
                .order_by(ResumeVersion.version_number.desc())
                .first()
            )
        resume_url = str((version.tailoring_notes or {}).get("google_doc_url") or "") if version else ""
        ai = item.get("ai_relevance") or {}
        rows.append(job_to_tracker_row(
            _job_payload(job),
            resume_url=resume_url,
            ai_verdict=("TRUE" if ai.get("verdict") else "FALSE") if item.get("ai_relevance") else "",
            ai_reason=str(ai.get("reason") or "")[:500],
        ))

    try:
        result = append_rows_to_google_sheet(
            rows,
            spreadsheet_id_or_url=payload.spreadsheet_id_or_url or None,
            sheet_range=payload.sheet_range,
        )
    except (GoogleWorkspaceConfigurationError, GoogleWorkspaceError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "synced": result["updated_rows"],
        "spreadsheet_url": result["spreadsheet_url"],
        "updated_range": result["updated_range"],
        "notice": "Selected rows were appended using RAW values; job text is not interpreted as spreadsheet formulas.",
    }


@router.get("/api/jobs/export-tracker.csv")
def export_job_tracker_csv(db: Session = Depends(get_db)):
    from .google_workspace_sync import build_tracker_csv, job_to_tracker_row

    jobs = db.query(Job).order_by(Job.created_at.desc()).limit(500).all()
    rows = [job_to_tracker_row(_job_payload(job)) for job in jobs]
    safe_rows = [
        [
            "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
            for value in row
        ]
        for row in rows
    ]
    return Response(
        content=build_tracker_csv(safe_rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="autoapply-jobs-tracker.csv"'},
    )
