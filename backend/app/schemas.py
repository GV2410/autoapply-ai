from pydantic import BaseModel, ConfigDict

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
