# AutoApply AI

An AI-assisted job discovery and application workspace.

## MVP scope
- Candidate profile and PDF resume upload
- Job listings from user-submitted URLs and CSV imports
- Explainable resume-to-job matching
- Cover-letter drafting based on supplied candidate facts
- Application tracking
- Chrome extension for user-triggered assistance on supported forms

The extension does not submit applications automatically, bypass logins/CAPTCHAs, or automate prohibited sites. Users review all generated content and submit applications themselves.

## Quick start (Windows PowerShell)
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --env-file .env
```
Open http://127.0.0.1:8000 and API docs at http://127.0.0.1:8000/docs.

Optional JobSpy discovery integration (install only when needed):
```powershell
pip install -r requirements-jobspy.txt
# Edit .env and explicitly allow only job sources whose terms and access methods you have reviewed:
# JOBSPY_ALLOWED_SITES=naukri
```
The JobSpy adapter is disabled by default. It does not configure proxies or bypass logins, CAPTCHAs or access controls.

Optional Freehire catalogue search (local personal/non-commercial use only unless you have an API plan for product use):
```powershell
# In backend/.env, set:
FREEHIRE_PERSONAL_MODE=true
# For a product offered to other users, use a valid Freehire API-plan key instead:
# FREEHIRE_API_KEY=your_api_plan_key
```
The Freehire provider is disabled by default. Its API terms require an API plan/key when you display or store postings in a product offered to others.

For demo records:
```powershell
python seed.py
```

## Project layout
- `backend/app`: FastAPI API, SQLAlchemy models, matching logic
- `backend/static`: lightweight web UI
- `backend/tests`: unit tests
- `extension`: Chrome Manifest V3 extension

## Status
Early MVP scaffold. Job ingestion starts with CSV and user-submitted links; only add automated sources when their terms and access methods permit it.
