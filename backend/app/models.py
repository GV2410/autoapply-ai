from datetime import datetime
from sqlalchemy import String, Text, DateTime, Integer, ForeignKey, Float, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(160), default="")
    target_roles: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[str] = mapped_column(Text, default="")
    education: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    linkedin_url: Mapped[str] = mapped_column(String(300), default="")
    github_url: Mapped[str] = mapped_column(String(300), default="")
    portfolio_url: Mapped[str] = mapped_column(String(300), default="")
    graduation_year: Mapped[str] = mapped_column(String(10), default="")
    degree_level: Mapped[str] = mapped_column(String(60), default="")
    discipline: Mapped[str] = mapped_column(String(120), default="")
    cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    cgpa_scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    voice_preference: Mapped[str] = mapped_column(String(24), default="natural")
    voice_sample: Mapped[str] = mapped_column(Text, default="")
    resume_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CandidateSkill(Base):
    """Candidate-owned skill record with explicit proficiency and optional evidence."""
    __tablename__ = "candidate_skills"
    __table_args__ = (
        UniqueConstraint("candidate_id", "name", name="uq_candidate_skill_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="other")
    proficiency: Mapped[str] = mapped_column(String(24), default="beginner")
    evidence_type: Mapped[str] = mapped_column(String(24), default="self_reported")
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    company: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(160), default="Not specified")
    description: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(100), default="Manual")
    source_type: Mapped[str] = mapped_column(String(40), default="")
    source_url: Mapped[str] = mapped_column(Text, default="")
    external_id: Mapped[str] = mapped_column(String(200), default="")
    posted_at: Mapped[str] = mapped_column(String(40), default="")
    application_deadline: Mapped[str] = mapped_column(String(40), default="")
    work_mode: Mapped[str] = mapped_column(String(40), default="")
    employment_type: Mapped[str] = mapped_column(String(60), default="")
    seniority: Mapped[str] = mapped_column(String(40), default="")
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    eligible_degree_levels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    eligible_disciplines: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    graduation_years: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    min_cgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    cgpa_scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(10), default="")
    salary_period: Mapped[str] = mapped_column(String(20), default="")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source_updated_at: Mapped[str] = mapped_column(String(40), default="")
    listing_fingerprint: Mapped[str] = mapped_column(String(64), default="", index=True)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    content_changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    repost_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_reposted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    alternate_sources: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    alternate_source_urls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class CandidateStory(Base):
    __tablename__ = "candidate_stories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(32), default="project")
    title: Mapped[str] = mapped_column(String(160))
    situation: Mapped[str] = mapped_column(Text)
    actions: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(Text, default="")
    learning: Mapped[str] = mapped_column(Text, default="")
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    status: Mapped[str] = mapped_column(String(40), default="Saved")
    notes: Mapped[str] = mapped_column(Text, default="")
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    job = relationship("Job")


class ApplicationPreparation(Base):
    __tablename__ = "application_preparations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), unique=True, index=True
    )
    cover_letter_draft: Mapped[str] = mapped_column(Text, default="")
    resume_suggestions: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    application_answers: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    skills_without_resume_evidence: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    review_flags: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    writing_method: Mapped[str] = mapped_column(String(32), default="fact_based")
    generated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResumeVersion(Base):
    __tablename__ = "resume_versions"
    __table_args__ = (
        UniqueConstraint("application_id", "version_number", name="uq_resume_version_application_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    role_title: Mapped[str] = mapped_column(String(200), default="")
    company: Mapped[str] = mapped_column(String(200), default="")
    header: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    sections: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    tailoring_notes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_resume_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DemoSubmission(Base):
    """Allowlisted data saved by the local mock form; never a real employer application."""
    __tablename__ = "demo_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    confirmation_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(80), default="")
    last_name: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    city: Mapped[str] = mapped_column(String(160), default="")
    graduation_year: Mapped[str] = mapped_column(String(10), default="")
    education: Mapped[str] = mapped_column(String(200), default="")
    linkedin_url: Mapped[str] = mapped_column(String(300), default="")
    github_url: Mapped[str] = mapped_column(String(300), default="")
    portfolio_url: Mapped[str] = mapped_column(String(300), default="")
    skills: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
