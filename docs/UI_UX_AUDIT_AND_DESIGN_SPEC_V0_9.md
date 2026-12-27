# AutoApply AI — UI/UX Audit & Design Specification v0.9

**Status:** Implemented in `feature/ui-ux-refinement-v09`  
**Reference screen:** Discover jobs, 1920 × 1080 desktop screenshot supplied on 27 December 2026  
**Product:** Local-first, India-first job discovery and application copilot  
**Design objective:** Replace the compressed, form-heavy dashboard with a readable, confident career workspace that guides a candidate from discovery to a reviewed application.

---

## 1. Executive design decision

The v0.8 screen had a coherent visual direction, but it was not production-ready. Its most visible problem was scale: the palette and card style looked polished, while most operational text was rendered at 8–12px. Controls were short, labels were faint, and five filters were forced into one row. The result felt like a miniature admin panel rather than a primary job-search workspace.

The v0.9 refinement keeps the existing visual identity—deep navy navigation, warm white canvas, violet actions and restrained mint status accents—but increases the typography, component dimensions, whitespace and responsive clarity.

**Design principle: the candidate's next decision must be more visually prominent than metadata about the system.**

The main workflow is:

1. Search for a role and location.
2. Refine with a small set of legible filters.
3. Review a vacancy and its source.
4. Understand fit and eligibility.
5. Save the vacancy to the application pipeline.
6. Prepare materials and complete the employer's application with the candidate in control.

---

## 2. Screenshot audit: v0.8 problems

| Area | Observed issue | Why it hurts usability | v0.9 decision |
|---|---|---|---|
| Overall typography | Many labels, helper texts and metadata are 8–10px; body text is commonly 9–12px | Hard to scan at normal desktop viewing distance; weak hierarchy | Establish a larger type scale: 12px minimum for secondary operational text, 14–15px body |
| Hero heading | Maximum heading size was 42px | The product's main purpose did not dominate the page | Hero heading scales to 42–58px depending on viewport |
| Sidebar | Navigation labels and supporting copy were small | Navigation looked decorative rather than functional | Increase labels to 14px, icons to 21px and active row height to 49px |
| Search panel | Search inputs were 50px, filter controls 39px | Primary task felt compressed | Primary search controls 58px; filter controls 48px |
| Filter density | Five filters were squeezed into one line | Labels and values had little breathing room | Three-column desktop grid, two rows; two columns on mobile |
| Status metrics | Numbers and labels were understated | Workspace state was difficult to understand at a glance | 25px figures, 12px captions and 88px metric cards |
| Results hierarchy | Job title, source, metadata and description had similar visual weight | The actual role could be lost in the detail | Strong role title, quieter company/source, compact metadata chips and readable description |
| Review action | Multiple actions created a noisy row | Too many choices before understanding a role | One primary “Review role” action; save and source-open actions remain secondary |
| Tablet navigation | Sidebar collapsed to an icon-only strip | Labels disappeared and navigation became ambiguous | Labelled four-item bottom navigation at widths ≤880px |
| Profile information | Profile editor competed with job search on the same view | Job discovery and personal data entry competed for attention | Dedicated Profile & CV workspace |
| Integrations | Provider setup and manual tools were mixed into discovery | The main task was interrupted by advanced configuration | Dedicated Sources & tools view; advanced/manual tools remain inside a disclosure panel |
| Content quality | Job feeds can return HTML fragments | Raw tags harm readability and trust | Sanitize on import and again at API serialization for legacy rows |
| Metric wording | “Applications started” was broader than the underlying status count | Users could misunderstand what the number represented | Label as “Active applications”; call profile percentage “Profile completeness” |

### Visual priority order

The screen should read in this order:

1. What page am I on?
2. What role can I search?
3. Where should I search?
4. What filters am I using?
5. What vacancies did I find?
6. What is my next action?

Source diagnostics, advanced adapters, CSV import and manual entry must not compete with the first five questions.

---

## 3. Design principles

### 3.1 Clear before clever
Use familiar navigation labels and predictable controls. A small amount of personality belongs in typography, colour and micro-interaction—not in unfamiliar interaction patterns.

### 3.2 Readable at normal zoom
The default 1920 × 1080 desktop experience must not depend on browser zoom. Secondary copy should remain comfortably readable. Do not use 8–9px text for any content users need to interpret.

### 3.3 One primary action per context
The Discover view prioritises Search jobs. A vacancy card prioritises Review role. The pipeline prioritises updating application status. Do not make every button look equally important.

### 3.4 Evidence before recommendation
Recommendations must show the underlying information used. An inferred CGPA, graduation year, experience requirement or employer condition must never silently become a hard eligibility rule.

### 3.5 Progressive disclosure
Show common tasks first. Keep source setup, manual entry, CSV import and optional JobSpy configuration in Sources & tools or a clearly labelled advanced section.

### 3.6 User remains in control
AutoApply may discover, explain, draft and pre-fill supported fields. The candidate reviews the employer's original listing and submits the real application personally.

---

## 4. Visual identity and design tokens

### 4.1 Colour palette

| Token | Value | Usage |
|---|---|---|
| App canvas | `#F3F5FA` | Main page background |
| Surface | `#FFFFFF` | Cards, search panel, inputs |
| Soft surface | `#F8F9FD` | Empty states and secondary sections |
| Primary ink | `#172238` | Main headings and high-priority text |
| Secondary ink | `#526079` | Body and supporting copy |
| Muted text | `#718098` | Metadata and helper text |
| Border | `#E7EAF2` | Surface separation |
| Sidebar | `#10192C` | Primary navigation |
| Sidebar raised | `#1B2942` | Active and highlighted navigation |
| Primary violet | `#7068EE` | Primary CTA and selected state |
| Violet dark | `#5A54D8` | Hover/pressed CTA |
| Violet soft | `#EFEFFF` | Soft emphasis and tags |
| Success mint | `#24A889` | Success/connected status |
| Warning amber | `#B87925` | Needs review and warnings |
| Error red | `#CC5C68` | Errors and validation |

Use colour semantically. A violet button means primary action; mint means connected/success; amber means review required; red means an error or negative outcome. Do not colour every card.

### 4.2 Typography

The interface uses Manrope for display/headline moments and DM Sans/system UI for operational text.

| Role | Desktop target | Mobile target | Usage |
|---|---:|---:|---|
| Hero heading | 42–58px | 36–46px | Discover page headline |
| Page heading | 42–52px | 34–42px | Pipeline/Profile/Sources headings |
| Section heading | 22–23px | 19–21px | Search panel and results headings |
| Card heading | 16–18px | 15–17px | Job title and card titles |
| Body | 14–15px | 13–14px | Paragraphs and descriptions |
| Form label | 12px | 12px | Field labels |
| Control text | 13–15px | 12–14px | Select/input values |
| Metadata | 11–12px | 10–11px | Source, location and date |
| Small annotation | 10px minimum | 10px minimum | Confidence, helper annotation only |

**Do not use text below 10px for meaningful content.** If information cannot fit, wrap it or progressively disclose it; do not shrink it.

### 4.3 Spacing scale

Use a consistent spacing rhythm:

- 6px: icon/text micro-gap.
- 10px: compact inline gap.
- 14px: control-to-control gap.
- 18px: standard card padding increment.
- 24px: section separation.
- 30px: large component padding.
- 38px: major page-section separation.

Prefer consistent spacing over arbitrary margins.

### 4.4 Shape and elevation

- Inputs: 8–12px radius.
- Buttons: 9–11px radius.
- Job cards: 14–16px radius.
- Large panels: 16–19px radius.
- Borders: 1px, low contrast.
- Shadows: subtle, only to lift important surfaces; avoid heavy glassmorphism and neon effects.

---

## 5. Application shell

### Desktop

- Sidebar: approximately 268px wide.
- Sidebar is fixed and retains the four named destinations.
- Top bar: 76px high.
- Main content maximum width: 1780px.
- Main horizontal padding: responsive 28–68px.
- The main content should expand with the workspace; do not leave a large unused right gutter on wide displays.

### Sidebar navigation

1. Discover jobs
2. Application pipeline
3. My profile & CV
4. Sources & tools

The active destination uses a raised navy panel and a violet accent. Other entries stay readable in muted slate. Use labels, not icons alone, as the primary navigation signal.

### Tablet and mobile

At widths ≤880px:
- Navigation becomes a fixed, labelled bottom bar.
- Four equally weighted destinations remain visible.
- Sidebar-only brand copy, promotional note and footer are hidden.
- Workspace bottom padding prevents page content from being obscured by the navigation.

At widths ≤650px:
- Main content padding reduces to 14–16px.
- Search inputs stack vertically.
- Filters use two columns; narrow phones use one column.
- Job cards become one column.
- Profile and source cards stack.
- Keep labels visible; do not use icon-only actions without an accessible name.

---

## 6. Discover jobs view

### 6.1 Hero

Purpose: establish the task without wasting vertical space.

Required elements:
- Eyebrow: “YOUR CAREER RADAR”.
- Strong two-line title.
- One sentence describing the value.
- Small live-workspace status on the right at wide widths.

The hero should be visually dominant but must not push the search panel below the first screen unnecessarily.

### 6.2 Workspace metrics

Four metrics:
- Jobs in workspace.
- Saved opportunities.
- Active applications.
- Profile completeness.

Metric values use 25px desktop type and a 12px label. Each metric has one restrained icon and a softly tinted background.

Definitions:
- **Jobs in workspace:** number of job records returned by the current jobs API scope.
- **Saved opportunities:** pipeline entries with status “Saved”.
- **Active applications:** entries in Applied, Assessment, Interview or Offer.
- **Profile completeness:** completion of the defined core profile fields. It is not a resume-quality score and must not imply that the uploaded CV has been reviewed.

If metrics cannot load, show an unavailable state instead of fabricated zeros.

### 6.3 Primary search panel

The primary search panel contains:
- Role/skill/company query.
- All India or one city.
- Search jobs CTA.
- Role family.
- Employment type.
- Work mode.
- Freshness.
- Experience ceiling.
- Fresher-friendly toggle.
- Search feedback/result summary.

The search panel is the most prominent functional surface on the Discover view.

#### Desktop arrangement

Primary row:
- Role field receives the greatest width.
- City field receives enough width for Indian city names.
- Search button has a stable width and strong visual prominence.

Filter area:
- Three columns per row on desktop.
- Two rows for five filters.
- Equal control heights and labels above controls.
- No filter text clipped or shrunk to fit.

Mobile:
- Query, city and button stack.
- Two filter columns; one column below 390px.

#### Default values

- Location: All India.
- Role family: All categories.
- Employment: Full-time + Internship.
- Work mode: Any mode.
- Freshness: Past 30 days.
- Experience: Up to 2 years.
- Fresher-friendly: On.

Defaults are starting points, not an assertion that every returned role is suitable for a fresher. Listings with missing experience data must remain labelled as unconfirmed.

#### Search states

- Idle: “Search jobs”.
- Loading: disabled button with visible spinner and “Searching…”.
- Success: count of returned, new and duplicate jobs; catalogue total where available.
- Empty: clear guidance to broaden filters or search a different title.
- Error: provider/configuration message in an accessible feedback region.
- Pagination: current page indicator; previous/next controls disabled where no page exists.

Do not present “no jobs found” as “no jobs exist in India.” It means only that the provider returned no matches for those filters.

### 6.4 Results toolbar

- “Opportunities” heading and result count.
- Search within saved workspace records.
- Location filter.
- Refresh action.

The toolbar should be secondary to the primary search, but clear enough to refine existing saved records.

### 6.5 Job cards

Each job card should display the information in this order:

1. Role title.
2. Company and source.
3. Posted/observed date label if supplied.
4. Location, work mode, employment type and seniority as metadata chips.
5. Key skills, if supplied.
6. Readable description preview (three-line equivalent or ~230 characters).
7. Expandable full description.
8. Primary action: Review role.
9. Secondary action: Save role.
10. Source/application link.

Use a stable company monogram when no company logo is available. Do not fabricate company logos or employer ratings.

#### Source-link clarity

- Freehire redirect: label “Open via Freehire”.
- Direct employer URL: label “Open employer listing”.
- Original source URL: secondary “Source” link only when it differs from the application link.
- Missing URL: say that the source did not provide a usable link; do not render a dead button.

#### Description rendering

Job descriptions are untrusted external content:
- Convert HTML to readable plain text before display.
- Escape text inserted into HTML.
- Do not render provider-supplied HTML as markup.
- Preserve paragraphs, bullets and readable whitespace.
- Existing local records must be sanitised at API serialization so users do not need to delete and re-import old listings.

---

## 7. Review role — job intelligence workflow

The card's primary action is **Review role**.

A single action should coordinate three read-only assessments:
1. Job-description analysis.
2. Eligibility Passport check.
3. Resume compatibility check.

### Review result hierarchy

1. A concise recommendation:
   - Prioritise this opportunity.
   - Potential fit — review skill gaps.
   - A few details need confirmation.
   - Resolve a possible eligibility mismatch.
   - Requirements not fully structured.
2. Resume compatibility score, where a resume is available.
3. Eligibility status and explanation.
4. Extracted role requirements.
5. Evidence text supporting the extracted facts.
6. Optional “Use detected criteria” action.
7. Cover-letter draft action.
8. Disclaimer explaining the result is a decision aid, not a hiring probability.

### Extraction safeguards

- Recognise only supported patterns.
- Show the original wording for each extracted criterion.
- Do not infer a CGPA scale when the scale is absent.
- Do not convert grading scales automatically.
- Do not infer backlog, work authorisation, age, salary or years of candidate experience.
- Keep ambiguous criteria unconfirmed.
- Never overwrite manually entered eligibility criteria.
- Ask for explicit candidate confirmation before persisting detected criteria.

The first implementation is deterministic phrase/rule extraction. It is not represented as an LLM or a fully accurate understanding of every job description.

---

## 8. Application pipeline

The pipeline is a separate workspace, not a second job-search page.

Supported statuses:
- Saved
- Applied
- Assessment
- Interview
- Offer
- Rejected
- Withdrawn

Required behaviour:
- A job may be saved only once per candidate pipeline.
- Repeated “Save role” actions are idempotent and explain that the listing is already tracked.
- Status changes persist to the API.
- Status dropdowns expose only supported states.
- Pipeline metrics are calculated from the entire unfiltered dataset, even when a status filter is active.
- Opening a source link must use a validated HTTP(S) URL.
- Application submission is never performed automatically by the pipeline.

Future workflow:
- Add a notes field per pipeline record.
- Allow a candidate to set follow-up dates.
- Export the pipeline to CSV.
- Add interview/assessment event reminders.
- Preserve a status change history rather than only the latest value.

---

## 9. Profile & CV workspace

The profile is a focused form, not part of the job-search panel.

Groups:
- Personal details.
- Target roles and locations.
- Education and Eligibility Passport.
- Skills and professional links.
- Resume upload and extraction feedback.

Form rules:
- Labels remain visible above fields.
- Use explicit optional markers for CGPA and grading scale.
- Validate numeric CGPA against the declared scale.
- Save action returns inline feedback, not only a browser alert.
- Resume upload shows readable progress and a clear result.
- Do not mark a profile as 100% complete if core required fields are missing.
- Distinguish “profile completeness” from “resume successfully uploaded”.

---

## 10. Sources & tools workspace

Purpose: keep advanced provider setup away from the main discovery task.

Sections:
- Connector status.
- Google Jobs / SerpApi (optional API key).
- Native searches: LinkedIn, Naukri, Indeed India and other search links.
- Advanced integrations: Greenhouse, Lever, Ashby public boards.
- Manual job entry and CSV import.
- JobSpy only when separately installed, explicitly allowlisted and permitted.

Never imply an aggregator/search link is the same as a direct employer ATS connection. Display source provenance on the vacancy card.

Provider-specific licence and access rules must be respected. No proxy rotation, CAPTCHA bypass, login bypass or unattended application submission.

---

## 11. Interaction and feedback standards

- Buttons have idle, hover, focus-visible, disabled and loading states.
- Form actions return inline success/error feedback.
- Errors should identify the action that failed and a useful next step.
- Avoid browser `alert()` for normal success states.
- Toasts are reserved for concise confirmation; critical validation errors remain next to the relevant field.
- A keyboard user can reach every control and see a visible focus outline.
- Enter in the job-query field runs search.
- The search CTA disables during a request to prevent accidental duplicate submissions.
- Empty states explain what to do next.
- Do not leave inactive buttons that look enabled.

---

## 12. Accessibility requirements

Target WCAG 2.1 AA practices for the core workflow:
- Text/background contrast should be checked for normal-size copy.
- Use semantic headings in a logical hierarchy.
- Every input has an associated visible or screen-reader label.
- Navigation buttons include accessible names.
- Colour is not the only way status is conveyed.
- Focus is visible and not clipped.
- Live status messages use `aria-live` or role=status.
- Controls are large enough for pointer use; primary controls target at least 44px height.
- Reduced-motion preferences are honoured.
- Mobile navigation labels remain visible.

---

## 13. Responsive breakpoints

| Range | Layout |
|---|---|
| ≥1200px | Full left sidebar, wide main content, two-column job results |
| 881–1199px | Narrower sidebar, reduced page padding, three-column filter layout |
| 651–880px | Full-width workspace, labelled fixed bottom navigation, one-column job cards |
| ≤650px | Stacked search controls, two-column filters, stacked profile/source cards |
| ≤390px | Single-column filters and compact stat cards |

Test at 1920×1080, 1440×900, 1024×768, 768×1024, 390×844 and 360×800.

---

## 14. v0.9 implementation changes

- Added a typography and spacing refinement layer to the stylesheet.
- Increased desktop body copy, navigation labels, search controls, metric cards, result headings, job card titles and descriptions.
- Reflowed the filter group into three columns/two rows on desktop.
- Changed tablet/mobile navigation from a narrow icon-only rail to a labelled bottom bar.
- Increased profile form and source integration controls.
- Added stronger visible focus states and improved interactive control sizing.
- Updated the stylesheet/script cache version to v0.9.
- Changed metric wording to “Active applications” and “Profile completeness”.
- Kept the existing API and application workflow unchanged in this design-only refinement.

---

## 15. Definition of done / visual QA checklist

### Desktop
- [ ] At 1920×1080, hero headline is clearly readable without browser zoom.
- [ ] Search query, city and Search jobs button are the first obvious action group.
- [ ] All five filters are comfortably readable and do not clip.
- [ ] Body text and helper text are not miniature.
- [ ] Result titles dominate company/source metadata.
- [ ] No unexpected horizontal scroll.
- [ ] Right-side content does not feel squeezed by excessive page margins.

### Tablet and mobile
- [ ] Bottom navigation shows all four labels.
- [ ] No content is hidden behind bottom navigation.
- [ ] Search fields stack without horizontal overflow.
- [ ] Filter labels and values remain legible.
- [ ] Job cards are one column and actions wrap naturally.
- [ ] Profile/source views become one column.

### Functional
- [ ] Search shows loading, success, empty and error states.
- [ ] Search request still reaches the India-first backend endpoint.
- [ ] Job cards show clean descriptions and correct source labels.
- [ ] Review role works with and without an uploaded resume.
- [ ] Save role cannot create duplicate pipeline rows.
- [ ] Status changes persist.
- [ ] Profile save and resume upload show inline feedback.
- [ ] Existing SQLite records remain intact.

### Engineering
- [ ] Dashboard JavaScript passes `node --check`.
- [ ] Python tests pass.
- [ ] Chrome extension JavaScript and manifest checks pass.
- [ ] No provider secrets are exposed in frontend status responses.
- [ ] No new paid dependency is introduced for the local UI.

---

## 16. Future design/product backlog

Not included in this visual refinement:
1. A dedicated opportunity detail drawer with full job description, employer provenance and review summary.
2. A multi-source search orchestrator that merges results from permitted catalogue/ATS sources and deduplicates across them.
3. Candidate-approved resume tailoring with per-bullet evidence and version history.
4. Application Preparation Studio with editable cover letters and application-answer drafts.
5. Interview and follow-up calendar.
6. ATS-specific Chrome-extension field dictionaries and per-site regression tests.
7. Salary, job freshness and application URL health signals when reliable source data exists.

These should be built as separate increments with their own acceptance criteria, rather than continuing to add more controls to the Discover page.

---

## 17. Product quality guardrails

- Never invent candidate experience, achievements, grades or eligibility facts.
- Never treat a heuristic compatibility score as a probability of being hired.
- Keep job-source licence conditions visible and enforceable.
- Preserve original employer/application URLs where providers supply them.
- Show when a listing uses an aggregator redirect.
- Keep user confirmation between analysis and any application submission.
- Keep local-first operation available for personal testing.
