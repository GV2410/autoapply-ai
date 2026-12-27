# Upstream projects and integration decisions

Reviewed on 27 December 2026. These projects are independent upstream repositories; AutoApply AI does not own them. We consume documented interfaces or independently implement compatible workflows rather than push changes into maintainers' repositories.

## 1. Career-Ops

Repository: https://github.com/career-ops-hq/career-ops  
License observed: MIT (LICENSE)  
What it provides: a local AI job-search agent with structured vacancy evaluation, CV tailoring, application tracking and job-source scanning. It is a Node-based CLI/agent workflow; the current package.json requires Node.js ^22.19.0 or >=23.4.0. It is not a drop-in Python library or hosted API.

How AutoApply uses it:
- Adopt the principles: apply to fewer, better-matched roles; show evidence for fit; keep candidate facts grounded; make application preparation auditable.
- Treat its A–H evaluation/report workflow as design inspiration for a future detailed fit report.
- Do not copy source code into the Python MVP until a concrete component is selected and upstream notices are preserved.

## 2. Freehire

Repository: https://github.com/strelov1/freehire  
License observed: MIT (LICENSE)  
What it provides: a Go/Fiber application with a public jobs catalogue, company/ATS ingestion workers, PostgreSQL + pgvector, Meilisearch, Redis, S3-compatible storage, a SvelteKit frontend, application tracking, CV tooling and browser extension features.

Important API condition from the upstream README: the public catalogue API is keyless for personal and non-commercial use; displaying or storing postings in a product offered to other people requires an API plan and key.

How AutoApply uses it:
- Use its source-normalisation, deduplication, evidence-first matching, application event ledger and fact-grounded CV tailoring as architectural references.
- Do not call its public API from the public AutoApply product by default: the stated API plan condition may apply.
- A local personal/non-commercial API adapter is implemented at /api/jobs/discover/freehire and is disabled by default with FREEHIRE_PERSONAL_MODE=false.
- Set FREEHIRE_PERSONAL_MODE=true only for local personal/non-commercial use. A product offered to other users must use a valid API-plan key and comply with Freehire's data licence.
- Do not import its full Go monolith into this FastAPI MVP.

## 3. JobSpy

Repository: https://github.com/speedyapply/JobSpy  
PyPI package: python-jobspy (version observed in upstream pyproject.toml: 1.5.0)  
License observed: MIT (LICENSE)  
What it provides: a Python library that returns a pandas dataframe of job listings from several job-board adapters, including Indeed, Naukri, LinkedIn, Glassdoor, Google Jobs and others. It supports India as an Indeed country option.

How AutoApply integrates it:
- Optional dependency only: install with pip install -r requirements-jobspy.txt.
- A guarded provider lives in app/job_sources/jobspy_provider.py.
- It is disabled by default. Each source must be explicitly added to JOBSPY_ALLOWED_SITES after its access terms and lawful use have been reviewed.
- No proxy parameter is configured, and no CAPTCHA/login/access-control bypass is implemented.
- Results are normalised into our own Job schema and deduplicated before storage.

## Licence and attribution

The three upstream repositories identified above publish MIT licences. If substantial code is copied or redistributed, preserve the applicable copyright and licence notices and add the corresponding licence text to our distribution. Using a public package or API does not remove the need to follow the upstream service's separate terms, source-site terms, data restrictions or rate limits.

## Current implementation boundary

- Manual URL and CSV import remain available without a third-party scraper.
- JobSpy is an optional, explicit-source integration.
- Freehire is an opt-in local personal-use source; public product usage remains gated by its API plan/data licence.
- Career-Ops remains a workflow and design reference for now.
- No source is silently enabled, and no application is submitted automatically.