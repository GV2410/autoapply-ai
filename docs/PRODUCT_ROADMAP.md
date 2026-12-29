# AutoApply AI — Product differentiation roadmap

## Product thesis

AutoApply AI should not try to be another high-volume job scraper or an unattended application bot. Its strongest position is a **fresher-first opportunity and application copilot**: find relevant openings, prove why a candidate fits, reduce application effort, and help the candidate make better decisions.

The product principle is: **apply better, not blindly more.**

## UI/UX refinement — v0.9

The v0.8 visual system was audited against a 1920×1080 screenshot. The main issues were micro-typography, short controls, compressed filters, overly faint metadata and icon-only navigation at tablet widths. The v0.9 refinement increases type and control scales, gives filters more room, improves job-card hierarchy and uses a labelled bottom navigation on smaller screens.

The full design specification, including audit table, tokens, responsive breakpoints, screen requirements, workflow states, accessibility and definition-of-done checklist, is in [docs/UI_UX_AUDIT_AND_DESIGN_SPEC_V0_9.md](UI_UX_AUDIT_AND_DESIGN_SPEC_V0_9.md).

## Product quality and end-to-end UX — v0.13

The app now has a severity-ranked product-wide audit in [PRODUCT_WIDE_UX_AUDIT_V0_13.md](PRODUCT_WIDE_UX_AUDIT_V0_13.md). This milestone addresses:
- Accurate dashboard metrics independent of the 500-row listing response.
- Correct pipeline counts with status filtering.
- One authoritative JavaScript implementation per action.
- Category filter propagation.
- Dynamic provider availability, profile-derived search defaults and clearer filter limitations.
- Pipeline recruiter/follow-up notes and confirmed “Applied” status changes.
- Save-before-export and save-before-reviewed behaviour for tailored resumes.
- Larger operational type, labelled mobile navigation, accessible status/focus handling, reduced-motion support and offline system fonts.

CI also runs a real Chromium smoke workflow and responsive overflow checks at desktop, tablet and mobile widths. This is a workflow smoke test, not a substitute for human visual review on the user's Windows/Chrome display.

## Batch Automation Pipeline — v0.14 (implemented)

The supplied ZIP's n8n-style workflow is integrated into the existing AutoApply stack:
- Existing saved-job sources feed a local batch reviewer (maximum 50 jobs, batch size capped at five).
- Existing matching and Eligibility Passport rules decide prioritise / consider / review / skip with explanations.
- The candidate inspects results and explicitly selects which roles to save.
- The existing Preparation Studio and fact-based resume tailoring engine create local outputs.
- OpenAI Responses API is optional, disabled by default and requires a per-run external-processing consent.
- Google Docs/Sheets are optional and disabled by default. Google Sheets writes use RAW values.
- The workflow never scrapes LinkedIn, bypasses access controls or submits an application.

The full integration and safeguards are in [BATCH_AUTOMATION_PIPELINE_V0_14.md](BATCH_AUTOMATION_PIPELINE_V0_14.md). Recent batch-run history is stored in memory for the local single-user MVP and is cleared on backend restart; a persistent run queue/worker is a future enhancement.

## Differentiators worth building

### 1. Eligibility Passport — P1

A structured candidate profile for student and graduate hiring:
- Degree/discipline and graduation year
- CGPA or percentage where the user chooses to provide it
- Skills, projects, internships and verified experience
- Preferred role families, location, work mode and employment type

For each opening, return:
- Eligible based on known criteria
- Likely eligible, with requirements still unconfirmed
- Potentially ineligible, with the exact criterion that appears unmet

Never silently infer CGPA, backlog status, work authorisation or other personal eligibility facts. Ask for a missing fact only when it changes the eligibility result.

### Eligibility Passport — P1 (first MVP implemented)

The dashboard now records degree level, discipline, graduation year, and optional CGPA with its grading scale. Job records can store explicitly supplied allowed degree levels, eligible disciplines, graduation years, and minimum CGPA/scale.

The first assessment endpoint and job-card action return four conservative outcomes:
- `eligible_on_known_facts`: every structured criterion entered for the job matches the candidate record.
- `needs_confirmation`: no known mismatch, but at least one criterion cannot be verified from recorded facts.
- `potentially_ineligible`: at least one recorded fact does not meet a supplied criterion.
- `insufficient_information`: no structured criteria were entered.

Discipline and degree-level comparisons are exact after case/whitespace normalisation, except for an explicit `Any` wildcard. CGPA is compared only when both scales are supplied and equal; no cross-scale conversion is attempted. The result includes each check and its explanation. This is an initial structured-rules engine, not a guarantee of employer eligibility. Backlog status, work authorisation, experience, projects and internship-specific rules remain unassessed unless a future feature adds explicit fields and criteria.

### Job discovery hub — P1 (MVP 0.6 in progress)

The discovery layer combines distinct routes rather than treating every board as an unrestricted scrape source:

- Direct user-initiated LinkedIn Jobs, Naukri and Indeed India searches open their own search result pages with the entered keywords and location.
- Read-only public company-board connectors retrieve published postings for Greenhouse, Lever and Ashby boards supplied by the user.
- The existing Freehire catalogue adapter remains opt-in and subject to its API/data licence.
- JobSpy remains optional. LinkedIn, Naukri and Indeed require a separate written-platform-authorisation setting before automated access is allowed; the direct links remain the normal route.

The company-board importer does not submit applications. It normalises public job data, keeps the employer's original posting URL and deduplicates before saving.

### 2. Job Trust & Freshness Radar — P1

A job-quality panel that displays evidence rather than making an unsupported “fake job” verdict:
- Original source and application destination
- Whether the source is a company career page or an aggregator
- Last observed/published/updated date when the source provides it
- Duplicate or near-duplicate repost history
- Whether the application URL still responds
- Missing salary, vague duties or suspicious payment requests as review signals

Output a transparent set of signals and confidence, not a definitive ghost-job or scam label.

### 3. Apply / Skip Decision Brief — P1

Before a candidate spends time applying, produce a one-page decision:
- Hard eligibility checks
- Role and skill alignment
- Missing requirements
- Location/work-mode and compensation preferences
- CV tailoring effort estimate
- Evidence-based recommendation: prioritise, consider, or skip

Keep hard disqualifiers separate from the weighted fit score. A high keyword match must never override an unmet mandatory degree, work location or experience criterion.

### 4. Evidence-backed CV tailoring — P1

This can become AutoApply's biggest differentiator.

For every suggested CV bullet or application answer:
- Show the job requirement it addresses.
- Show the candidate-profile/resume evidence that supports it.
- Mark unsupported claims as “no evidence”; do not generate them as factual achievements.
- Let the user accept, edit or reject each change.
- Preserve the original CV and keep a version history.

The strongest product principle from mature job-search agents is that tailored material should be grounded in the candidate's actual history, not fabricated to match a job.

### 5. Preview-first browser assistant — P0 (implemented)

Current implementation:
- Fetch profile details from the local AutoApply backend only after the user clicks Preview.
- Recognise common name, email, phone, location, skills, education, graduation year and portfolio fields.
- Show every proposed value before filling.
- Fill selected, recognised, empty text fields only.
- Never overwrite existing values.
- Never fill passwords, files, hidden fields, checkboxes or radio buttons.
- Provide Undo for fields that have not subsequently been changed.
- Never click Submit; the candidate reviews and submits.

Next extension improvements:
- ATS-aware field dictionaries for common hosted application forms.
- Better support for accessible labels and autocomplete attributes.
- Per-site field mapping rules with versioned tests.
- A final review checklist for required unanswered fields.

### Eligibility criteria phrase normalisation — P1 (MVP 0.6)

The initial rules engine now recognises common full-sentence variants of degree level, disciplines and graduation years (for example, an undergraduate degree in Data Science and expected graduation in 2027 or 2028). If text cannot be safely parsed, the check is unconfirmed rather than a mismatch. CGPA remains comparable only when the candidate and job use the same declared scale.

### Local demo submission simulator — P0 (implemented)

The local mock form can now save an allowlisted set of candidate text fields to a separate `demo_submissions` table, return a confirmation ID, and show recent test records in the dashboard. It is loopback-only and does not contact employers. Passwords, uploaded files, checkboxes and the pre-filled company field are excluded. Demo records remain separate from the real application tracker.

### Guided workspace and application pipeline — P0/P1 (MVP 0.8 implemented)

The dashboard is now split into four focused work areas: Discover jobs, Application pipeline, My profile & CV, and Sources & tools. Manual imports and advanced connectors are moved out of the primary search path.

A **Review role** action combines rule-based job-description analysis, Eligibility Passport checks and resume compatibility into one review card. Extracted requirements carry source wording as evidence and must be confirmed before use. The extraction is deterministic and intentionally conservative; it is not represented as a generative AI model or a hiring probability.

The pipeline now prevents duplicate saved entries and supports status transitions: Saved, Applied, Assessment, Interview, Offer, Rejected and Withdrawn.

Legacy HTML job descriptions are normalised in the provider and on API reads so existing local rows remain readable without re-import.

### Application Preparation Studio — P1 (MVP 0.10 implemented)

A saved job now opens a dedicated preparation workspace linked to its Application pipeline entry. It provides:
- Exact resume evidence excerpts that may be prioritised for the role.
- Editable profile-grounded cover-letter drafts.
- Editable starting answers to common application questions.
- A per-application readiness checklist and saved review decisions.
- A guided handoff to the existing preview-first Chrome extension.

The first release is deterministic and does not fabricate achievements or qualifications. Draft regeneration requires explicit user confirmation; saved edits are preserved by default. Custom employer questions and submission remain manual. The detailed design and API contract are in [docs/APPLICATION_PREPARATION_STUDIO_V1.md](APPLICATION_PREPARATION_STUDIO_V1.md).

### India multi-source discovery — P1 (v0.11 implemented)

The primary India search now combines enabled providers through one endpoint:
- Himalayas public remote-job API (no key) with India-eligibility filtering, unchanged Apply URL, Himalayas attribution and expiry filtering.
- Adzuna India API using optional free developer credentials for personal job search.
- Existing optional Freehire personal/non-commercial or licensed provider.
- Existing optional Google Jobs via SerpApi.
- Direct LinkedIn/Naukri/Indeed browser search links remain the normal supported path without written platform permission for automated access.

The endpoint isolates provider failures, deduplicates records, updates last-seen/source-checked timestamps and returns per-source status. Provider terms and source coverage are documented in [INDIA_JOB_SOURCES_AND_OPEN_SOURCE_RESEARCH.md](INDIA_JOB_SOURCES_AND_OPEN_SOURCE_RESEARCH.md).

### Human Voice & Story Bank — P1 (v0.11 implemented)

Candidate-confirmed internship, project, leadership, coursework and freelance stories now feed application answers. The generator ranks stories by overlap with role skills and uses the candidate's actual context, actions and results. Candidate writing preference and an optional writing sample are saved to the profile.

An optional Ollama local writer can rewrite application drafts using only loopback/localhost. Explicit consent is required. Existing drafts remain unchanged if the model is unavailable or returns invalid output. A small local model is optional and may be slow on lower-powered machines.

Research and safety rationale: [HUMAN_VOICE_AND_STORY_BANK.md](HUMAN_VOICE_AND_STORY_BANK.md). The key design rule is to preserve the candidate's voice rather than produce generic or detector-evasion text.

### Resume Tailoring & Export — P1 (v0.12 implemented)

A saved application can now hold multiple independent resume versions. The first release:
- Parses the uploaded selectable-text PDF into common resume sections.
- Ranks whole sections by exact job-skill overlap and the candidate's explicit CV priorities.
- Preserves source paragraphs and their order within sections.
- Shows matched and not-found terms without treating missing text as proof of missing skill.
- Lets candidates edit the optional summary, headings and section content or exclude a section.
- Exports local DOCX and PDF files with open-source dependencies.
- Keeps the master uploaded resume unchanged and versions scoped per application.

This is not yet semantic bullet rewriting or a pixel-perfect clone of the uploaded PDF. Detailed implementation and guardrails are in [RESUME_TAILORING_AND_EXPORT_V1.md](RESUME_TAILORING_AND_EXPORT_V1.md).

### 6. Interview Storybank — P2

Build a bank of candidate-approved examples from internships, projects, clubs and coursework. For each job, identify likely interview competencies and suggest STAR-format practice questions. The assistant should use only examples the candidate has confirmed.

### 7. Career Skill-Gap Planner — P2

Turn recurring requirements across relevant job descriptions into a learning plan:
- Frequently requested skills
- Skills the candidate can already evidence
- Skills to learn next
- A small practical project to demonstrate each new skill
- Links to free official documentation, courses or tutorials

This turns job discovery into career development rather than just application volume.

### 8. Opt-in Student Referral Network — P3

Students and alumni can voluntarily list companies/roles where they are willing to refer. Match requests by company and role. Never scrape a student's contacts or send messages without explicit approval.

### 9. Cohort Outcome Intelligence — P3

With explicit opt-in and aggregation thresholds, share anonymised trends such as:
- Roles that receive the most interview responses
- Skills associated with interview conversion
- Time between application and response
- Sources producing duplicate or stale listings

Do not expose individual application histories or allow a small cohort to be re-identified.

## Integrations

### Job discovery

1. **Greenhouse Job Board API** — read published jobs and full descriptions from a company's board token. Official documentation: https://docs.greenhouse.io/job-board.html
2. **Lever Postings API** — read published roles, filters and salary range where supplied. Official documentation: https://github.com/lever/postings-api
3. **Ashby Public Job Postings API** — read published roles and optional compensation data. Official documentation: https://developers.ashbyhq.com/docs/public-job-posting-api
4. **JobSpy** — optional multi-board Python adapter already present. Keep it separately installed and source-allowlisted; do not configure proxy-based blocking bypass.
5. **Freehire** — optional catalogue adapter already present. Keyless personal/non-commercial mode only; product use requires an appropriate API plan/key and data-use permission.

Recommended next build: let a user add a company careers URL, detect whether it belongs to Greenhouse, Lever or Ashby, confirm the board identifier, then save that company as a watched source. Poll slowly, respect provider guidance, back off on rate limits, and keep the original apply URL.

### Productivity and portfolio

- **Calendar:** generate downloadable calendar reminder files for application deadlines, assessments and interviews. No calendar account access is needed for the first version.
- **Gmail:** later, add opt-in OAuth to read or draft follow-ups. Start with read-only or draft-only permissions; do not send email without a user action.
- **GitHub:** optionally analyse public repositories the candidate selects and turn project evidence into verified skills/portfolio links. Never infer professional employment from a public repository.
- **Google Sheets:** CSV import/export first; Google Sheets OAuth can come later if users request live sync.
- **Telegram:** optional user-owned bot for deadline notifications. Keep tokens in local environment variables and never commit them.

## Suggested implementation order

| Priority | Feature | Why it matters |
| --- | --- | --- |
| P0 | Preview-first extension, profile migration and form tests | Makes the application assistant usable while preserving user control |
| P0/P1 | Focused workspace UX, HTML cleanup, guided job review and idempotent pipeline | Reduces manual navigation and makes job-to-application progress actionable |
| P1 | Application Preparation Studio | Connects saved jobs to evidence-backed CV suggestions, editable cover letters, application answers and readiness checks |
| P1 | Resume Tailoring & Export | Creates versioned, role-specific resume copies with reviewable section ordering and local DOCX/PDF export |
| P1 | Official ATS company-board connectors | Better job freshness and source quality with structured public listings |
| P1 | Eligibility Passport (initial degree, discipline, graduation-year and CGPA rules implemented); Apply/Skip brief remains planned | Especially valuable for students and fresh graduates |
| P1 | Evidence-backed CV tailoring | Differentiates AutoApply from keyword matchers and generic LLM wrappers |
| P2 | Job Trust & Freshness Radar | Reduces wasted effort on duplicates, stale listings and suspicious postings |
| P2 | Interview Storybank and Skill-Gap Planner | Gives users value after they apply |
| P3 | Gmail/calendar notifications and opt-in referrals | Helps with retention and community effects |
| P3 | Cohort analytics | Builds a differentiated data product after a meaningful user base exists |

## Guardrails

- No CAPTCHA bypass, login bypass, stealth automation or proxy rotation to evade blocks.
- No mass applications or mass unsolicited recruiter messages.
- No unattended application submission. The user reviews each application and presses Submit.
- Do not store job-board passwords or session cookies.
- Do not invent education, experience, skills, achievements, salary history or eligibility facts.
- Treat scraped/public job data as subject to source terms and each platform's restrictions.
- Keep Freehire's personal-use API mode disabled in any public multi-user deployment unless the correct plan and permission are in place.
- Keep local-first operation available so a student can test the product without paying for hosting or AI APIs.

## v0.15 — Matching trust and lower-friction preparation

Implemented on the follow-on quality branch:
- Shared local skill catalogue for job analysis and matching.
- Clear missing-skill reporting across data engineering, cloud, BI, ML/AI and developer tooling.
- Unparsed requirement review prompt in the UI.
- N/A for empty/title-like JDs rather than a synthetic match percentage.
- Indian CGPA parser support without assuming an unspecified grading scale.
- Natural Story Bank prose that never pastes internal titles into cover letters.
- One-click, idempotent Quick Prep from a Discover job card.
- Honest free-vs-optional-paid integration status table.

Research reference: SkillNER (https://github.com/AnasAito/SkillNER) demonstrates rule-based extraction and skill normalization, while ESCO (https://esco.ec.europa.eu/en/about-esco/what-esco) provides a structured occupation/skill taxonomy. AutoApply stays local-first and lightweight rather than shipping a large NLP model. The design rationale and limitations are in BATCH_AUTOMATION_PIPELINE_V0_14.md.

## v0.16 — Candidate Skill Evidence Profile and India-style benchmark

Implemented on the v0.16 feature branch:
- Candidate-owned custom skill names and aliases with category, proficiency, evidence type and optional evidence notes.
- Private CRUD API and Profile UI; alias collisions and built-in terms are rejected.
- Candidate-defined aliases flow into JD extraction, match scoring, local batch review and preparation evidence lookup.
- Skills marked Learning are shown as developing and are excluded from matched skill scoring.
- Added a 20-case synthetic India-style JD parser benchmark and CI quality gates.

Research direction: SkillNER provides a useful rule-based extraction reference (https://github.com/AnasAito/SkillNER); ESCO provides a structured but European-market occupation/skill taxonomy (https://esco.ec.europa.eu/en/about-esco/what-esco); NCO-2015 is a more locally relevant Indian occupation-classification reference (https://dge.gov.in/dge/nco-2015). Any future import should preserve source/version metadata and be human-reviewed before influencing candidate scores.

Limits: skill proficiency/evidence is candidate-provided and is not independently verified. The benchmark is authored synthetic data, not a labelled sample of live Indian job postings. It measures regression behaviour, not real-world market accuracy.

## v0.17 — Job Trust & Freshness Intelligence

Implemented on the follow-on feature branch:
- Explain source type and provenance, without claiming that a public ATS or aggregator feed verifies the employer.
- Separate employer-provided posting date, provider update date, AutoApply first-seen date and last provider-observation date.
- Track reposts only when the same source provides a newer posted date at least seven days later; ordinary duplicate sightings do not count as reposts.
- Track same-source description changes and alternate source names/URLs.
- Add review signals for payment/fee demands, sensitive identity/financial information requests, personal email domains, messaging-app contact, URL shorteners, missing URLs and thin descriptions.
- Use one upsert path for manual jobs, CSV imports and supported provider discovery so observation metadata stays consistent.
- Apply conservative duplicate matching: different known requisition IDs remain distinct; cross-source matches require identical normalised content.

Research basis: the Government of India's National Career Service provides jobseeker guidance about fraudulent recruitment fees and requests for sensitive personal/financial details (https://www.ncs.gov.in/ and https://jan-sampark.nic.in/campaigns/2023/16-Aug/NCS3/index.html). The UI links to the original government advisory.

Limits: signals are rule-based and not exhaustive. No numeric scam probability, employer verification, live URL health probe or vacancy-closure claim is made. Provider freshness depends on the source API's own fields and completeness. A missing posting date remains missing; first-seen is shown separately. Matching across sources is deliberately conservative and may miss duplicates where providers reformat descriptions.

Remaining work for a reliable daily personal tool: optional user-triggered source URL reachability checks with redirect/domain explanation; a permissioned/human-labelled Indian job dataset; scheduled/manual refresh history; more source coverage within provider terms; final candidate live testing of the Chrome extension on supported ATS forms; local backup/export and operational recovery guidance.
