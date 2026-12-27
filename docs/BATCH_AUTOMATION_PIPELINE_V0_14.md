# Batch Automation Pipeline v0.14

## What was imported

The supplied ZIP adds an n8n-style job-processing sequence with:
1. Job sourcing.
2. Resume selection.
3. Batched processing (default five jobs).
4. Relevance filtering.
5. Role-specific resume tailoring.
6. Optional Google Docs export.
7. Optional Google Sheets tracking.

AutoApply already has permitted job sources, an Eligibility Passport, explainable matching, a Story Bank, evidence-backed cover-letter/application-answer generation, and a safe resume section reordering engine. The workflow has therefore been integrated around those existing components rather than replacing them with a second job board or a separate resume database.

The supplied YouTube watch page was not accessible to the inspection environment, and public video metadata/transcript could not be retrieved. The implementation is based on the ZIP's actual source code and UI, not on an unverified claim that the video itself was watched. The ZIP described its own batch module as an n8n tutorial equivalent.

## Workflow

### 1. Discover jobs

Use AutoApply's existing connectors and import tools. The batch runner processes jobs already stored in the local AutoApply database; it does not fetch jobs from a new scraping service.

### 2. Run a local batch review

The default path is free and local:
- Maximum 50 saved jobs per run.
- Default batch size five (the API caps it at five).
- Option to exclude jobs already present in the application pipeline.
- The existing explainable score_job matcher is used.
- The existing evaluate_eligibility rules are applied separately from the fit score.

Decision guidance:
- prioritise: score is at least 70 and no known hard eligibility mismatch was found.
- consider: score is 45–69 and no known hard eligibility mismatch was found.
- skip: score is below 45, or an explicit recorded eligibility fact conflicts with a job criterion.
- review: insufficient dimensions were available to calculate a meaningful score.

These are triage thresholds, not hiring probabilities or proof of eligibility. An unconfirmed criterion is not automatically a disqualification. Every result keeps the matched/missing skills, dimension count, eligibility checks and the reason for its recommendation.

### 3. Inspect and select

Review the original employer listing and the evidence shown in each row. Results marked skip cannot be committed from the batch UI. review rows can only be saved if the candidate explicitly selects them. The batch review endpoint does not create applications.

### 4. Save selected work

The candidate selects individual jobs and chooses which local outputs to create:
- Create the existing evidence-based cover letter and application-answer drafts.
- Create a separate application-specific resume version.
- Optionally export that resume version to a new Google Doc.

Applications are created as Saved only. Existing applications are reused and their status is never downgraded or silently changed to Applied. Nothing is submitted to an employer. Existing preparation drafts are preserved rather than overwritten.

The local resume version uses AutoApply's existing deterministic section-reordering engine: it preserves the original resume text and does not invent new achievements or qualifications. If the optional AI tailoring step is used, the result is clearly marked as an AI draft and must be checked against the original CV.

### 5. Optional Google Workspace

Google Docs:
- An explicitly selected resume can be imported into the local profile as extracted text.
- Replacing a resume already stored locally requires an additional confirmation.
- A created application resume version can be exported into a new Google Doc.
- The original Google Doc is not modified.

Google Sheets:
- Selected job rows can be appended in one API request.
- The RAW value input mode is used so text such as =1+1 stays text instead of becoming a formula.
- The local CSV export also neutralises formula-leading text.

These integrations require a user-managed Google OAuth access token with suitable Docs and Sheets scopes. AutoApply does not implement a new OAuth consent/refresh screen in this release. The token belongs in the local backend/.env, is never returned by status endpoints, and must be replaced when it expires.

## Optional connector setup

All external connectors are disabled by default.

### Local-first (recommended default)

No additional key is required. Start the normal FastAPI application and use the Batch Automation Pipeline in Sources & tools. The batch review operates on the jobs already in your workspace.

### OpenAI (optional, metered)

In backend/.env:

    OPENAI_ENABLED=true
    OPENAI_API_KEY=your_api_key
    OPENAI_MODEL=gpt-5.4-mini

The API key is not exposed to the browser. Each run that selects OpenAI also requires an explicit consent checkbox in the UI and a confirm_external_ai_processing=true field in the request.

The OpenAI Responses adapter sends the resume text and selected job descriptions for the requested AI operation, uses structured JSON output and sets store=false. This does not mean that no data can be retained: OpenAI documents that API data is not used to train models by default, while abuse-monitoring logs may retain prompts/responses for up to 30 days under default controls. API usage is metered and can cost money. Review the current OpenAI pricing and data controls before enabling this feature.

OpenAI tailoring is not the default resume builder. It is an optional draft whose output may contain errors despite the instruction to use only resume-supported facts. Verify every word and metric before exporting or applying.

### Google Workspace (optional)

In backend/.env:

    GOOGLE_WORKSPACE_ENABLED=true
    GOOGLE_ACCESS_TOKEN=your_user_managed_access_token
    GOOGLE_RESUME_DOC_ID=
    GOOGLE_TRACKER_SHEET_ID=

The status endpoint reports whether a key/token exists, not its value. The token is used only by the backend and only with fixed Google Docs/Sheets API hosts. No Google credential is sent to the browser.

## Why Apify LinkedIn scraping was not integrated

The ZIP included an Apify LinkedIn scraper and a LinkedIn search URL field. That connector has been intentionally excluded. LinkedIn's published rules prohibit unauthorised third-party crawlers, bots, extensions and automated activity that scrape or copy LinkedIn content. AutoApply keeps its direct user-initiated LinkedIn search route. Revisit automated access only if an official API or written platform authorisation permits the intended use.

No CAPTCHA bypass, proxy evasion, logged-in cookie scraping or unattended applications are added.

## Run history and limitations

- The batch runner processes up to 50 jobs synchronously in a local request.
- Recent run results are kept in memory (up to 20 runs) and are cleared when the backend restarts.
- There is no background worker or cross-device run history in this release.
- Google tokens are user-managed; refresh is manual.
- Job freshness and coverage still depend on the existing configured discovery sources.
- This is a personal local workspace, not a multi-user SaaS job-processing queue.

## Tests

backend/tests/test_automation_pipeline.py covers:
- Local batch chunking and scoring.
- Eligibility-based skip decisions.
- Batch review not creating applications before selection.
- Idempotent commit and preservation of existing pipeline status.
- Fact-based preparation drafts and resume versions.
- OpenAI consent/configuration gates.
- Google token secrecy and resume-replacement confirmation.
- Google Sheets RAW writes and range validation.
- CSV formula neutralisation.

backend/tests/ui_smoke.mjs exercises the Sources workflow in Chromium: run local review, select a recommended role, save it, and verify the preparation draft is present. It also checks the Sources and Pipeline layouts at six desktop/tablet/mobile widths.
