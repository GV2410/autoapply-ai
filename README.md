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

# PowerShell: allow activation for this window only, then activate:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
copy .env.example .env
python -m uvicorn app.main:app --reload --env-file .env
```
Open http://127.0.0.1:8000 and API docs at http://127.0.0.1:8000/docs.

If PowerShell blocks Activate.ps1, the execution-policy change above is temporary for the current window. You can skip activation entirely and call the environment's interpreter directly:

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env

Always install dependencies and start Uvicorn with the same virtual-environment interpreter.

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

## India-first job discovery

AutoApply's personal local mode has two structured discovery options:

- **Freehire India search:** set `FREEHIRE_PERSONAL_MODE=true` in `backend/.env` for personal/non-commercial use. Search by keyword, country (India by default), one city, category (Business Analysis, Data Analytics, Data Science, Finance, Operations), junior/intern seniority, employment type, work mode, source posting date, first-seen date and experience ceiling. Results are de-duplicated and imported with source/apply metadata. On the free public search feed, application links may use Freehire's redirect; original employer URLs are exposed through the paid API-plan endpoints. Freehire's public API treats country and city as one OR geography group; choose either All India or one city for a narrower query.
- **Google Jobs via SerpApi (optional):** add `SERPAPI_API_KEY` to `backend/.env`. SerpApi advertises 250 searches/month on its free tier. Search Google Jobs by role and Indian location; AutoApply stores the returned apply link, Google source link, posting date (when supplied) and source attribution. The key is never returned from the source-status endpoint.

The default Freehire query is fresher-oriented: intern/junior seniority, full-time/internship employment, up to one year of stated experience, include jobs where seniority/experience is not stated, source-posted within 30 days and first seen by Freehire within 30 days. Change filters when you want broader results. The API may report ignored filters; AutoApply shows those warnings rather than silently claiming they worked.

**Direct board searches** open LinkedIn, Naukri and Indeed in your browser. Foundit, Internshala, Instahyre, Cutshort and Wellfound are offered as site-scoped Google search links. AutoApply does not scrape those platforms or automate their logins/applications.

Freehire keyless use is only for personal/non-commercial use. If AutoApply is offered as a product to other users, showing/storing Freehire postings requires a Freehire API plan and compliance with its data licence.

## Job discovery sources

The dashboard supports three routes:

1. **Direct searches:** LinkedIn Jobs, Naukri and Indeed India open in your browser with your keywords and location. Sign in and review results on the platform. AutoApply does not scrape these sites or access your account.
2. **Public company ATS boards:** Paste exactly one real company-board URL hosted on Greenhouse, Lever or Ashby (not a placeholder such as `/company`). AutoApply retrieves public postings from the provider's published-jobs API and saves the original job URL. These are read-only discovery connectors; no application is submitted. A working demo board for testing is `https://jobs.ashbyhq.com/ramp`; leave the keywords blank for the first import.
3. **Optional catalogues/adapters:** Freehire is available for local personal/non-commercial use with `FREEHIRE_PERSONAL_MODE=true`; product use requires a valid API-plan key/data licence. JobSpy is optional and installed separately with `pip install -r requirements-jobspy.txt`.

LinkedIn, Naukri and Indeed are not enabled as JobSpy scraping sources by default. Their automated access requires written permission from the relevant platform. The dashboard's direct-search links are the supported route without that permission. Never use proxies, CAPTCHA-solving, logged-in cookies or private endpoints to evade site restrictions.

## UI/UX design system v0.9

The v0.9 visual refinement increases the type scale, control heights, spacing rhythm and responsive navigation so the workspace remains readable at desktop, tablet and phone widths. The full screenshot audit, design tokens, layout rules, screen-by-screen requirements, accessibility standards and visual QA checklist are documented in [docs/UI_UX_AUDIT_AND_DESIGN_SPEC_V0_9.md](docs/UI_UX_AUDIT_AND_DESIGN_SPEC_V0_9.md).

## India multi-source discovery v0.11

The main India search now combines independently configured providers through one backend endpoint and shows per-source success/errors, new listings, duplicates and source-check timestamps. Search pagination loads the next provider batch of 20 into the local workspace; earlier results remain visible. Himalayas uses its last-updated timestamp (labelled “Updated”), while other providers may supply original posted dates.

- **Himalayas:** built-in no-key remote job search for roles open to candidates in India. It is a remote-work source, not a city-specific onsite feed. AutoApply keeps the API's Apply URL unchanged, visibly links to Himalayas, and hides expired jobs from discovery.
- **Adzuna India:** optional personal job-search connector. Register for a free developer app ID/key and add ADZUNA_APP_ID and ADZUNA_APP_KEY to backend/.env. Personal job search is permitted by Adzuna's current terms; review its licence before publishing a multi-user or login-gated service, especially if showing full descriptions or deriving analytics.
- **Freehire:** remains optional and subject to its personal/non-commercial vs API-plan boundaries.
- **Google Jobs via SerpApi:** remains optional and subject to account quota.
- **LinkedIn, Naukri and Indeed:** remain direct user-initiated searches unless written automated-access permission is available.

The source research, licence comparison, public GitHub projects reviewed and provider boundaries are documented in [docs/INDIA_JOB_SOURCES_AND_OPEN_SOURCE_RESEARCH.md](docs/INDIA_JOB_SOURCES_AND_OPEN_SOURCE_RESEARCH.md).

### Adzuna setup

1. Register at https://developer.adzuna.com/
2. Add credentials to backend/.env:
   - ADZUNA_APP_ID=your_app_id
   - ADZUNA_APP_KEY=your_app_key
3. Restart the backend and use the India-first search.

Do not commit credentials. The local personal-search use is not permission to turn this data into a public commercial job feed.

## Human Voice & Story Bank v0.11

Candidate answers can now use real examples saved in the **Story Bank** under My profile & CV. Add internship, project, leadership, coursework or freelance examples with context, your own actions, results and learning. The deterministic writer selects the best skill-overlap example and uses it in the cover letter and answer drafts.

The profile also stores a writing preference and an optional sample you wrote yourself. An optional local Ollama editor can rewrite the current application drafts in that style without calling a cloud model.

To enable the optional local writer:
1. Install Ollama: https://ollama.com/download/windows
2. Run in PowerShell: ollama pull qwen3:1.7b
3. Keep Ollama running at localhost.
4. In Preparation Studio, review the local status, check the local-processing consent box and choose Rewrite locally in my voice.

The Qwen3 model is approximately 1.4 GB. It may be slow on older or lower-powered laptops, so it is optional. The fact-based Story Bank drafts work without Ollama. Read [docs/HUMAN_VOICE_AND_STORY_BANK.md](docs/HUMAN_VOICE_AND_STORY_BANK.md) for the research rationale, safeguards and limitations.

## Product-wide UX and workflow quality pass v0.13

The current quality pass fixes product logic and UI consistency across Discover, Pipeline, Preparation, Profile and Sources:
- Exact dashboard counters come from /api/dashboard/summary rather than the 500-record jobs list.
- Pipeline totals are calculated from all tracked entries even when the visible list is filtered.
- Duplicate JavaScript function declarations have been removed.
- Role-family filters now reach the provider that supports the category filter.
- Source availability is shown dynamically instead of claiming Freehire is always active.
- Pipeline notes persist; moving an application to Applied requires confirmation.
- Profile role and city preferences seed Discover search unless the user has edited the search.
- Resume export and “Mark reviewed” save the current editor before continuing.
- Loading, empty and provider-error states have clearer feedback and recovery actions.
- Operational typography and controls are larger, navigation is labelled on mobile, system fonts work offline, and focus/reduced-motion states are clearer.

The severity-ranked findings, implementation notes and manual QA matrix are in [docs/PRODUCT_WIDE_UX_AUDIT_V0_13.md](docs/PRODUCT_WIDE_UX_AUDIT_V0_13.md).

CI now includes a Chromium workflow test that navigates the views, reviews and prepares a seeded opportunity, saves a pipeline note, confirms an application status update, checks dashboard metrics and checks horizontal overflow at six viewport widths. Desktop and mobile screenshots are uploaded as a GitHub Actions artifact.

## Resume Tailoring & Export v0.12

The Preparation Studio can now create a separate resume version for each saved application:
- Parses the uploaded selectable-text PDF into recognised sections.
- Uses exact job-skill matches and candidate-approved CV priorities to rank whole sections.
- Preserves paragraph order inside each section and reports matched terms plus terms not found in the extracted CV.
- Lets the candidate edit the optional summary, section headings and text, or exclude a section.
- Keeps a version history scoped to the application.
- Exports locally to editable DOCX and PDF using python-docx and ReportLab.

The original uploaded PDF and candidate resume text remain unchanged. AutoApply does not invent experience, metrics, dates or skills. The current release reorders whole sections only; it does not rewrite individual bullets or reproduce the original PDF's exact visual layout. Review page breaks and every statement before applying.

The new export libraries are included in backend/requirements.txt. Update your active virtual environment with:

    python -m pip install -r requirements.txt

Full endpoint, versioning, export, validation and limitation details are in [docs/RESUME_TAILORING_AND_EXPORT_V1.md](docs/RESUME_TAILORING_AND_EXPORT_V1.md).

## Workspace v0.8 — guided job-to-application flow

The dashboard is organised into four work areas: **Discover jobs**, **Application pipeline**, **My profile & CV**, and **Sources & tools**. The India-first search stays as the primary workflow; manual CSV entry, company-board import and JobSpy are kept under advanced tools rather than mixed into the main search screen.

Each job card provides a one-click **Review role** action that:
- Analyses the available job description using deterministic, evidence-backed phrase extraction.
- Shows extracted degree, discipline, graduation-year, CGPA, skills, work-mode and employment facts where recognised.
- Compares the saved Eligibility Passport against explicit criteria.
- Calculates a heuristic resume fit when a resume is available.
- Produces a next-step recommendation such as prioritise, review eligibility or check skill gaps.
- Lets the candidate choose whether to apply detected criteria to the job. Existing manually entered criteria are never overwritten.

The extractor is a transparent first-pass rules engine, not an LLM and not a guarantee of employer eligibility. It displays the wording used as evidence and does not invent missing requirements.

### Application pipeline

Saving a job is idempotent: the same job is not added multiple times. Pipeline statuses are **Saved**, **Applied**, **Assessment**, **Interview**, **Offer**, **Rejected** and **Withdrawn**. Status changes are stored via the API. AutoApply does not submit applications to employers; the user opens the source listing and completes the application there.

### Job description cleanup

Freehire descriptions are cleaned before storage. The jobs API also sanitises legacy descriptions already present in local SQLite databases, so older records that contained HTML tags are displayed as readable text without needing to re-import them.

## Application Preparation Studio v0.10

A saved opportunity can be opened in the **Preparation Studio**. It creates editable, per-application materials and a readiness checklist:

- **CV alignment:** identify exact resume excerpts that contain skills named in the job description. Suggestions quote existing text and never invent new achievements.
- **Cover letter:** generate an editable profile-grounded draft using saved name, education, graduation year, skills and matching resume excerpts; copy or download it as a text file.
- **Application answers:** generate editable starting points for common questions such as “Tell us about yourself”, “Why this role?” and “What relevant skills do you bring?”; copy answers individually.
- **Readiness checklist:** track profile/resume availability and candidate-confirmed review of job requirements, CV evidence, cover letter, answers and original source.
- **Extension handoff:** open the employer listing and use the existing preview-first Chrome extension for supported profile fields. Copy reviewed cover letters and custom answers manually.

Materials are stored against the corresponding Application pipeline record. Existing drafts are preserved by default; replacing them requires explicitly choosing **Regenerate drafts**. Drafts are not sent to employers, and AutoApply does not submit applications.

The first implementation is deterministic and evidence-grounded, not a fully generative resume rewriting service. Missing resume evidence is labelled as not found in the uploaded CV, not proof that a candidate lacks the skill. Full flow, API details, test criteria and guardrails are documented in [docs/APPLICATION_PREPARATION_STUDIO_V1.md](docs/APPLICATION_PREPARATION_STUDIO_V1.md).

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

## Batch Automation Pipeline v0.14 and Quality Pass v0.15

The Sources & tools screen now includes a local-first batch review workflow. It processes jobs already saved in AutoApply; it does not launch another scraper.

- Review up to 50 jobs in batches of five using the existing explainable match score and Eligibility Passport.
- Inspect the reason, score, matched/missing skills and eligibility checks for each job.
- Select individual prioritised, considered or manual-review jobs. Known eligibility-mismatch and low-fit jobs are marked skip and cannot be committed.
- Save selected jobs to the existing application pipeline. The commit step reuses existing applications, preserves their status, and never marks a job Applied.
- Generate local evidence-based cover-letter/application-answer drafts and separate fact-based resume versions. Existing drafts are not overwritten.
- Optionally use OpenAI for relevance cross-checking or a resume draft. This is disabled by default, requires a configured API key plus per-run consent, sends resume/job text externally and may incur metered charges.
- Optionally import a resume from Google Docs, export tailored resume versions to new Docs, or append selected jobs to Sheets. Google Workspace is disabled by default and requires a user-managed OAuth access token in the backend .env file.
- Download a local CSV tracker without requiring Google Workspace.

The OpenAI adapter uses the Responses API with structured JSON output and sets store=false. API data is not used for model training by default, but OpenAI's default abuse-monitoring controls may retain prompts/responses for up to 30 days. Read the [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data) and current [API pricing](https://developers.openai.com/api/docs/pricing) before enabling the optional connector.

The Google Sheets adapter uses valueInputOption=RAW, which preserves job content as text instead of interpreting it as formulas. The CSV download also neutralises formula-leading cells.

The ZIP's Apify LinkedIn scraper was not integrated. LinkedIn prohibits unauthorised third-party crawlers and automated activity that scrape/copy its content; native user-initiated LinkedIn search remains supported. No automatic application submission is included.

See [docs/BATCH_AUTOMATION_PIPELINE_V0_14.md](docs/BATCH_AUTOMATION_PIPELINE_V0_14.md) for the full design, configuration, privacy notes, limitations and test coverage.


### Matching reliability and Quick Prep v0.15

The latest quality pass addresses real job-description edge cases and reduces the clicks needed to prepare an application:

- **One shared skill catalogue:** job analysis and resume matching now use the same local taxonomy, with aliases for data engineering, cloud, DevOps, BI, databases, ML/AI and application development (including dbt, Snowflake, Spark, Kafka, Kubernetes, Terraform, BigQuery, Databricks, LangChain and FastAPI). Matched and missing skills use readable canonical labels.
- **No fake percentage for thin descriptions:** empty or very short descriptions return `score: null` and `status: insufficient_data`. The UI displays N/A instead of 0% or a made-up percentage. Numeric scoring requires at least 35 characters and six words; this is a conservative minimum-evidence gate, not a validation of job quality.
- **CGPA parsing:** recognises Indian wording such as `minimum 7.5 CGPA on a 10 scale`, plus forms such as `7.5+ CGPA`. A scale is never assumed when the employer omits it; the Eligibility Passport asks for confirmation.
- **Unparsed-requirement warning:** match and analysis views always remind the candidate to check the full original description. Unknown technical names found in labelled skill lists are surfaced for manual review. An empty unparsed list does not prove the JD was fully understood.
- **Natural Story Bank drafts:** internal story titles are not copied into cover letters or answer sentences. The writer assembles the candidate's situation, actions, result and learning into prose. Review each draft before use.
- **Quick Prep:** the Discover job card offers one action to save/reuse a role, create missing local drafts and create/reuse a separate role-specific resume version where a readable CV exists. It preserves existing application statuses and drafts, makes no cloud call and never submits an application.

The core workflow is local and free. Local batch review, the shared taxonomy, Quick Prep, Story Bank drafts, resume tailoring, DOCX/PDF exports and CSV tracking do not require OpenAI or Google credentials. Optional OpenAI remains a metered paid API and is disabled by default. Google Docs/Sheets remain optional account-backed connectors; local DOCX/PDF/CSV alternatives stay available. Ollama is optional free local writing, but requires the user to install the runtime and download a model.

## v0.16 — Candidate Skill Evidence Profile and India JD benchmark

The Profile page now contains a private, candidate-owned Skill Evidence Profile for tools or terms missing from the built-in catalogue.

- Add a custom skill name and aliases (for example, Dataiku / Dataiku DSS).
- Categorise it, set proficiency (Learning, Beginner, Intermediate, Advanced), and record where you used each skill plus an optional evidence note.
- Edit or remove custom entries at any time. They remain separate from the global skill catalogue and do not change other candidates' results.
- Custom aliases participate in job analysis, match scoring, local batch review, application preparation and exact CV evidence lookup.
- A skill marked Learning appears separately as a developing skill; it is not counted as matched. Candidate-provided evidence notes are not independently verified.
- Built-in terms and duplicate aliases are rejected to avoid collisions.

A 20-case India-style synthetic JD benchmark is included in backend/tests/fixtures/india_jd_benchmark.json. It covers analytics, finance, business operations, data engineering, cloud/DevOps, ML/AI and software roles. It reports skill precision/recall/F1, unknown-term detection, CGPA/scale parsing, graduation-year extraction and degree-level recall.

Run the benchmark from backend with:

```powershell
python scripts/evaluate_india_jd_benchmark.py
```

All JD text in this fixture is original synthetic material, not copied from live employers or job boards. Generic wording such as 'degree in Economics' remains unknown where the job description does not specify undergraduate versus postgraduate. Benchmark scores are regression signals for this authored set only; they do not establish accuracy on live Indian vacancies or represent market distribution. CI prints the metric report and enforces minimum gates.

## v0.17 — Job Trust & Freshness Intelligence

Every job card now has a collapsed **Trust & freshness** panel. It shows the attributed source type (public ATS feed, aggregator, remote-jobs API, manual or unknown), source/application host, employer-provided posting date when available, source-reported update date, the date the record was first saved, the last provider observation, provider repost history and alternate sources where detected.

Rule-based review signals look for job-related payment/deposit requests, requests for identity or financial information, personal email domains, WhatsApp/Telegram contact instructions, shortened URLs, short descriptions and missing application URLs. These are prompts for manual review, not a fraud verdict or a verified-employer badge. The system does not probe external URLs or submit data to any site.

Freshness rules:
- Provider posting date is never replaced with the date AutoApply first saw the record.
- Himalayas `pubDate` is treated as an update timestamp, not an original employer posting date.
- A repeated provider search updates last-seen time but is not called a repost.
- A repost is recorded only when the same source supplies a newer posting date at least seven days later.
- A role missing from a later search is not automatically declared closed; a provider search is not a complete inventory.
- Cross-source matches are merged only when canonical identity and description content match; different known ATS requisition IDs are kept separate.

The review is inspired by the Government of India's National Career Service advisories on recruitment fraud. Read the original [NCS job-fraud advisory](https://jan-sampark.nic.in/campaigns/2023/16-Aug/NCS3/index.html) and [National Career Service](https://www.ncs.gov.in/) guidance. AutoApply's rules are intentionally narrow and cannot identify every scam or confirm a vacancy is genuine.

Core trust/freshness checks run locally with no paid API. The system does not automatically contact recruiters, verify company identity, check application links live, or submit job applications.
## Status
MVP 0.17 development. The Sources & tools screen now includes a local-first batch review workflow with optional, consent-gated OpenAI and Google Workspace integrations. The primary dashboard now has a guided India-first discovery and application pipeline, evidence-backed job-description review, Application Preparation Studio, India multi-source discovery, Story Bank, optional local writing, per-application resume tailoring and DOCX/PDF export, and advanced source tools. The Chrome extension still provides user-reviewed autofill for recognised fields. Only enable sources and workflows whose terms and access methods permit them.
 The latest workflow adds transparent job trust/freshness review, source provenance, repost/content-change tracking and cautious provider deduplication.