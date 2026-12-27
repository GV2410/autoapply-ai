# AutoApply AI — Product-wide UX and Logic Audit v0.13

Date: 28 December 2026
Branch: feature/product-quality-ux-v13
Base: main

Reference guidance: ibelick/ui-skills (MIT), especially the baseline design guidance, design language and playbook; W3C WCAG 2.2 and WAI form-label guidance.

## Executive summary

The existing interface had a recognizable visual identity, but several parts behaved like a prototype: dashboard figures could undercount, pipeline totals changed with the selected filter, visible filters did not all reach the source API, and duplicate JavaScript function declarations silently overrode earlier implementations. The UI also contained stale product/version labels, tiny action text, a misleading source badge, and insufficiently useful empty/error states.

This release connects the existing workflows and makes the current vanilla-JS/FastAPI stack more predictable. It does not perform a wholesale React rewrite; the repository has no React build pipeline, and migrating frameworks would add deployment and maintenance cost without solving the immediate workflow defects.

## Severity-ranked findings

### P0 — Incorrect or misleading workspace state

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P0-01 | Dashboard job count came from GET /api/jobs, which intentionally returns a maximum of 500 records. | “Jobs in workspace” became a cap, not a true total. | Added GET /api/dashboard/summary with exact visible-job and pipeline counts. |
| P0-02 | The pipeline fetched only the selected status and then calculated status cards from that filtered subset. | Selecting “Interview” could make other stage counters appear to be zero. | The UI fetches the complete pipeline once, applies the selected filter to visible cards only, and calculates totals from all entries. |
| P0-03 | refreshStats, loadApplications and updateApplication were declared twice. JavaScript silently uses the last declaration. | Fixes in one implementation could be silently ignored by the later one; behaviour depended on source order. | Removed duplicate declarations and kept one authoritative implementation for each action. |
| P0-04 | The visible Role family filter was not in the India search schema or request payload. | Changing the dropdown had no effect. | Added category to the request schema, frontend payload and supported Freehire provider call; added a regression test. |

### P1 — Broken or incomplete job-to-application workflow

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P1-01 | The Discover source badge always said “Freehire India catalogue”. | It claimed a provider was active even when personal mode and API access were disabled. | Badge now reports the live count of configured catalogues and names them in its title; it preserves the status dot. |
| P1-02 | Pipeline entries had no notes editor despite the API already supporting notes. | Recruiter details, follow-up context and interview notes had nowhere visible to live. | Added per-application notes with save feedback and API persistence. |
| P1-03 | A user could mark an application “Applied” accidentally. | Readiness could imply a real submission had happened. | The status change asks for confirmation that the employer form was submitted. |
| P1-04 | Resume edits could be downloaded without saving the current editor state. | DOCX/PDF could contain an older version than the one shown on screen. | Export saves the current editor first; failure prevents download. “Mark reviewed” also saves before updating readiness. |
| P1-05 | Empty job results had no direct recovery action. | Users had to infer which filters to reset. | Added “Search this role across India”, which resets filters while preserving the query. |
| P1-06 | The first search defaults ignored saved candidate role/location preferences. | Every user started from generic “Business Analyst / All India” values even after completing a profile. | Search initialises from the first target role and matching preferred city, but never overwrites fields the user has edited during the current session. |
| P1-07 | The local-writer 503 was surfaced as a generic request error. | Users were not told what to check after Ollama was unavailable. | API errors now retain HTTP status; 503 guidance says to start Ollama/check the configured model and confirms fact-based drafts remain unchanged. |
| P1-08 | “Filter saved results” described the wrong dataset: the control filters all imported/discovered workspace jobs. | Users could assume it showed only pipeline-saved jobs. | Renamed to “Filter workspace jobs”. |

### P1 — Conditional UI state visibility

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P1-10 | Component CSS such as .prep-empty{display:flex} overrode the browser's native [hidden] rule. | Empty and loading panels could remain visible alongside the selected workspace even after JavaScript hid them. | Added an authoritative [hidden]{display:none!important} rule for all frontend components and regression coverage. |
| P1-11 | The topbar's full country pill and breadcrumb competed for width at 320px. | The header could extend beyond the phone viewport. | At narrow widths, the country pill is hidden and breadcrumb text is allowed to wrap within a constrained width. |

### P1 — Preparation loading-state clarity

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P1-09 | Preparation Studio initially showed its empty-state card while the selected opportunity was still being fetched. | A saved application could appear alongside an “application studio is ready” empty message, creating a confusing transition. | Added an explicit loading state; the empty state appears only when the pipeline is genuinely empty or the request fails. The Chromium test waits for the selected workspace to become visible. |

### P1 — Contextual pipeline feedback

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P1-12 | Pipeline success toasts appeared over the application card and bottom navigation. | Feedback obscured the very record the candidate was updating. | Status and note saves now show confirmations inside the relevant application row; error notifications remain available. |

### P2 — Mobile feedback visibility

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P2-09 | Fixed toast notifications sat over the bottom navigation on mobile widths. | Status feedback could obscure navigation labels and make them harder to tap. | Mobile toast placement now stays above the bottom navigation rail, with a responsive regression check. |

### P2 — Readability, consistency and accessibility

| ID | Finding | Impact | Resolution |
|---|---|---|---|
| P2-01 | Many operational labels, action buttons and helper texts used 8–9px fonts. | Dense cards were hard to scan and touch. | Added a final design-system layer: operational text is generally 11–14px; job actions use 12px text and at least 40px control height. |
| P2-02 | Mobile navigation labels fell to 8px at narrow widths. | The five destinations were difficult to identify. | Bottom navigation labels now stay at 10px with short labels and full accessible names. |
| P2-03 | Google Fonts was imported from a remote URL. | A local-first workspace depended on network availability for its preferred fonts. | Removed remote font import and uses a system-first Inter-compatible stack. |
| P2-04 | Sidebar version label said v0.10 while static assets were v0.12.0. | The visible product version was stale. | Bumped UI asset cache to 0.13.0 and sidebar label to v0.13. |
| P2-05 | Navigation did not expose an explicit active-page state to assistive technology, and there was no skip link. | Keyboard/screen-reader navigation had a weaker page model. | Added aria-current, navigation aria-controls, main-content landmark ID and a visible-on-focus skip link. |
| P2-06 | Reduced-motion CSS existed, but navigation JavaScript always requested smooth scrolling. | The JS transition ignored the user's reduced-motion preference. | showView now uses immediate scrolling when prefers-reduced-motion: reduce is active. |
| P2-07 | Provider-specific search filters were presented as universal. | Some sources do not support every filter (e.g. experience or role family). | Search helper text now explains that filters are applied where each provider supports them; the original job post remains authoritative. |
| P2-08 | Supplemental job-board links used Google site searches but were labelled as native platforms. | Users could mistake a Google search result for a direct platform query. | Supplemental labels now explicitly say “Google search · [site]”. LinkedIn, Naukri and Indeed remain native platform links. |

## Design system applied

The visual approach follows the useful baseline principles in UI Skills without importing its web app:

Chromium screenshots were inspected during this pass. That review found a serif fallback on headings after the remote font dependency was removed and an empty/loading-state collision in Preparation Studio; both have been fixed.
- Neutral page and surface colours; one primary accent per view.
- Clear type hierarchy and larger operational text.
- Sentence-case controls and labels.
- Generous spacing instead of more borders.
- No glow effects on primary actions.
- Visible focus rings and accessible names.
- Useful loading, empty and failure states.
- Reduced-motion handling.
- Local/system-first typography.

The original AutoApply navy/violet brand is retained, but gradients, shadows and decorative treatments were reduced in high-frequency controls.

## End-to-end workflow after the fixes

1. Candidate saves profile and CV.
2. Discover seeds role and city from the saved profile unless the user has edited those fields.
3. India search sends query, city, category, seniority, employment, work mode, freshness and experience settings to the backend.
4. Backend searches configured providers independently; unsupported filters remain source-specific and the UI does not imply universal coverage.
5. Imported jobs are stored locally and deduplicated by existing source identity rules.
6. User reviews a job, its eligibility evidence and resume fit.
7. User saves the role or opens its preparation workspace.
8. Preparation drafts remain editable and fact-based; Ollama is optional and a 503 leaves existing drafts intact.
9. Resume tailoring creates an application-specific version; export and “Mark reviewed” save the editor first.
10. Candidate tracks application status, recruiter/follow-up notes and opens the employer's original listing.
11. The pipeline does not mark a submission as real until the user confirms the employer form was submitted.

## Automated verification added

- GET /api/dashboard/summary exact counts and profile-completeness test, including expired Himalayas listing exclusion.
- Pipeline notes persistence and application status transition test.
- India category filter propagation regression test.
- Frontend contract tests for unique IDs, matching navigation targets, unique top-level function names, inline event-handler targets, asset versions, accessible feedback and responsive/reduced-motion rules.
- Existing API tests, provider tests, resume version/export tests and Chrome extension checks continue to run.

## Manual browser QA still required

GitHub Actions now runs a real Chromium smoke workflow, seeds a candidate and opportunity, exercises navigation/review/preparation/pipeline notes/status, checks dashboard counts and detects horizontal overflow at six viewport widths. It also captures Discover and Preparation desktop screenshots plus a Pipeline mobile screenshot as a workflow artifact.

That browser run verifies core interaction and viewport overflow, but it does not judge visual taste, Windows display scaling, keyboard-only completion or every record shape in your existing local database. Before calling this fully visually verified, manually check:

| Viewport | Required checks |
|---|---|
| 1920 × 1080 | Sidebar, dashboard hero, search controls, two-column job cards, pipeline grid and preparation layout. |
| 1366 × 768 | No clipped search filters, CTA overlap or horizontal scrolling. |
| 1024 × 768 | Tablet transitions and pipeline card layout. |
| 768 × 1024 | Five-item bottom nav labels, no content hidden behind nav, touch target spacing. |
| 390 × 844 | Single-column card actions, readable pipeline editor and form labels. |
| 320 × 700 | No horizontal overflow; bottom navigation remains understandable. |
| Keyboard only | Tab through nav, search, job actions, status select, notes, preparation and resume editor; visible focus throughout. |
| Reduced motion | Navigation should not smooth-scroll; skeleton and transitions should be effectively still. |

Also test with a real local database containing at least one entry in each pipeline status, a long job title, missing source URL, expired remote listing, and one application with notes.

## Known limitations not hidden by this release

- The app remains a local-first single-page HTML/CSS/vanilla-JS frontend backed by FastAPI; it has not been rewritten in React.
- CI captures browser screenshots and checks six viewport widths, but a human has not yet reviewed those screenshots against your actual Windows display scaling and local data.
- Provider search completeness depends on the provider APIs and user configuration.
- Role-family and advanced filters are only passed to sources that support them; the helper text now states this.
- LinkedIn, Naukri and Indeed remain direct searches unless automated access has been explicitly authorised.
- The job catalogue UI still reads a maximum of 500 local records per query; the dashboard count is exact and reports the total separately.
- The interface uses a single local browser session. Multi-user authentication, remote deployment and concurrent-user permissions remain separate architecture work.

## External guidance consulted

- UI Skills: https://github.com/ibelick/ui-skills
- UI Skills design language: https://github.com/ibelick/ui-skills/blob/main/DESIGN.md
- UI Skills publisher/agent usage guidance: https://github.com/ibelick/ui-skills/blob/main/AGENTS.md
- W3C WCAG 2.2: https://www.w3.org/TR/WCAG22/
- WAI form labels tutorial: https://www.w3.org/WAI/tutorials/forms/labels/
- WAI target size minimum: https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html


## Follow-on milestone — batch automation workflow v0.14

The separate [Batch Automation Pipeline v0.14](BATCH_AUTOMATION_PIPELINE_V0_14.md) adds local-first batch review with optional OpenAI and Google Workspace actions. It uses the existing matching and eligibility engines, requires candidate selection before saving jobs, preserves existing application statuses, and never submits an application. The ZIP's Apify LinkedIn scraper is excluded.
