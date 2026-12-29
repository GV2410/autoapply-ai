from pathlib import Path
import importlib.util
import os
from ipaddress import ip_address
from uuid import uuid4
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import io
import fitz
from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from .database import Base, engine, get_db, init_db
from .models import Candidate, CandidateSkill, CandidateStory, Job, Application, ApplicationPreparation, ResumeVersion, DemoSubmission
from .schemas import CandidateIn, CandidateSkillIn, CandidateStoryIn, JobIn, ApplicationIn, ApplicationUpdate, JobAnalysisIn, PreparationUpdate, PreparationGenerateIn, HumanizePreparationIn, IndiaAggregatedDiscoveryIn, ResumeVersionUpdate, DemoSubmissionIn
from .matching import score_job
from .eligibility import evaluate_eligibility
from .job_intelligence import analyse_job_description
from .text_utils import clean_job_text

init_db()
app = FastAPI(title="AutoApply AI", version="0.16.0")

class FreehireDiscoveryIn(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    city: str = Field(default="", max_length=80)
    category: str = Field(default="", max_length=100)
    seniority: str = Field(default="intern,junior", max_length=80)
    employment_type: str = Field(default="full_time,internship", max_length=80)
    work_mode: str = Field(default="", max_length=20)
    posted_within_days: int | None = Field(default=30, ge=1, le=365)
    open_within_days: int | None = Field(default=30, ge=1, le=365)
    experience_years_max: int | None = Field(default=1, ge=0, le=20)
    include_unspecified_seniority: bool = True
    include_unspecified_experience: bool = True
    source_type: str = Field(default="", max_length=30)
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=9900)


class GoogleJobsDiscoveryIn(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    location: str = Field(default="India", max_length=120)
    limit: int = Field(default=20, ge=1, le=50)


class JobDiscoveryIn(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    location: str = Field(default="India", max_length=120)
    sites: list[str] = Field(min_length=1, max_length=5)
    results_wanted: int = Field(default=10, ge=1, le=25)
    hours_old: int = Field(default=72, ge=1, le=720)

class CompanyBoardDiscoveryIn(BaseModel):
    career_url: str = Field(min_length=12, max_length=500)
    query: str = Field(default="", max_length=120)
    limit: int = Field(default=30, ge=1, le=100)
STATIC = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/", response_class=HTMLResponse)
def home():
    return (STATIC / "index.html").read_text(encoding="utf-8")

@app.get("/test-application", response_class=HTMLResponse)
def test_application_form():
    """Serve a local-only mock form for testing the Chrome extension safely."""
    return (STATIC / "test-application.html").read_text(encoding="utf-8")

@app.get("/api/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    """Return exact workspace counters without relying on the 500-row jobs list."""
    now = datetime.utcnow()
    visible_jobs = [
        job for job in db.query(Job).all()
        if not _himalayas_listing_expired(job, now)
    ]
    applications = db.query(Application).all()
    candidate = db.query(Candidate).first()

    status_counts = {
        "Saved": 0,
        "Applied": 0,
        "Assessment": 0,
        "Interview": 0,
        "Offer": 0,
        "Rejected": 0,
        "Withdrawn": 0,
    }
    for application in applications:
        status_counts[application.status] = status_counts.get(application.status, 0) + 1

    profile_fields = [
        "full_name", "email", "location", "target_roles", "skills",
        "education", "graduation_year", "degree_level", "discipline",
    ]
    completed = sum(
        1 for field in profile_fields
        if candidate and str(getattr(candidate, field, "") or "").strip()
    )
    tracked_job_ids = sorted({application.job_id for application in applications})

    return {
        "jobs_in_workspace": len(visible_jobs),
        "saved_opportunities": status_counts.get("Saved", 0),
        "active_applications": sum(
            status_counts.get(status, 0)
            for status in ("Applied", "Assessment", "Interview", "Offer")
        ),
        "total_pipeline_entries": len(applications),
        "pipeline_status_counts": status_counts,
        "tracked_job_ids": tracked_job_ids,
        "profile_completeness": {
            "completed": completed,
            "total": len(profile_fields),
            "percentage": round(completed / len(profile_fields) * 100),
            "resume_uploaded": bool(candidate and (candidate.resume_text or "").strip()),
        },
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "AutoApply AI", "version": "0.16.0"}

@app.get("/api/candidate")
def get_candidate(db: Session = Depends(get_db)):
    return db.query(Candidate).first()

@app.put("/api/candidate")
def save_candidate(payload: CandidateIn, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        candidate = Candidate()
        db.add(candidate)
    for key, value in payload.model_dump().items():
        setattr(candidate, key, value)
    db.commit()
    db.refresh(candidate)
    return candidate

def _candidate_skill_payload(item: CandidateSkill) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "aliases": item.aliases or [],
        "category": item.category,
        "proficiency": item.proficiency,
        "evidence_type": item.evidence_type,
        "evidence_note": item.evidence_note or "",
        "created_at": item.created_at.isoformat() if item.created_at else "",
        "updated_at": item.updated_at.isoformat() if item.updated_at else "",
    }


def _validate_candidate_skill_terms(
    *,
    candidate_id: int,
    payload: CandidateSkillIn,
    db: Session,
    exclude_id: int | None = None,
) -> None:
    from .skill_catalog import is_known_skill_phrase

    submitted = [payload.name, *payload.aliases]
    clean_terms = []
    for value in submitted:
        term = " ".join(str(value).split())
        if not term:
            continue
        if len(term) > 80:
            raise HTTPException(422, "Skill names and aliases must be 80 characters or fewer.")
        if is_known_skill_phrase(term):
            raise HTTPException(
                409,
                f"'{term}' is already covered by AutoApply's built-in skill catalogue. Use the existing Skills field instead.",
            )
        clean_terms.append(term.casefold())

    if len(clean_terms) != len(set(clean_terms)):
        raise HTTPException(422, "A skill name and its aliases must be unique.")

    existing_query = db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate_id)
    if exclude_id is not None:
        existing_query = existing_query.filter(CandidateSkill.id != exclude_id)
    for existing in existing_query.all():
        existing_terms = {
            str(existing.name or "").strip().casefold(),
            *[str(alias).strip().casefold() for alias in (existing.aliases or [])],
        }
        overlap = existing_terms.intersection(clean_terms)
        if overlap:
            duplicate = sorted(overlap)[0]
            raise HTTPException(409, f"'{duplicate}' is already used by another skill in your profile.")


@app.get("/api/candidate/skills")
def list_candidate_skills(db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        return []
    items = db.query(CandidateSkill).filter(
        CandidateSkill.candidate_id == candidate.id
    ).order_by(CandidateSkill.name.asc()).all()
    return [_candidate_skill_payload(item) for item in items]


@app.post("/api/candidate/skills")
def create_candidate_skill(payload: CandidateSkillIn, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before adding custom skills.")
    _validate_candidate_skill_terms(candidate_id=candidate.id, payload=payload, db=db)
    item = CandidateSkill(
        candidate_id=candidate.id,
        **payload.model_dump(),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return _candidate_skill_payload(item)


@app.put("/api/candidate/skills/{skill_id}")
def update_candidate_skill(
    skill_id: int,
    payload: CandidateSkillIn,
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(404, "Candidate profile not found.")
    item = db.query(CandidateSkill).filter(
        CandidateSkill.id == skill_id,
        CandidateSkill.candidate_id == candidate.id,
    ).first()
    if not item:
        raise HTTPException(404, "Custom skill not found.")
    _validate_candidate_skill_terms(
        candidate_id=candidate.id,
        payload=payload,
        db=db,
        exclude_id=item.id,
    )
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return _candidate_skill_payload(item)


@app.delete("/api/candidate/skills/{skill_id}")
def delete_candidate_skill(skill_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(404, "Candidate profile not found.")
    item = db.query(CandidateSkill).filter(
        CandidateSkill.id == skill_id,
        CandidateSkill.candidate_id == candidate.id,
    ).first()
    if not item:
        raise HTTPException(404, "Custom skill not found.")
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": skill_id}


@app.get("/api/candidate/stories")
def list_candidate_stories(db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        return []
    items = db.query(CandidateStory).filter(
        CandidateStory.candidate_id == candidate.id
    ).order_by(CandidateStory.created_at.desc()).all()
    return [
        {
            "id": item.id,
            "category": item.category,
            "title": item.title,
            "situation": item.situation,
            "actions": item.actions,
            "result": item.result,
            "learning": item.learning,
            "skills": item.skills or [],
            "created_at": item.created_at.isoformat() if item.created_at else "",
        }
        for item in items
    ]


@app.post("/api/candidate/stories")
def create_candidate_story(payload: CandidateStoryIn, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before adding experience stories.")
    story = CandidateStory(candidate_id=candidate.id, **payload.model_dump())
    db.add(story)
    db.commit()
    db.refresh(story)
    return {
        "id": story.id,
        "category": story.category,
        "title": story.title,
        "situation": story.situation,
        "actions": story.actions,
        "result": story.result,
        "learning": story.learning,
        "skills": story.skills or [],
        "created_at": story.created_at.isoformat() if story.created_at else "",
    }


@app.delete("/api/candidate/stories/{story_id}")
def delete_candidate_story(story_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(404, "Candidate profile not found.")
    story = db.query(CandidateStory).filter(
        CandidateStory.id == story_id,
        CandidateStory.candidate_id == candidate.id,
    ).first()
    if not story:
        raise HTTPException(404, "Experience story not found.")
    db.delete(story)
    db.commit()
    return {"deleted": True, "id": story_id}


@app.get("/api/extension/profile")
def get_extension_profile(db: Session = Depends(get_db)):
    """Return only the profile fields needed for user-triggered browser autofill."""
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(404, "Save your candidate profile in AutoApply AI first.")
    return {
        "profile": {
            "full_name": candidate.full_name,
            "email": candidate.email,
            "phone": candidate.phone,
            "location": candidate.location,
            "skills": candidate.skills,
            "education": candidate.education,
            "graduation_year": candidate.graduation_year,
            "linkedin_url": candidate.linkedin_url,
            "github_url": candidate.github_url,
            "portfolio_url": candidate.portfolio_url,
        },
        "notice": "Local profile data is provided only after the user opens the extension. Review each field before applying. No form is submitted.",
    }

@app.post("/api/resume")
async def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "MVP supports PDF resumes only.")
    raw = await file.read()
    if len(raw) > int(os.getenv("MAX_UPLOAD_MB", "5")) * 1024 * 1024:
        raise HTTPException(413, "Resume exceeds upload limit.")
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
        text = "\n".join(page.get_text() for page in doc).strip()
    except Exception:
        raise HTTPException(400, "Could not read this PDF.")
    if not text:
        raise HTTPException(400, "No selectable text found. Scanned PDFs are not supported yet.")
    candidate = db.query(Candidate).first()
    if not candidate:
        candidate = Candidate()
        db.add(candidate)
    candidate.resume_text = text
    db.commit()
    return {"filename": file.filename, "characters_extracted": len(text), "preview": text[:1200]}

@app.post("/api/jobs")
def create_job(payload: JobIn, db: Session = Depends(get_db)):
    existing = None
    if payload.url:
        existing = db.query(Job).filter(Job.url == payload.url).first()
    if not existing:
        existing = db.query(Job).filter(
            Job.title == payload.title, Job.company == payload.company,
            Job.location == payload.location
        ).first()
    if existing:
        return {"id": existing.id, "duplicate": True, "message": "This job is already saved."}
    job = Job(**payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    return {"id": job.id, "duplicate": False, "title": job.title, "company": job.company}

@app.post("/api/jobs/import-csv")
async def import_jobs_csv(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Upload a .csv file.")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(413, "CSV exceeds the 2 MB upload limit.")
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
    except Exception:
        raise HTTPException(400, "Could not read CSV. Save it as UTF-8.")
    required = {"title", "company"}
    headers = {h.strip().lower() for h in (reader.fieldnames or [])}
    if not required.issubset(headers):
        raise HTTPException(400, "CSV must include title and company columns.")
    added, skipped = 0, 0
    for row in reader:
        normalized = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        title, company = normalized.get("title", ""), normalized.get("company", "")
        if not title or not company:
            skipped += 1
            continue
        url = normalized.get("url", "")
        duplicate = db.query(Job).filter(
            or_(Job.url == url, (Job.title == title) & (Job.company == company))
        ).first() if url else db.query(Job).filter(
            Job.title == title, Job.company == company,
            Job.location == (normalized.get("location") or "Not specified")
        ).first()
        if duplicate:
            skipped += 1
            continue
        db.add(Job(
            title=title, company=company,
            location=normalized.get("location") or "Not specified",
            description=normalized.get("description", ""),
            url=url, source=normalized.get("source") or "CSV import"
        ))
        added += 1
    db.commit()
    return {"added": added, "skipped": skipped, "message": "CSV import completed."}

@app.post("/api/jobs/discover/freehire")
def discover_freehire_listings(payload: FreehireDiscoveryIn, db: Session = Depends(get_db)):
    from .job_sources.freehire_provider import FreehireConfigurationError, search_freehire

    try:
        found, meta = search_freehire(
            query=payload.query,
            country_code=payload.country_code,
            city=payload.city,
            category=payload.category,
            seniority=payload.seniority,
            employment_type=payload.employment_type,
            work_mode=payload.work_mode,
            posted_within_days=payload.posted_within_days,
            open_within_days=payload.open_within_days,
            experience_years_max=payload.experience_years_max,
            include_unspecified_seniority=payload.include_unspecified_seniority,
            include_unspecified_experience=payload.include_unspecified_experience,
            source_type=payload.source_type,
            limit=payload.limit,
            offset=payload.offset,
        )
    except FreehireConfigurationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc

    added, skipped = 0, 0
    for item in found:
        duplicate = None
        if item.get("external_id"):
            duplicate = db.query(Job).filter(Job.external_id == item["external_id"]).first()
        if not duplicate and item.get("url"):
            duplicate = db.query(Job).filter(Job.url == item["url"]).first()
        if not duplicate:
            duplicate = db.query(Job).filter(
                Job.title == item["title"],
                Job.company == item["company"],
                Job.location == item["location"],
            ).first()
        if duplicate:
            skipped += 1
            continue
        db.add(Job(**item))
        added += 1

    db.commit()
    return {
        "provider": "Freehire",
        "country": payload.country_code.upper(),
        "city": payload.city or None,
        "found": len(found),
        "added": added,
        "skipped": skipped,
        "meta": meta,
        "page": {
            "limit": payload.limit,
            "offset": payload.offset,
            "total": meta.get("total"),
            "has_more": (
                payload.offset + payload.limit < meta.get("total", 0)
                if isinstance(meta.get("total"), int) else len(found) == payload.limit
            ),
        },
    }


def _store_provider_jobs(found: list[dict], db: Session) -> dict:
    """Persist normalised provider data, deduplicate and refresh last-seen metadata."""
    now = datetime.utcnow()
    allowed = set(Job.__table__.columns.keys())
    added = 0
    skipped = 0
    invalid = 0

    for raw in found:
        item = {key: value for key, value in raw.items() if key in allowed}
        title = str(item.get("title") or "").strip()
        company = str(item.get("company") or "").strip()
        url = str(item.get("url") or "").strip()
        if not title or not company or not url:
            invalid += 1
            continue

        external_id = str(item.get("external_id") or "").strip()
        source = str(item.get("source") or "").strip()
        existing = None
        if external_id:
            existing = db.query(Job).filter(
                Job.external_id == external_id,
                Job.source == source,
            ).first()
        if not existing:
            existing = db.query(Job).filter(Job.url == url).first()
        if not existing:
            existing = db.query(Job).filter(
                Job.title.ilike(title),
                Job.company.ilike(company),
                Job.location.ilike(str(item.get("location") or "Not specified")),
            ).first()

        if existing:
            existing.last_seen_at = now
            existing.source_checked_at = now
            skipped += 1
            continue

        item["last_seen_at"] = now
        item["source_checked_at"] = now
        db.add(Job(**item))
        added += 1

    db.commit()
    return {"added": added, "duplicates": skipped, "invalid": invalid}


@app.post("/api/jobs/discover/india")
def discover_india_jobs(payload: IndiaAggregatedDiscoveryIn, db: Session = Depends(get_db)):
    """Combine permitted India-focused providers; one provider failure never hides the others."""
    from .job_sources.adzuna_provider import adzuna_enabled, search_adzuna
    from .job_sources.freehire_provider import freehire_enabled, search_freehire
    from .job_sources.google_jobs_provider import google_jobs_enabled, search_google_jobs
    from .job_sources.himalayas_provider import search_himalayas

    query = payload.query.strip()
    city = payload.city.strip()
    limit = min(payload.limit, 20)
    offset = payload.offset
    providers: dict[str, dict] = {}
    tasks = {}

    if freehire_enabled():
        def run_freehire():
            return search_freehire(
                query=query,
                country_code=payload.country_code,
                city=city,
                category=payload.category,
                seniority=payload.seniority,
                employment_type=payload.employment_type,
                work_mode=payload.work_mode,
                posted_within_days=payload.posted_within_days,
                open_within_days=payload.posted_within_days,
                experience_years_max=payload.experience_years_max,
                include_unspecified_seniority=payload.include_unspecified_seniority,
                include_unspecified_experience=payload.include_unspecified_experience,
                limit=limit,
                offset=offset,
            )
        tasks["Freehire"] = run_freehire
    else:
        providers["Freehire"] = {
            "status": "not_configured",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "detail": "Enable FREEHIRE_PERSONAL_MODE=true for local personal/non-commercial use, or configure an API plan key.",
        }

    if adzuna_enabled():
        def run_adzuna():
            page = (offset // limit) + 1
            return search_adzuna(
                query=query,
                city=city,
                country_code=payload.country_code.lower(),
                page=page,
                limit=limit,
                max_days_old=payload.posted_within_days,
            )
        tasks["Adzuna"] = run_adzuna
    else:
        providers["Adzuna"] = {
            "status": "not_configured",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "detail": "Add ADZUNA_APP_ID and ADZUNA_APP_KEY to backend/.env to enable Adzuna India search.",
        }

    if payload.work_mode in {"", "remote"}:
        def run_himalayas():
            employment = []
            if "full_time" in payload.employment_type:
                employment.append("Full Time")
            if "internship" in payload.employment_type:
                employment.append("Intern")
            employment_types = ",".join(employment) or "Full Time,Intern"
            seniority = "Entry-level" if payload.seniority else ""
            return search_himalayas(
                query=query,
                country_code=payload.country_code,
                city=city,
                seniority=seniority,
                employment_types=employment_types,
                limit=limit,
                page=(offset // 20) + 1,
                updated_within_days=payload.posted_within_days,
            )
        tasks["Himalayas"] = run_himalayas
    else:
        providers["Himalayas"] = {
            "status": "filtered",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "detail": "Himalayas supplies remote roles only; skipped for this work-mode filter.",
        }

    if google_jobs_enabled() and offset == 0:
        def run_google():
            location = city + ", India" if city else "India"
            return search_google_jobs(query=query, location=location, limit=min(limit, 50))
        tasks["Google Jobs"] = run_google
    elif not google_jobs_enabled():
        providers["Google Jobs"] = {
            "status": "not_configured",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "detail": "Optional: configure SERPAPI_API_KEY to include Google Jobs.",
        }
    else:
        providers["Google Jobs"] = {
            "status": "not_paginated",
            "found": 0,
            "added": 0,
            "duplicates": 0,
            "detail": "Google Jobs connector currently exposes its first page only; it is skipped on later pages.",
        }

    results: dict[str, tuple[list[dict], dict]] = {}
    with ThreadPoolExecutor(max_workers=max(1, len(tasks))) as executor:
        futures = {executor.submit(fn): name for name, fn in tasks.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                found, meta = future.result()
                results[name] = (found, meta or {})
            except Exception as exc:
                providers[name] = {
                    "status": "error",
                    "found": 0,
                    "added": 0,
                    "duplicates": 0,
                    "detail": str(exc)[:350],
                }

    for name in ("Freehire", "Adzuna", "Himalayas", "Google Jobs"):
        if name not in results:
            continue
        found, meta = results[name]
        persisted = _store_provider_jobs(found, db)
        providers[name] = {
            "status": "success",
            "found": len(found),
            "added": persisted["added"],
            "duplicates": persisted["duplicates"],
            "invalid": persisted["invalid"],
            "detail": (
                f"{meta.get('provider', name)} · "
                f"{meta.get('count', meta.get('total', meta.get('total_results', len(found))))} source matches"
            ),
            "meta": {
                key: value for key, value in meta.items()
                if key in {"count", "total", "total_results", "page", "page_has_results", "country", "remote_only"}
            },
        }

    total_found = sum(item["found"] for item in providers.values())
    has_more = False
    for name, item in providers.items():
        if item.get("status") != "success":
            continue
        meta = item.get("meta") or {}
        if name == "Himalayas":
            has_more = has_more or bool(meta.get("page_has_results"))
        elif name == "Adzuna":
            count = meta.get("count")
            page = meta.get("page", 1)
            per_page = meta.get("results_per_page", limit)
            try:
                has_more = has_more or int(page) * int(per_page) < int(count)
            except (TypeError, ValueError):
                has_more = has_more or item.get("found", 0) >= limit
        elif name == "Freehire":
            total = meta.get("total", meta.get("total_results"))
            try:
                has_more = has_more or offset + item.get("found", 0) < int(total)
            except (TypeError, ValueError):
                has_more = has_more or item.get("found", 0) >= limit

    
    total_added = sum(item["added"] for item in providers.values())
    total_duplicates = sum(item["duplicates"] for item in providers.values())
    successful_sources = [name for name, item in providers.items() if item["status"] == "success"]
    return {
        "provider": "AutoApply India multi-source search",
        "query": query,
        "country": payload.country_code.upper(),
        "city": city or None,
        "found": total_found,
        "added": total_added,
        "skipped": total_duplicates,
        "successful_sources": successful_sources,
        "sources": providers,
        "last_checked_at": datetime.utcnow().isoformat() + "Z",
        "page": {
            "limit": limit,
            "offset": offset,
            "has_more": has_more,
        },
        "notice": "Results come from independent providers and may overlap. Confirm the employer's original listing and current availability before applying.",
    }


@app.post("/api/jobs/discover/google")
def discover_google_jobs(payload: GoogleJobsDiscoveryIn, db: Session = Depends(get_db)):
    from .job_sources.google_jobs_provider import GoogleJobsConfigurationError, search_google_jobs

    try:
        found, meta = search_google_jobs(
            query=payload.query,
            location=payload.location,
            limit=payload.limit,
        )
    except GoogleJobsConfigurationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc

    added, skipped = 0, 0
    for item in found:
        duplicate = None
        if item.get("external_id"):
            duplicate = db.query(Job).filter(Job.external_id == item["external_id"]).first()
        if not duplicate and item.get("url"):
            duplicate = db.query(Job).filter(Job.url == item["url"]).first()
        if not duplicate:
            duplicate = db.query(Job).filter(
                Job.title == item["title"],
                Job.company == item["company"],
                Job.location == item["location"],
            ).first()
        if duplicate:
            skipped += 1
            continue
        db.add(Job(**item))
        added += 1

    db.commit()
    return {
        "provider": "Google Jobs via SerpApi",
        "found": len(found),
        "added": added,
        "skipped": skipped,
        "meta": meta,
    }


@app.post("/api/jobs/discover")
def discover_job_listings(payload: JobDiscoveryIn, db: Session = Depends(get_db)):
    from .job_sources.jobspy_provider import JobSourceConfigurationError, discover_jobs
    try:
        found = discover_jobs(
            query=payload.query, location=payload.location, sites=payload.sites,
            results_wanted=payload.results_wanted, hours_old=payload.hours_old,
        )
    except JobSourceConfigurationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        # Keep third-party scraper details out of API responses; report them in server logs.
        raise HTTPException(502, "A selected job source failed. Try again later or use CSV/manual import.") from exc

    added, skipped = 0, 0
    for item in found:
        duplicate = db.query(Job).filter(Job.url == item["url"]).first() if item["url"] else None
        if not duplicate:
            duplicate = db.query(Job).filter(
                Job.title == item["title"], Job.company == item["company"], Job.location == item["location"]
            ).first()
        if duplicate:
            skipped += 1
            continue
        db.add(Job(**item))
        added += 1
    db.commit()
    return {"found": len(found), "added": added, "skipped": skipped}

@app.get("/api/jobs/sources")
def list_job_source_status():
    """Expose provider configuration without returning secrets."""
    from .job_sources.adzuna_provider import adzuna_enabled
    from .job_sources.freehire_provider import freehire_enabled
    from .job_sources.google_jobs_provider import google_jobs_enabled
    from .job_sources.jobspy_provider import configured_sites

    personal_mode = os.getenv("FREEHIRE_PERSONAL_MODE", "false").strip().lower() == "true"
    jobspy_allowed = sorted(configured_sites())
    jobspy_authorized = sorted({
        item.strip().lower()
        for item in os.getenv("JOBSPY_AUTHORIZED_SITES", "").split(",")
        if item.strip()
    })
    return {
        "company_board_apis": ["Greenhouse", "Lever", "Ashby"],
        "direct_platform_search": ["LinkedIn", "Naukri", "Indeed"],
        "india_search": {
            "endpoint": "/api/jobs/discover/india",
            "sources": {
                "himalayas": {"enabled": True, "api_key_required": False, "scope": "Remote jobs restricted to or open to India", "attribution_required": True},
                "adzuna": {"enabled": adzuna_enabled(), "api_key_required": True, "scope": "India listings"},
                "freehire": {"enabled": freehire_enabled(), "api_key_required": False, "scope": "Personal/non-commercial API use unless a paid plan is configured"},
                "google_jobs": {"enabled": google_jobs_enabled(), "api_key_required": True, "scope": "Google Jobs via SerpApi"},
            },
        },
        "google_jobs": {"enabled": google_jobs_enabled(), "provider": "SerpApi"},
        "adzuna": {"enabled": adzuna_enabled(), "provider": "Adzuna"},
        "himalayas": {"enabled": True, "provider": "Himalayas", "scope": "Remote; India-eligible"},
        "freehire": {
            "enabled": freehire_enabled(),
            "mode": "personal_noncommercial" if personal_mode else ("api_plan" if os.getenv("FREEHIRE_API_KEY", "").strip() else "disabled"),
        },
        "jobspy": {
            "installed": importlib.util.find_spec("jobspy") is not None,
            "allowed_sites": jobspy_allowed,
            "authorized_sites": jobspy_authorized,
        },
        "notice": "LinkedIn, Naukri and Indeed are opened as direct platform searches. Automated access is not enabled without written platform permission. Himalayas results are remote and require visible source attribution.",
    }


@app.get("/api/ai/local-status")
def local_ai_status():
    from .ollama_writer import local_writer_status
    return local_writer_status()


@app.post("/api/jobs/discover/company-board")
def discover_company_board_listings(payload: CompanyBoardDiscoveryIn, db: Session = Depends(get_db)):
    """Import public postings from one supported company-hosted ATS board."""
    from .job_sources.company_boards import CompanyBoardError, discover_company_board

    try:
        found, meta = discover_company_board(
            payload.career_url,
            query=payload.query,
            limit=payload.limit,
        )
    except CompanyBoardError as exc:
        raise HTTPException(400, str(exc)) from exc

    added, skipped = 0, 0
    for item in found:
        duplicate = db.query(Job).filter(Job.url == item["url"]).first()
        if not duplicate:
            duplicate = db.query(Job).filter(
                Job.title == item["title"],
                Job.company == item["company"],
                Job.location == item["location"],
            ).first()
        if duplicate:
            skipped += 1
            continue
        db.add(Job(**item))
        added += 1

    db.commit()
    return {
        "found": len(found),
        "added": added,
        "skipped": skipped,
        "provider": meta["provider"],
        "board": meta["board"],
    }


def _himalayas_listing_expired(job: Job, now: datetime | None = None) -> bool:
    if job.source != "Himalayas" or not job.application_deadline:
        return False
    try:
        expiry = datetime.fromisoformat(str(job.application_deadline).replace("Z", "+00:00"))
        if expiry.tzinfo is not None:
            expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)
        return expiry <= (now or datetime.utcnow())
    except (TypeError, ValueError, OverflowError):
        # If the provider sends an unparseable expiry, do not silently delete the listing.
        return False


@app.get("/api/jobs")
def list_jobs(q: str = "", location: str = "", db: Session = Depends(get_db)):
    query = db.query(Job)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            Job.title.ilike(like),
            Job.company.ilike(like),
            Job.description.ilike(like),
        ))
    if location:
        query = query.filter(or_(
            Job.location.ilike(f"%{location}%"),
            and_(Job.work_mode == "remote", Job.location.ilike("%India eligible%")),
        ))

    items = query.order_by(Job.created_at.desc()).limit(500).all()
    # Himalayas API terms require expired remote listings to be removed from discovery.
    # Keep the underlying Job row so any candidate's existing pipeline remains intact.
    now = datetime.utcnow()
    items = [job for job in items if not _himalayas_listing_expired(job, now)]
    return [
        {
            "id": job.id,
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "description": clean_job_text(job.description),
            "url": job.url,
            "source": job.source,
            "source_type": job.source_type,
            "source_url": job.source_url,
            "external_id": job.external_id,
            "posted_at": job.posted_at,
            "application_deadline": job.application_deadline,
            "work_mode": job.work_mode,
            "employment_type": job.employment_type,
            "seniority": job.seniority,
            "skills": job.skills or [],
            "eligible_degree_levels": job.eligible_degree_levels or [],
            "eligible_disciplines": job.eligible_disciplines or [],
            "graduation_years": job.graduation_years or [],
            "min_cgpa": job.min_cgpa,
            "cgpa_scale": job.cgpa_scale,
            "salary_min": job.salary_min,
            "salary_max": job.salary_max,
            "salary_currency": job.salary_currency,
            "salary_period": job.salary_period,
            "last_seen_at": job.last_seen_at.isoformat() + "Z" if job.last_seen_at else "",
            "source_checked_at": job.source_checked_at.isoformat() + "Z" if job.source_checked_at else "",
            "created_at": job.created_at.isoformat() if job.created_at else "",
        }
        for job in items
    ]


@app.get("/api/jobs/{job_id}/match")
def match_job(job_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    if not candidate:
        raise HTTPException(400, "Save your candidate profile first.")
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
    if not (candidate.resume_text or "").strip() and not (candidate.skills or "").strip() and not candidate_skill_entries:
        raise HTTPException(400, "Upload a resume or add skills to your candidate profile before matching.")
    result = score_job(
        candidate.resume_text or "",
        clean_job_text(job.description),
        candidate_skills=candidate.skills,
        candidate_roles=candidate.target_roles,
        candidate_education=candidate.education,
        candidate_location=candidate.location,
        job_title=job.title,
        job_location=job.location,
        candidate_skill_entries=candidate_skill_entries,
    )
    return result

@app.post("/api/jobs/{job_id}/analyse")
def analyse_saved_job(
    job_id: int,
    payload: JobAnalysisIn,
    db: Session = Depends(get_db),
):
    """Extract explicit job criteria and show supporting evidence before applying them."""
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found.")

    candidate = db.query(Candidate).first()
    candidate_skill_entries = []
    if candidate:
        candidate_skill_entries = [
            {"name": item.name, "aliases": item.aliases or []}
            for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
        ]
    extracted = analyse_job_description(
        job.description or "",
        custom_skill_entries=candidate_skill_entries,
    )
    applied_fields: list[str] = []

    if payload.apply_suggestions:
        if extracted["degree_levels"] and not job.eligible_degree_levels:
            job.eligible_degree_levels = extracted["degree_levels"]
            applied_fields.append("degree_levels")
        if extracted["disciplines"] and not job.eligible_disciplines:
            job.eligible_disciplines = extracted["disciplines"]
            applied_fields.append("disciplines")
        if extracted["graduation_years"] and not job.graduation_years:
            job.graduation_years = extracted["graduation_years"]
            applied_fields.append("graduation_years")
        if extracted["min_cgpa"] is not None and job.min_cgpa is None:
            job.min_cgpa = extracted["min_cgpa"]
            if extracted["cgpa_scale"] is not None and job.cgpa_scale is None:
                job.cgpa_scale = extracted["cgpa_scale"]
            applied_fields.append("cgpa")
        if extracted["skills"] and not job.skills:
            job.skills = extracted["skills"]
            applied_fields.append("skills")
        if extracted["work_mode"] and not job.work_mode:
            job.work_mode = extracted["work_mode"]
            applied_fields.append("work_mode")
        if extracted["employment_type"] and not job.employment_type:
            job.employment_type = extracted["employment_type"]
            applied_fields.append("employment_type")
        db.commit()
        db.refresh(job)

    return {
        "job_id": job.id,
        "title": job.title,
        "company": job.company,
        "extracted": extracted,
        "applied_fields": applied_fields,
        "eligibility": evaluate_eligibility(db.query(Candidate).first(), job) if applied_fields else None,
    }


@app.get("/api/jobs/{job_id}/eligibility")
def check_job_eligibility(job_id: int, db: Session = Depends(get_db)):
    """Compare a saved job's structured criteria with the candidate's saved passport."""
    candidate = db.query(Candidate).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return evaluate_eligibility(candidate, job)


@app.post("/api/applications")
def create_application(payload: ApplicationIn, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == payload.job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")

    existing = db.query(Application).filter(Application.job_id == payload.job_id).first()
    if existing:
        return {
            "id": existing.id,
            "job_id": existing.job_id,
            "status": existing.status,
            "notes": existing.notes,
            "duplicate": True,
            "message": "This opportunity is already in your pipeline.",
        }

    item = Application(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "job_id": item.job_id,
        "status": item.status,
        "notes": item.notes,
        "duplicate": False,
    }


@app.get("/api/applications")
def list_applications(status: str = "", db: Session = Depends(get_db)):
    query = db.query(Application).join(Job)
    if status:
        query = query.filter(Application.status == status)
    items = query.order_by(Application.applied_at.desc()).all()
    return [
        {
            "id": item.id,
            "job_id": item.job_id,
            "job_title": item.job.title,
            "company": item.job.company,
            "location": item.job.location,
            "status": item.status,
            "notes": item.notes,
            "job_url": item.job.url,
            "source": item.job.source,
            "applied_at": item.applied_at.isoformat() if item.applied_at else "",
        }
        for item in items
    ]


@app.patch("/api/applications/{application_id}")
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
):
    item = db.query(Application).filter(Application.id == application_id).first()
    if not item:
        raise HTTPException(404, "Pipeline entry not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "Provide a status or notes update.")
    for key, value in changes.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "job_id": item.job_id, "status": item.status, "notes": item.notes}


@app.delete("/api/applications/{application_id}")
def delete_application(application_id: int, db: Session = Depends(get_db)):
    item = db.query(Application).filter(Application.id == application_id).first()
    if not item:
        raise HTTPException(404, "Pipeline entry not found.")
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": application_id}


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
        db.commit()
        db.refresh(record)
    return record


def _preparation_checklist(
    candidate: Candidate | None,
    application: Application,
    preparation: ApplicationPreparation,
) -> dict:
    flags = preparation.review_flags or {}
    profile_ready = bool(
        candidate and candidate.full_name and candidate.email and candidate.education
    )
    resume_ready = bool(candidate and candidate.resume_text and candidate.resume_text.strip())
    application_progressed = application.status in {"Applied", "Assessment", "Interview", "Offer"}
    items = [
        {
            "id": "profile_ready",
            "label": "Candidate profile is complete",
            "done": profile_ready,
            "detail": "Name, email and education are available." if profile_ready else "Complete the essential fields in My profile & CV.",
            "manual": False,
        },
        {
            "id": "resume_uploaded",
            "label": "Resume uploaded and readable",
            "done": resume_ready,
            "detail": "A text-based resume is available for evidence matching." if resume_ready else "Upload a selectable-text PDF in My profile & CV.",
            "manual": False,
        },
        {
            "id": "requirements_reviewed",
            "label": "Job requirements checked",
            "done": bool(flags.get("requirements_reviewed")),
            "detail": "You confirmed you reviewed the employer's role and eligibility requirements.",
            "manual": True,
            "flag": "requirements_reviewed",
        },
        {
            "id": "resume_suggestions_reviewed",
            "label": "CV evidence suggestions reviewed",
            "done": bool(flags.get("resume_suggestions_reviewed")),
            "detail": "Review the exact resume excerpts and decide which to prioritise.",
            "manual": True,
            "flag": "resume_suggestions_reviewed",
        },
        {
            "id": "cover_letter_reviewed",
            "label": "Cover letter reviewed and edited",
            "done": bool(flags.get("cover_letter_reviewed")),
            "detail": "Read the draft, edit it to your voice and remove anything you cannot verify.",
            "manual": True,
            "flag": "cover_letter_reviewed",
        },
        {
            "id": "answers_reviewed",
            "label": "Application answers reviewed",
            "done": bool(flags.get("answers_reviewed")),
            "detail": "Review and personalise the suggested answers before reusing them.",
            "manual": True,
            "flag": "answers_reviewed",
        },
        {
            "id": "source_opened",
            "label": "Original employer listing checked",
            "done": bool(flags.get("source_opened")),
            "detail": "Open the source listing and verify the live requirements and destination.",
            "manual": True,
            "flag": "source_opened",
        },
        {
            "id": "resume_version_reviewed",
            "label": "Tailored resume reviewed",
            "done": bool(flags.get("resume_version_reviewed")),
            "detail": "Review the role-specific version and export the DOCX or PDF you intend to use.",
            "manual": True,
            "flag": "resume_version_reviewed",
        },
        {
            "id": "application_progressed",
            "label": "Application submitted on employer website",
            "done": application_progressed,
            "detail": "Update the pipeline status to Applied only after you submit it yourself.",
            "manual": False,
        },
    ]
    complete = sum(1 for item in items if item["done"])
    return {
        "items": items,
        "completed": complete,
        "total": len(items),
        "percentage": round(complete / len(items) * 100),
    }


def _preparation_response(
    application: Application,
    preparation: ApplicationPreparation,
    candidate: Candidate | None,
) -> dict:
    checklist = _preparation_checklist(candidate, application, preparation)
    job = application.job
    return {
        "application": {
            "id": application.id,
            "job_id": job.id,
            "status": application.status,
            "job_title": job.title,
            "company": job.company,
            "location": job.location,
            "source": job.source,
            "source_url": job.source_url,
            "application_url": job.url,
            "description": clean_job_text(job.description or ""),
        },
        "candidate": {
            "full_name": candidate.full_name if candidate else "",
            "education": candidate.education if candidate else "",
            "graduation_year": candidate.graduation_year if candidate else "",
            "skills": candidate.skills if candidate else "",
            "resume_uploaded": bool(candidate and candidate.resume_text and candidate.resume_text.strip()),
        },
        "cover_letter_draft": preparation.cover_letter_draft or "",
        "resume_suggestions": preparation.resume_suggestions or [],
        "skills_without_resume_evidence": preparation.skills_without_resume_evidence or [],
        "application_answers": preparation.application_answers or [],
        "review_flags": preparation.review_flags or {},
        "writing_method": preparation.writing_method or "fact_based",
        "readiness": checklist,
        "generated_at": preparation.generated_at.isoformat() if preparation.generated_at else "",
        "updated_at": preparation.updated_at.isoformat() if preparation.updated_at else "",
    }


@app.get("/api/applications/{application_id}/preparation")
def get_application_preparation(
    application_id: int,
    db: Session = Depends(get_db),
):
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    preparation = _get_or_create_preparation(application, db)
    candidate = db.query(Candidate).first()
    return _preparation_response(application, preparation, candidate)


@app.post("/api/applications/{application_id}/preparation/generate")
def generate_application_preparation(
    application_id: int,
    payload: PreparationGenerateIn,
    db: Session = Depends(get_db),
):
    from .application_preparation import build_application_materials

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before preparing this application.")
    preparation = _get_or_create_preparation(application, db)
    if preparation.cover_letter_draft and not payload.regenerate:
        result = _preparation_response(application, preparation, candidate)
        result["preserved_existing_drafts"] = True
        result["notice"] = "Existing drafts were preserved. Choose regenerate explicitly to replace them."
        return result

    stories = db.query(CandidateStory).filter(
        CandidateStory.candidate_id == candidate.id
    ).order_by(CandidateStory.created_at.desc()).all()
    candidate_skill_entries = [
        {"name": item.name, "aliases": item.aliases or [], "proficiency": item.proficiency}
        for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
    ]
    materials = build_application_materials(
        candidate, application.job, stories, candidate_skill_entries=candidate_skill_entries
    )
    existing_decisions = {
        item.get("id"): item.get("decision", "pending")
        for item in (preparation.resume_suggestions or [])
    }
    for suggestion in materials["resume_suggestions"]:
        suggestion["decision"] = existing_decisions.get(suggestion["id"], "pending")

    preparation.cover_letter_draft = materials["cover_letter_draft"]
    preparation.resume_suggestions = materials["resume_suggestions"]
    preparation.skills_without_resume_evidence = materials["skills_without_resume_evidence"]
    preparation.application_answers = materials["application_answers"]
    preparation.writing_method = "fact_based"
    flags = dict(preparation.review_flags or {})
    flags["resume_suggestions_reviewed"] = False
    flags["cover_letter_reviewed"] = False
    flags["answers_reviewed"] = False
    preparation.review_flags = flags
    preparation.generated_at = datetime.utcnow()
    db.commit()
    db.refresh(preparation)

    result = _preparation_response(application, preparation, candidate)
    result["preserved_existing_drafts"] = False
    result["notice"] = materials["notice"]
    result["story_bank_count"] = materials.get("story_bank_count", 0)
    result["selected_story_id"] = materials.get("selected_story_id")
    result["voice_note"] = materials.get("voice_note")
    return result


@app.post("/api/applications/{application_id}/preparation/humanize")
def humanize_saved_application(
    application_id: int,
    payload: HumanizePreparationIn,
    db: Session = Depends(get_db),
):
    from .application_preparation import build_application_materials
    from .ollama_writer import LocalWriterError, humanize_application_materials

    if not payload.confirm_local_processing:
        raise HTTPException(
            400,
            "Confirm that the current drafts and selected Story Bank details may be sent to your local Ollama server.",
        )

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    candidate = db.query(Candidate).first()
    if not candidate:
        raise HTTPException(400, "Save your candidate profile before rewriting drafts.")

    stories = db.query(CandidateStory).filter(
        CandidateStory.candidate_id == candidate.id
    ).order_by(CandidateStory.created_at.desc()).all()
    story_payload = [
        {
            "category": item.category,
            "title": item.title,
            "situation": item.situation,
            "actions": item.actions,
            "result": item.result,
            "learning": item.learning,
            "skills": item.skills or [],
        }
        for item in stories
    ]

    preparation = _get_or_create_preparation(application, db)
    if preparation.cover_letter_draft:
        base_materials = {
            "cover_letter_draft": preparation.cover_letter_draft,
            "application_answers": preparation.application_answers or [],
            "resume_suggestions": preparation.resume_suggestions or [],
            "skills_without_resume_evidence": preparation.skills_without_resume_evidence or [],
        }
    else:
        candidate_skill_entries = [
            {"name": item.name, "aliases": item.aliases or [], "proficiency": item.proficiency}
            for item in db.query(CandidateSkill).filter(CandidateSkill.candidate_id == candidate.id).all()
        ]
        base_materials = build_application_materials(
            candidate, application.job, stories, candidate_skill_entries=candidate_skill_entries
        )

    candidate_payload = {
        "full_name": candidate.full_name or "",
        "education": candidate.education or "",
        "graduation_year": candidate.graduation_year or "",
        "skills": candidate.skills or "",
        "voice_preference": candidate.voice_preference or "natural",
        "voice_sample": candidate.voice_sample or "",
    }
    job_payload = {
        "title": application.job.title,
        "company": application.job.company,
        "location": application.job.location,
        "description": clean_job_text(application.job.description or ""),
        "skills": application.job.skills or [],
        "employment_type": application.job.employment_type or "",
        "work_mode": application.job.work_mode or "",
    }

    try:
        rewritten = humanize_application_materials(
            candidate=candidate_payload,
            job=job_payload,
            stories=story_payload,
            materials=base_materials,
        )
    except LocalWriterError as exc:
        raise HTTPException(503, str(exc)) from exc

    # Persist only after the local model has returned a complete, validated packet.
    preparation.cover_letter_draft = rewritten["cover_letter_draft"]
    preparation.application_answers = rewritten["application_answers"]
    if not preparation.resume_suggestions:
        preparation.resume_suggestions = base_materials.get("resume_suggestions", [])
    if not preparation.skills_without_resume_evidence:
        preparation.skills_without_resume_evidence = base_materials.get("skills_without_resume_evidence", [])
    preparation.writing_method = "local_ollama"
    preparation.generated_at = datetime.utcnow()
    flags = dict(preparation.review_flags or {})
    flags["cover_letter_reviewed"] = False
    flags["answers_reviewed"] = False
    preparation.review_flags = flags
    db.commit()
    db.refresh(preparation)

    result = _preparation_response(application, preparation, candidate)
    result["writing_method"] = rewritten["writing_method"]
    result["model"] = rewritten["model"]
    result["notice"] = rewritten["notice"]
    result["story_bank_count"] = len(story_payload)
    return result


@app.put("/api/applications/{application_id}/preparation")
def update_application_preparation(
    application_id: int,
    payload: PreparationUpdate,
    db: Session = Depends(get_db),
):
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    preparation = _get_or_create_preparation(application, db)

    if payload.cover_letter_draft is not None:
        preparation.cover_letter_draft = payload.cover_letter_draft

    if payload.answer_updates is not None:
        answers = [dict(item) for item in (preparation.application_answers or [])]
        by_id = {item.get("id"): item for item in answers}
        for update in payload.answer_updates:
            if update.id in by_id:
                by_id[update.id]["answer"] = update.answer
        preparation.application_answers = answers

    if payload.resume_suggestion_decisions is not None:
        suggestions = [dict(item) for item in (preparation.resume_suggestions or [])]
        for suggestion in suggestions:
            decision = payload.resume_suggestion_decisions.get(suggestion.get("id"))
            if decision:
                suggestion["decision"] = decision
        preparation.resume_suggestions = suggestions

    if payload.review_flags is not None:
        flags = dict(preparation.review_flags or {})
        flags.update(payload.review_flags)
        preparation.review_flags = flags

    db.commit()
    db.refresh(preparation)
    candidate = db.query(Candidate).first()
    return _preparation_response(application, preparation, candidate)


def _resume_version_payload(version: ResumeVersion) -> dict:
    return {
        "id": version.id,
        "application_id": version.application_id,
        "version_number": version.version_number,
        "role_title": version.role_title,
        "company": version.company,
        "header": version.header or {},
        "summary": version.summary or "",
        "sections": version.sections or [],
        "tailoring_notes": version.tailoring_notes or {},
        "source_resume_hash": version.source_resume_hash,
        "created_at": version.created_at.isoformat() if version.created_at else "",
        "updated_at": version.updated_at.isoformat() if version.updated_at else "",
    }


def _get_resume_version(application_id: int, version_id: int, db: Session) -> ResumeVersion:
    version = db.query(ResumeVersion).filter(
        ResumeVersion.id == version_id,
        ResumeVersion.application_id == application_id,
    ).first()
    if not version:
        raise HTTPException(404, "Tailored resume version not found for this application.")
    return version


@app.get("/api/applications/{application_id}/resume-versions")
def list_resume_versions(application_id: int, db: Session = Depends(get_db)):
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    versions = db.query(ResumeVersion).filter(
        ResumeVersion.application_id == application_id
    ).order_by(ResumeVersion.version_number.desc()).all()
    return {
        "application_id": application_id,
        "versions": [
            {
                "id": item.id,
                "version_number": item.version_number,
                "role_title": item.role_title,
                "company": item.company,
                "created_at": item.created_at.isoformat() if item.created_at else "",
                "updated_at": item.updated_at.isoformat() if item.updated_at else "",
                "section_count": len(item.sections or []),
            }
            for item in versions
        ],
    }


@app.post("/api/applications/{application_id}/resume-versions")
def create_tailored_resume_version(
    application_id: int,
    db: Session = Depends(get_db),
):
    from .resume_tailoring import build_tailored_resume

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    candidate = db.query(Candidate).first()
    if not candidate or not (candidate.resume_text or "").strip():
        raise HTTPException(400, "Upload a selectable-text PDF in My profile & CV before creating a tailored resume.")

    preparation = db.query(ApplicationPreparation).filter(
        ApplicationPreparation.application_id == application_id
    ).first()
    decisions = []
    if preparation:
        decisions = preparation.resume_suggestions or []

    tailored = build_tailored_resume(candidate, application.job, decisions)
    latest = db.query(ResumeVersion).filter(
        ResumeVersion.application_id == application_id
    ).order_by(ResumeVersion.version_number.desc()).first()
    version_number = (latest.version_number + 1) if latest else 1

    record = ResumeVersion(
        application_id=application_id,
        version_number=version_number,
        role_title=application.job.title or "",
        company=application.job.company or "",
        header=tailored["header"],
        summary=tailored["summary"],
        sections=tailored["sections"],
        tailoring_notes=tailored["tailoring_notes"],
        source_resume_hash=tailored["source_resume_hash"],
    )
    db.add(record)
    if preparation:
        flags = dict(preparation.review_flags or {})
        flags["resume_version_reviewed"] = False
        preparation.review_flags = flags
    db.commit()
    db.refresh(record)
    result = _resume_version_payload(record)
    result["original_resume_modified"] = False
    result["notice"] = (
        "A separate tailored copy was created. The original uploaded resume is unchanged. "
        "Review each section, edit it if needed, then export DOCX or PDF."
    )
    return result


@app.get("/api/applications/{application_id}/resume-versions/{version_id}")
def get_tailored_resume_version(
    application_id: int,
    version_id: int,
    db: Session = Depends(get_db),
):
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    return _resume_version_payload(_get_resume_version(application_id, version_id, db))


@app.put("/api/applications/{application_id}/resume-versions/{version_id}")
def update_tailored_resume_version(
    application_id: int,
    version_id: int,
    payload: ResumeVersionUpdate,
    db: Session = Depends(get_db),
):
    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    version = _get_resume_version(application_id, version_id, db)

    if payload.header is not None:
        version.header = dict(payload.header)
    if payload.summary is not None:
        version.summary = payload.summary
    if payload.sections is not None:
        existing_sections = {
            item.get("id"): item for item in (version.sections or [])
            if isinstance(item, dict)
        }
        saved_sections = []
        for item in payload.sections:
            updated_item = item.model_dump()
            original_item = existing_sections.get(item.id, {})
            # Evidence and relevance are generated by the server; client edits
            # may change content and visibility but cannot forge matching metadata.
            updated_item["matched_skills"] = list(original_item.get("matched_skills") or [])
            updated_item["relevance_score"] = int(original_item.get("relevance_score") or 0)
            saved_sections.append(updated_item)
        version.sections = saved_sections

    preparation = db.query(ApplicationPreparation).filter(
        ApplicationPreparation.application_id == application_id
    ).first()
    if preparation:
        flags = dict(preparation.review_flags or {})
        flags["resume_version_reviewed"] = False
        preparation.review_flags = flags

    db.commit()
    db.refresh(version)
    return _resume_version_payload(version)


@app.get("/api/applications/{application_id}/resume-versions/{version_id}/export.docx")
def export_tailored_resume_docx(
    application_id: int,
    version_id: int,
    db: Session = Depends(get_db),
):
    from .resume_export import build_resume_docx, resume_export_filename

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    version = _get_resume_version(application_id, version_id, db)
    content = build_resume_docx(version)
    filename = resume_export_filename(version, "docx")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/applications/{application_id}/resume-versions/{version_id}/export.pdf")
def export_tailored_resume_pdf(
    application_id: int,
    version_id: int,
    db: Session = Depends(get_db),
):
    from .resume_export import build_resume_pdf, resume_export_filename

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(404, "Application pipeline entry not found.")
    version = _get_resume_version(application_id, version_id, db)
    content = build_resume_pdf(version)
    filename = resume_export_filename(version, "pdf")
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/jobs/{job_id}/cover-letter")
def cover_letter(job_id: int, db: Session = Depends(get_db)):
    candidate = db.query(Candidate).first()
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    if not candidate:
        raise HTTPException(400, "Save your candidate profile first")
    skills = candidate.skills or "the skills listed in my resume"
    name = candidate.full_name or "[Your name]"
    body = (
        f"Dear Hiring Team,\n\nI am writing to express my interest in the {job.title} "
        f"opportunity at {job.company}. My background includes "
        f"{candidate.education or 'relevant academic study'} and knowledge in {skills}.\n\n"
        "I would welcome the opportunity to discuss how my background aligns with the role. "
        f"Thank you for your time and consideration.\n\nSincerely,\n{name}"
    )
    return {"draft": body, "note": "Review and personalise; no unverified achievements were added."}


def _ensure_local_demo_request(request: Request) -> None:
    """Prevent the mock submission endpoint from being used by remote clients."""
    host = request.client.host if request.client else ""
    try:
        local_request = ip_address(host).is_loopback
    except ValueError:
        # Starlette's in-process TestClient uses this synthetic hostname.
        local_request = host == "testclient"
    if not local_request:
        raise HTTPException(
            status_code=403,
            detail="The demo submission simulator is available only from this computer."
        )


@app.post("/api/demo-submissions")
def create_demo_submission(
    payload: DemoSubmissionIn,
    request: Request,
    db: Session = Depends(get_db)
):
    """Save an allowlisted mock-form record locally; this never contacts an employer."""
    _ensure_local_demo_request(request)
    item = DemoSubmission(
        confirmation_id=f"AA-DEMO-{uuid4().hex[:10].upper()}",
        **payload.model_dump()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "confirmation_id": item.confirmation_id,
        "status": "saved_locally",
        "created_at": item.created_at.isoformat(),
        "message": "Demo record saved locally. No employer was contacted."
    }


@app.get("/api/demo-submissions")
def list_demo_submissions(
    request: Request,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    """Return a limited history of local mock-form submissions."""
    _ensure_local_demo_request(request)
    safe_limit = max(1, min(limit, 100))
    items = (
        db.query(DemoSubmission)
        .order_by(DemoSubmission.created_at.desc())
        .limit(safe_limit)
        .all()
    )
    return [
        {
            "confirmation_id": item.confirmation_id,
            "full_name": f"{item.first_name} {item.last_name}".strip(),
            "email": item.email,
            "created_at": item.created_at.isoformat()
        }
        for item in items
    ]


from .batch_api import router as batch_automation_router
app.include_router(batch_automation_router)
