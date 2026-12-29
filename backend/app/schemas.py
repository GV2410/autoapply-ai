import re
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import Literal

class CandidateIn(BaseModel):
    full_name: str = ""
    email: str = ""
    location: str = ""
    target_roles: str = ""
    skills: str = ""
    education: str = ""
    phone: str = ""
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    graduation_year: str = ""
    degree_level: str = ""
    discipline: str = ""
    cgpa: float | None = Field(default=None, ge=0)
    cgpa_scale: float | None = Field(default=None, gt=0)
    voice_preference: Literal["natural", "direct", "warm", "confident"] = "natural"
    voice_sample: str = Field(default="", max_length=2000)

    @field_validator("cgpa", "cgpa_scale", mode="before")
    @classmethod
    def blank_number_to_none(cls, value):
        if value is None or value == "":
            return None
        return value

    @model_validator(mode="after")
    def cgpa_within_scale(self):
        if self.cgpa is not None and self.cgpa_scale is not None and self.cgpa > self.cgpa_scale:
            raise ValueError("CGPA cannot be greater than its declared scale.")
        return self

class CandidateSkillIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    aliases: list[str] = Field(default_factory=list, max_length=12)
    category: Literal[
        "analytics", "data_engineering", "cloud_devops", "programming",
        "machine_learning", "finance", "business", "other",
    ] = "other"
    proficiency: Literal["learning", "beginner", "intermediate", "advanced"] = "beginner"
    evidence_type: Literal[
        "self_reported", "coursework", "project", "internship",
        "freelance", "self_study", "work",
    ] = "self_reported"
    evidence_note: str = Field(default="", max_length=700)

    @field_validator("name", "evidence_note", mode="before")
    @classmethod
    def strip_skill_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("aliases")
    @classmethod
    def clean_skill_aliases(cls, values):
        cleaned: list[str] = []
        seen: set[str] = set()
        for value in values:
            alias = value.strip()
            if len(alias) > 80:
                raise ValueError("Skill aliases must be 80 characters or fewer.")
            key = re.sub(r"\s+", " ", alias.casefold())
            if alias and key not in seen:
                cleaned.append(alias)
                seen.add(key)
        return cleaned


class CandidateStoryIn(BaseModel):
    category: Literal["internship", "project", "leadership", "coursework", "freelance", "other"] = "project"
    title: str = Field(min_length=3, max_length=160)
    situation: str = Field(min_length=10, max_length=1800)
    actions: str = Field(min_length=10, max_length=2400)
    result: str = Field(default="", max_length=1200)
    learning: str = Field(default="", max_length=800)
    skills: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("title", "situation", "actions", "result", "learning", mode="before")
    @classmethod
    def strip_story_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("skills")
    @classmethod
    def clean_story_skills(cls, values):
        return [value.strip() for value in values if value and value.strip()]


class JobIn(BaseModel):
    title: str
    company: str
    location: str = "Not specified"
    description: str = ""
    url: str = ""
    source: str = "Manual"
    source_type: str = ""
    source_url: str = ""
    external_id: str = ""
    posted_at: str = ""
    application_deadline: str = ""
    work_mode: str = ""
    employment_type: str = ""
    seniority: str = ""
    skills: list[str] = Field(default_factory=list, max_length=100)
    eligible_degree_levels: list[str] = Field(default_factory=list, max_length=10)
    eligible_disciplines: list[str] = Field(default_factory=list, max_length=20)
    graduation_years: list[str] = Field(default_factory=list, max_length=20)
    min_cgpa: float | None = Field(default=None, ge=0)
    cgpa_scale: float | None = Field(default=None, gt=0)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str = Field(default="", max_length=10)
    salary_period: str = Field(default="", max_length=20)

    @field_validator("eligible_degree_levels", "eligible_disciplines", "graduation_years")
    @classmethod
    def clean_criteria_lists(cls, values):
        return [value.strip() for value in values if value and value.strip()]

    @field_validator("min_cgpa", "cgpa_scale", mode="before")
    @classmethod
    def blank_job_number_to_none(cls, value):
        if value is None or value == "":
            return None
        return value

    @model_validator(mode="after")
    def minimum_cgpa_within_scale(self):
        if self.min_cgpa is not None and self.cgpa_scale is not None and self.min_cgpa > self.cgpa_scale:
            raise ValueError("Minimum CGPA cannot be greater than the declared scale.")
        return self

APPLICATION_STATUSES = {"Saved", "Applied", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"}


class ApplicationIn(BaseModel):
    job_id: int
    status: str = "Saved"
    notes: str = ""

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value not in APPLICATION_STATUSES:
            raise ValueError("Choose a supported application status.")
        return value


class ApplicationUpdate(BaseModel):
    status: str | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is not None and value not in APPLICATION_STATUSES:
            raise ValueError("Choose a supported application status.")
        return value


class JobAnalysisIn(BaseModel):
    apply_suggestions: bool = False


class ApplicationAnswerUpdate(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    answer: str = Field(max_length=8000)


class PreparationUpdate(BaseModel):
    cover_letter_draft: str | None = Field(default=None, max_length=12000)
    answer_updates: list[ApplicationAnswerUpdate] | None = Field(default=None, max_length=20)
    review_flags: dict[str, bool] | None = None
    resume_suggestion_decisions: dict[str, str] | None = None

    @field_validator("review_flags")
    @classmethod
    def validate_review_flags(cls, value):
        if value is None:
            return value
        allowed = {
            "requirements_reviewed", "resume_suggestions_reviewed",
            "cover_letter_reviewed", "answers_reviewed", "source_opened",
            "resume_version_reviewed"
        }
        unknown = set(value) - allowed
        if unknown:
            raise ValueError("Unsupported preparation checklist item.")
        return value

    @field_validator("resume_suggestion_decisions")
    @classmethod
    def validate_suggestion_decisions(cls, value):
        if value is None:
            return value
        allowed = {"pending", "prioritise", "ignore"}
        if any(decision not in allowed for decision in value.values()):
            raise ValueError("Suggestion decisions must be pending, prioritise or ignore.")
        if len(value) > 40:
            raise ValueError("Too many suggestion decisions.")
        return value


class PreparationGenerateIn(BaseModel):
    regenerate: bool = False


class HumanizePreparationIn(BaseModel):
    confirm_local_processing: bool = False


class IndiaAggregatedDiscoveryIn(BaseModel):
    query: str = Field(min_length=2, max_length=120)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    city: str = Field(default="", max_length=80)
    category: str = Field(default="", max_length=100)
    seniority: str = Field(default="intern,junior", max_length=80)
    employment_type: str = Field(default="full_time,internship", max_length=80)
    work_mode: str = Field(default="", max_length=20)
    posted_within_days: int = Field(default=30, ge=1, le=365)
    experience_years_max: int | None = Field(default=2, ge=0, le=20)
    include_unspecified_seniority: bool = True
    include_unspecified_experience: bool = True
    limit: int = Field(default=20, ge=1, le=20)
    offset: int = Field(default=0, ge=0, le=500)


class ResumeSectionUpdate(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    heading: str = Field(min_length=1, max_length=100)
    paragraphs: list[str] = Field(default_factory=list, max_length=100)
    included: bool = True
    matched_skills: list[str] = Field(default_factory=list, max_length=40)
    relevance_score: int = Field(default=0, ge=0, le=100)

    @field_validator("heading")
    @classmethod
    def clean_resume_heading(cls, value):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A resume section heading cannot be blank.")
        return cleaned

    @field_validator("paragraphs")
    @classmethod
    def bound_resume_paragraphs(cls, values):
        if any(len(value) > 4000 for value in values):
            raise ValueError("Each resume paragraph must be 4,000 characters or fewer.")
        if sum(len(value) for value in values) > 24000:
            raise ValueError("A resume section cannot exceed 24,000 characters.")
        return values


class ResumeVersionUpdate(BaseModel):
    header: dict[str, str] | None = None
    summary: str | None = Field(default=None, max_length=4000)
    sections: list[ResumeSectionUpdate] | None = Field(default=None, max_length=30)

    @field_validator("header")
    @classmethod
    def validate_resume_header(cls, value):
        if value is None:
            return value
        allowed = {"full_name", "email", "phone", "location", "linkedin_url", "github_url", "portfolio_url"}
        if set(value) - allowed:
            raise ValueError("Unsupported resume header field.")
        if any(len(str(item)) > 300 for item in value.values()):
            raise ValueError("Resume header fields must be 300 characters or fewer.")
        return {key: str(item).strip() for key, item in value.items()}

    @field_validator("summary")
    @classmethod
    def strip_resume_summary(cls, value):
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def resume_section_ids_are_unique(self):
        if self.sections is not None:
            ids = [section.id for section in self.sections]
            if len(ids) != len(set(ids)):
                raise ValueError("Resume section IDs must be unique.")
        return self


class ResumeVersionGenerateIn(BaseModel):
    pass


class DemoSubmissionIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(default="", max_length=40)
    city: str = Field(default="", max_length=160)
    graduation_year: str = Field(default="", max_length=10)
    education: str = Field(default="", max_length=200)
    linkedin_url: str = Field(default="", max_length=300)
    github_url: str = Field(default="", max_length=300)
    portfolio_url: str = Field(default="", max_length=300)
    skills: str = Field(default="", max_length=2000)

    @field_validator(
        "first_name", "last_name", "email", "phone", "city",
        "graduation_year", "education", "linkedin_url", "github_url",
        "portfolio_url", "skills", mode="before"
    )
    @classmethod
    def strip_text(cls, value):
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        normalized = value.lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class BatchReviewIn(BaseModel):
    job_ids: list[int] = Field(default_factory=list, max_length=50)
    max_items: int = Field(default=20, ge=1, le=50)
    batch_size: int = Field(default=5, ge=1, le=5)
    only_untracked: bool = True
    use_ai_relevance: bool = False
    use_ai_tailoring: bool = False
    confirm_external_ai_processing: bool = False

    @field_validator("job_ids")
    @classmethod
    def unique_batch_job_ids(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("A job can appear only once in a batch.")
        if any(value <= 0 for value in values):
            raise ValueError("Job IDs must be positive.")
        return values

    @model_validator(mode="after")
    def require_external_ai_consent(self):
        if (self.use_ai_relevance or self.use_ai_tailoring) and not self.confirm_external_ai_processing:
            raise ValueError(
                "Confirm external AI processing before sending resume and job text to OpenAI."
            )
        return self


class BatchCommitIn(BaseModel):
    run_id: str = Field(min_length=12, max_length=12, pattern=r"^[a-f0-9]{12}$")
    job_ids: list[int] = Field(min_length=1, max_length=50)
    create_preparation_drafts: bool = True
    create_resume_versions: bool = True
    export_google_docs: bool = False

    @field_validator("job_ids")
    @classmethod
    def unique_commit_job_ids(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Select each job only once.")
        if any(value <= 0 for value in values):
            raise ValueError("Job IDs must be positive.")
        return values

    @model_validator(mode="after")
    def docs_export_requires_resume_version(self):
        if self.export_google_docs and not self.create_resume_versions:
            raise ValueError("Google Docs export requires creating or reusing a resume version.")
        return self


class GoogleDocImportIn(BaseModel):
    document_id_or_url: str = Field(min_length=15, max_length=500)
    confirm_replace_existing_resume: bool = False


class GoogleSheetsSyncIn(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=50)
    spreadsheet_id_or_url: str = Field(default="", max_length=500)
    sheet_range: str = Field(default="Sheet1!A:M", min_length=1, max_length=120)
    run_id: str | None = Field(default=None, min_length=12, max_length=12, pattern=r"^[a-f0-9]{12}$")

    @field_validator("job_ids")
    @classmethod
    def unique_sync_job_ids(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("Select each job only once for Sheets sync.")
        if any(value <= 0 for value in values):
            raise ValueError("Job IDs must be positive.")
        return values

    @field_validator("sheet_range")
    @classmethod
    def safe_sheet_range(cls, value):
        # Accept a simple sheet/range reference, not URL fragments or query strings.
        if not re.fullmatch(r"[A-Za-z0-9_ ']{1,60}![A-Z]{1,3}(?::[A-Z]{1,3})?", value):
            raise ValueError("Use a range such as Sheet1!A:M.")
        return value
