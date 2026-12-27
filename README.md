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

## Safely test the Chrome extension

After starting the backend, open http://127.0.0.1:8000/test-application. This local mock form includes common candidate fields plus password, file, checkbox and pre-filled fields that the extension should leave alone. Use Preview, uncheck a field, fill selected fields, and test Undo. The demo form saves an allowlisted set of text fields to the local SQLite database and displays a confirmation ID. It does not contact an employer or submit a real application; password, file, checkbox and pre-filled company fields are excluded.

Local test records appear in the dashboard under **Local demo submissions**, separately from the real application tracker. The simulator API accepts loopback requests only.

## Eligibility Passport

The dashboard includes structured candidate fields for degree level, discipline, graduation year, and optional CGPA plus its scale. For manually added jobs, enter only employer-stated eligibility criteria: allowed degree levels, disciplines, graduation years, and minimum CGPA/scale.

Use **Check eligibility** on a saved job to receive an explainable result:
- **Eligible on known facts:** all structured criteria entered for the job match the candidate facts on record.
- **Needs confirmation:** no known mismatch, but some required facts or grading-scale details are missing.
- **Potentially ineligible:** at least one recorded fact does not meet a listed criterion.
- **Not enough structured criteria:** no eligibility criteria were entered for the job.

CGPA is compared only when candidate and job grading scales match. No automatic grade conversion is applied. Missing facts are never inferred, and this assessment is not a guarantee of employer eligibility. Existing SQLite candidate and job tables receive additive migrations on startup.

## Job discovery sources

The dashboard supports three routes:

1. **Direct searches:** LinkedIn Jobs, Naukri and Indeed India open in your browser with your keywords and location. Sign in and review results on the platform. AutoApply does not scrape these sites or access your account.
2. **Public company ATS boards:** Paste exactly one real company-board URL hosted on Greenhouse, Lever or Ashby (not a placeholder such as `/company`). AutoApply retrieves public postings from the provider's published-jobs API and saves the original job URL. These are read-only discovery connectors; no application is submitted. A working demo board for testing is `https://jobs.ashbyhq.com/ramp`; leave the keywords blank for the first import.
3. **Optional catalogues/adapters:** Freehire is available for local personal/non-commercial use with `FREEHIRE_PERSONAL_MODE=true`; product use requires a valid API-plan key/data licence. JobSpy is optional and installed separately with `pip install -r requirements-jobspy.txt`.

LinkedIn, Naukri and Indeed are not enabled as JobSpy scraping sources by default. Their automated access requires written permission from the relevant platform. The dashboard's direct-search links are the supported route without that permission. Never use proxies, CAPTCHA-solving, logged-in cookies or private endpoints to evade site restrictions.

## Chrome extension: previewed form assistance

1. Start the FastAPI backend at `http://127.0.0.1:8000`.
2. Save your candidate profile, including phone, LinkedIn, GitHub and portfolio URLs.
3. Open `chrome://extensions` in Chrome and enable Developer mode.
4. Click **Load unpacked** and select the repository's `extension` folder.
5. Open a supported job application form, click the AutoApply AI extension, then choose **Load profile & preview fields**.
6. Review the values, uncheck any field you do not want filled, and click **Fill selected fields**.
7. Review the application page yourself and submit manually. Use **Undo last autofill** to revert unchanged values.

The extension only requests the profile from the local backend after the user clicks Preview. It fills recognised empty text fields, never overwrites non-empty values, and never fills passwords, files, checkboxes, radio buttons or hidden fields. It does not click Submit.

Existing SQLite databases are upgraded additively when the API starts; the new profile fields are added without deleting candidate/job/application data.

See [docs/PRODUCT_ROADMAP.md](docs/PRODUCT_ROADMAP.md) for the differentiated product concept, integration options and phased roadmap.

## Project layout
- `backend/app`: FastAPI API, SQLAlchemy models, matching logic
- `backend/static`: lightweight web UI
- `backend/tests`: unit tests
- `extension`: Chrome Manifest V3 extension

## Status
MVP 0.5 in progress. Job ingestion supports CSV/manual listings plus optional, disabled-by-default JobSpy and Freehire providers. The Chrome extension provides user-reviewed autofill for recognised fields. Only enable sources and workflows whose terms and access methods permit them.
