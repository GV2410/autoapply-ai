import re
from pydantic import BaseModel, ConfigDict, Field, field_validator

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

class JobIn(BaseModel):
    title: str
    company: str
    location: str = "Not specified"
    description: str = ""
    url: str = ""
    source: str = "Manual"

class ApplicationIn(BaseModel):
    job_id: int
    status: str = "Saved"
    notes: str = ""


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
        if not re.fullmatch(r"[^@\\s]+@[^@\\s]+\\.[^@\\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized
