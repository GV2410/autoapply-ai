# AutoApply AI — India Job Sources & Open-Source Research (v0.11)

**Scope:** personal, local-first job search for an India-based student or early-career candidate.  
**Date reviewed:** 27 December 2026.

## 1. Product decision

AutoApply uses a registry of permitted feeds and official public APIs rather than scraping every website it can reach.

A source's software licence does not grant permission to scrape that source's website or redistribute its job data. Each listing keeps its original application destination and source attribution.

The India endpoint combines configured providers and reports each provider's status separately. One provider failing must not hide results from another.

## 2. Current listing sources

| Source | Coverage | Credentials | AutoApply route | Important boundary |
|---|---|---|---|---|
| Himalayas | Remote roles open to candidates in India | No key for public API | Built-in remote source | Use applicationLink unchanged, link to Himalayas, do not pass records to third-party feeds, hide expired roles |
| Adzuna India | Structured India job adverts | Free developer app ID/key | Optional personal-search connector | Personal job search permitted; free tier is for evaluation; some commercial/login-gated/full-description uses need a licence |
| Freehire | Broad catalogue and ATS-origin listings | Personal/non-commercial mode or paid plan | Existing optional connector | Keyless use is restricted to personal/non-commercial use unless the appropriate API plan is configured |
| Google Jobs via SerpApi | Broader Google Jobs search | SerpApi key and account quota | Optional connector | Quota and account terms apply |
| Greenhouse / Lever / Ashby | Company-hosted published roles | Public board URL/token | Read-only company-board connectors | Public postings only; no application submission |
| LinkedIn / Naukri / Indeed | Native platform search | User's browser session | Direct links | No automated access without written platform permission |

### Himalayas

Official API: https://himalayas.app/api  
Official terms: https://himalayas.app/terms

AutoApply uses the public remote-jobs search endpoint. It filters by country availability; it is not an Ahmedabad office-job feed.

Required handling:
- Keep every Apply action on the exact applicationLink supplied by the API.
- Show a visible source link to Himalayas or himalayas.app.
- Do not pass Himalayas listings to third-party job boards, aggregators, Google Jobs or LinkedIn feeds.
- Filter by India location and IST (UTC+05:30); the API's timezoneRestrictions are numeric UTC offsets and must include 5.5 when present.
- The API's pubDate means last updated, not originally posted. AutoApply labels it “Updated” and applies the freshness selection to this last-updated timestamp; it must not misrepresent it as the original posting date.
- Search pages can be shorter than 20 results before the end; continue paging while the raw page contains jobs, and stop only after a raw empty page.
- Cache results within request limits and hide/remove jobs once expired.
- Keep the existing underlying job row only when needed for a candidate's already-tracked application.

### Adzuna

Official API: https://developer.adzuna.com/  
Terms: https://developer.adzuna.com/docs/terms_of_service  
Search docs: https://developer.adzuna.com/docs/search

Adzuna's current terms say:
- Registered API users receive a free developer key.
- Personal job search and personal/academic research are permitted.
- The free tier is intended for evaluating the API; usage limits may change.
- Displaying ads on a public, free-to-use site with attribution and links is allowed under stated conditions.
- Certain uses, including showing full descriptions behind a login or paywall, commercial analysis and publishing derived figures, require a commercial licence.
- Displayed adverts need a linked “Adzuna” attribution label at least 116 × 23 pixels, linked to Adzuna's relevant local domain. Listings shown as live must be refreshed regularly and closed jobs removed.

AutoApply's intended current deployment is a private local personal-search tool. Do not turn this into a hosted multi-user service or publish a gated listing feed without checking the current licence requirements.

Setup:
1. Register at the Adzuna developer site.
2. Add the credentials to backend/.env:
   - ADZUNA_APP_ID=...
   - ADZUNA_APP_KEY=...
3. Restart AutoApply and check Sources & tools.
4. Search India and review the per-source counts.

Never commit .env or API credentials.

### Freehire

Freehire's code repository is MIT-licensed, but the API/data-use rules are separate from the code licence. The existing connector remains opt-in:
- FREEHIRE_PERSONAL_MODE=true for local personal/non-commercial use.
- A hosted or multi-user product requires the proper API plan and data-use permission.
- Preserve source attribution and original redirects.

### LinkedIn, Naukri and Indeed

The supported path is a direct, user-initiated search link in the user's browser. AutoApply does not use account cookies, private endpoints, CAPTCHA bypass, proxy rotation or stealth automation.

JobSpy supporting a website does not itself grant permission to automate access to it.

## 3. Multi-source search behaviour

POST /api/jobs/discover/india:
1. Validates role, country, location, freshness, work mode and seniority inputs.
2. Fetches configured sources concurrently.
3. Captures errors per provider; other sources still complete.
4. Normalises results to AutoApply's job schema.
5. Deduplicates using source + external ID, exact URL, or title/company/location.
6. Updates last_seen_at and source_checked_at timestamps.
7. Returns total/new/duplicate counts and per-source health.
8. The UI loads the local workspace results and shows source-check metadata.

Stored fields include title, company, location, plain-text description, Apply URL, source URL, provider, external ID, posted date, deadline/expiry, work mode, employment, seniority, category/skills, salary values where supplied and last-seen timestamps.

Missing source facts stay blank. AutoApply does not invent salary, employer, location, seniority, experience or posting dates.

### Meaning of result fields

- found: records returned by provider calls; cross-source overlap is possible.
- added: new unique local records.
- skipped: duplicates already stored.
- source_checked_at: when AutoApply last checked the provider for that record.
- posted_at: source-provided date, not an AutoApply verification.
- Presence in the workspace does not guarantee an employer is still accepting applications. Open the original source before applying.

## 4. Public GitHub repositories reviewed

These are architecture and implementation references. AutoApply has not vendored their full codebases.

### MIT-licensed projects

1. Career-Ops — https://github.com/career-ops-hq/career-ops  
   Useful ideas: source registry, job evaluation, evidence-oriented decision reports, structured candidate/job matching and repeatable scan workflows.

2. Freehire — https://github.com/strelov1/freehire  
   Useful ideas: job catalogue normalisation, ATS provider adapters, deduplication and application tracking. The MIT code licence does not replace the API/data licence.

3. JobSpy — https://github.com/speedyapply/JobSpy  
   Useful ideas: modular job-board adapters and a common job schema. Its README describes proxy techniques to cope with blocks; AutoApply does not adopt bypass behaviour. Site terms and permissions still apply.

4. JobNavigator — https://github.com/vesaias/JobNavigator  
   Useful ideas: self-hosted job-search workflow, source management and question organisation.

5. Reactive Resume — https://github.com/reactive-resume/reactive-resume  
   Useful ideas: structured resume data, import/export design, document editing and ATS-friendly sections. A full React app is not needed as an AutoApply dependency.

### Not suitable for copying into this product

6. ApplyJin — https://github.com/shamiquekhan/ApplyJin  
   The repository uses CC BY-NC 4.0. Non-commercial restrictions make it unsuitable for copying into a product that may become commercial.

7. JobAggregator — https://github.com/SammyUrfen/JobAggregator  
   No repository licence file was found during review. Do not reuse code without author permission. Architecture ideas such as provider ingestion, deduplication and stale-listing management can still be studied.

8. job-apply-agent — https://github.com/nitescuale/job-apply-agent  
   No repository licence file was found during review. Do not copy code without permission. Its reusable product idea is a candidate-approved answer bank.

### Attribution practice

If AutoApply later copies MIT-licensed code, retain the copyright and licence notice and record exactly which source files were adapted. Do not imply upstream endorsement.

## 5. Public research and design implications

### LLM-assisted writing can homogenise style

Sourati et al., “The Shrinking Landscape of Linguistic Diversity in the Age of Large Language Models”, Nature Human Behaviour (2026).  
DOI: https://doi.org/10.1038/s41562-026-02550-0  
Preprint: https://arxiv.org/abs/2502.11266

The study reports that LLM writing assistance can retain core content while making style more uniform and altering individual stylistic features. Product implication: AutoApply should preserve the candidate's own examples and writing sample instead of running every answer through a generic corporate rewrite prompt.

### Story-first application answers

A role-specific answer should be assembled from:
1. A real, candidate-confirmed situation.
2. What the candidate personally did.
3. A result the candidate can explain.
4. Skills actually used.
5. What the candidate learned.

If no example exists, the draft should say less or ask the candidate to add one. It must not fill missing evidence with imagined employment or metrics.

### Optional local open model

Ollama model page: https://ollama.com/library/qwen3:1.7b

The listed quantised Qwen3 1.7B model is approximately 1.4 GB and licensed under Apache 2.0. AutoApply uses it only as an optional local editor:
- Loopback/localhost only.
- No paid cloud API key.
- Fact-based drafts remain available if Ollama is not installed.
- The candidate explicitly consents before drafts/profile/story details are sent to local Ollama.
- The result remains editable and must be reviewed.
- Small models may be slow on modest laptops; skip the optional rewrite if performance is poor.

## 6. v0.11 implementation boundary

Implemented:
- Adzuna and Himalayas connectors.
- Combined India search endpoint with per-provider result status.
- Local deduplication and source freshness metadata.
- Candidate Story Bank API and profile UI.
- Candidate writing preferences and optional writing sample.
- Story-matched deterministic drafts.
- Optional local Ollama rewrite with explicit consent and loopback URL validation.
- Tests for provider mapping, duplicate handling, source failure isolation, Story Bank persistence, local rewrite and expiry handling.

Not claimed:
- Complete coverage of every Indian vacancy.
- Guaranteed live employer availability.
- Permission to scrape LinkedIn, Naukri or Indeed.
- Universal ATS automation.
- AI-detector evasion.
- Model output that is truthful without candidate review.
