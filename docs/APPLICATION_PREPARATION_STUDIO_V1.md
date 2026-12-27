# AutoApply AI — Application Preparation Studio v0.10

**Implementation branch:** \`feature/application-preparation-studio\`  
**Primary user:** Student, graduate or early-career job seeker in India  
**Purpose:** Convert a saved opportunity into a reviewed set of application materials and an explicit readiness checklist.

---

## 1. Product intent

The Preparation Studio connects job discovery to actual application work. A candidate starts from a saved job, prepares materials for that specific employer and role, reviews each draft, and then opens the employer's source application page.

The Studio is a preparation assistant, not an unattended application bot. It does not transmit application answers to an employer, upload a resume, click a final submit button or claim an application was submitted.

The guiding principle is:

**Automate the preparation work; keep the candidate in control of claims and submission.**

## 2. Primary user flow

1. Discover a role in the India-first job search.
2. Click **Prepare application** on the job card. AutoApply creates a Saved pipeline entry or opens the existing entry if it is already tracked.
3. The Studio opens with that application selected.
4. Generate draft materials from the saved candidate profile and (if uploaded) the parsed resume.
5. Review exact resume excerpts that match job skills. Mark each excerpt as Review later, Prioritise in CV or Do not use.
6. Edit the cover-letter draft and common application answers.
7. Save drafts. They persist against that application.
8. Complete the readiness checklist.
9. Open the source listing and use the preview-first Chrome extension for supported empty profile fields.
10. Manually verify every field, attachment and answer, then submit on the employer's website.
11. Update the application pipeline to Applied only after the candidate has actually submitted.

A candidate can also open the Studio from an existing row in the Application Pipeline and choose a different saved opportunity using the selector.

---

## 3. Studio work areas

### 3.1 Selected opportunity

Display the role title, company, location, source and current pipeline status. Keep the source link provenance clear:
- Prefer a direct source URL when the provider supplied one.
- If the free catalogue only supplies an aggregator redirect, label it **Open via Freehire**.
- Never label a redirect as a direct employer application URL.

### 3.2 CV alignment — exact evidence, not invented bullets

The first version uses deterministic, evidence-backed phrase matching.

Input:
- Candidate's existing parsed resume text.
- The job's structured skills, where present.
- Recognised skills extracted from the job description.

For each job skill:
- Search the candidate's resume text for the term.
- Return the original sentence or bullet as an evidence quote.
- Show the associated requirement and a suggested action: consider moving the existing evidence closer to the top of the CV.
- Let the candidate mark the evidence Review later, Prioritise in CV or Do not use.

If no matching phrase is found, list the skill under **Not found in this CV**. This does not mean the candidate lacks the skill; it only means that the uploaded resume did not provide a matching text excerpt.

The first release does not rewrite the PDF or fabricate a new achievement bullet. It prepares a transparent CV-tailoring checklist that can guide the candidate's own edits.

### 3.3 Cover-letter draft

The initial draft is based on facts already saved in the candidate profile:
- Name.
- Education.
- Graduation year.
- Self-declared skills.
- Exact resume excerpts where available.
- Role title and company from the saved job.

The draft is editable and stored locally against the application. It can be copied or downloaded as a plain-text file and should be personalised before use. It must not invent revenue metrics, project outcomes, employers, job titles, responsibilities or years of experience.

When the user explicitly clicks **Regenerate drafts**, the current cover letter and answers are replaced. A normal generate request preserves existing drafts.

### 3.4 Application-answer drafts

The first release generates editable starting points for:
- Tell us about yourself.
- Why are you interested in this role?
- What relevant skills and experience would you bring?

Each answer carries a small evidence field showing which profile facts or resume excerpts informed it, and can be copied individually for employer forms. Custom questions such as notice period, salary expectations, work authorisation, backlogs, relocation or availability are not guessed. The candidate must answer those personally.

### 3.5 Readiness checklist

The checklist combines automatically verifiable conditions and candidate confirmations.

Automatically derived:
- Candidate profile essentials are saved.
- A readable resume has been uploaded.
- Pipeline status has progressed to Applied/Assessment/Interview/Offer.

Candidate-confirmed:
- Role requirements reviewed.
- CV evidence suggestions reviewed.
- Cover letter reviewed and edited.
- Application answers reviewed.
- Original employer/source listing opened.

The readiness percentage is a checklist completion indicator only. It is not an eligibility assessment, hiring probability or proof that an application has been submitted.

---

## 4. Persistence and API contract

Preparation data is linked one-to-one with an existing Application pipeline row through the \`application_preparations\` table. The new table is created additively; existing candidate, job, application and demo-submission tables are not deleted or rebuilt.

### Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | \`/api/applications/{application_id}/preparation\` | Load or initialise the preparation workspace |
| POST | \`/api/applications/{application_id}/preparation/generate\` | Generate evidence-backed first drafts |
| PUT | \`/api/applications/{application_id}/preparation\` | Save cover letter, answer edits, evidence decisions and checklist flags |

### Data stored per application

- Editable cover-letter draft.
- Resume evidence suggestions with stable IDs, original quotes and candidate decisions.
- Skills not found in the uploaded resume text.
- Editable application answers and the evidence used to seed them.
- Candidate-confirmed review flags.
- Draft generation timestamp and last update timestamp.

The endpoint does not expose the full resume text. It returns only the evidence snippets needed to review the current application materials.

### Safe regeneration

- \`regenerate=false\` is the default.
- If a cover-letter draft already exists, the existing cover letter and answers are returned unchanged.
- \`regenerate=true\` is required to replace existing generated drafts.
- Existing resume-evidence decisions are preserved for matching evidence IDs.
- Review flags for newly regenerated material are reset so the candidate reviews the new wording.

### Validation

- Cover-letter draft capped at 12,000 characters.
- Each answer capped at 8,000 characters.
- A bounded number of answers and resume-suggestion decisions.
- Checklist updates accept only known user-review flags.
- Suggestion decisions accept only \`pending\`, \`prioritise\` or \`ignore\`.
- Unknown application IDs return 404.

---

## 5. Chrome extension handoff

The existing Manifest V3 extension remains a separate, user-triggered tool.

Supported current behaviour:
- Requests a limited candidate-profile payload only after the user chooses Preview.
- Detects a conservative set of common profile text fields.
- Shows detected values before filling.
- Fills only selected, recognised, empty text inputs and textareas.
- Never overwrites populated fields.
- Excludes passwords, files, hidden fields, checkboxes, radio buttons and submit controls.
- Provides Undo for fields that have not subsequently changed.
- Does not click Submit.

The Studio's cover letter and custom answers are not automatically injected into application forms in this version. The candidate copies and pastes the reviewed material where needed. ATS-specific field mapping and custom-question support remain future work.

---

## 6. Known limitations

1. Resume evidence matching is deterministic keyword/phrase matching, not semantic understanding.
2. A missing phrase in a resume is not proof the candidate lacks the skill.
3. The cover letter is a structured template, not a fully personalised generative writing model.
4. Application answers are generic first drafts and need candidate edits.
5. Only three common application questions are generated initially.
6. The Studio does not export a rewritten PDF resume. It identifies existing evidence to prioritise.
7. The first version stores one working draft per application, not a full document version history.
8. There is no employer-side submission API. Submission remains on the employer's own website.

These limitations must be stated in the product UI and documentation rather than hidden behind “AI” language.

---

## 7. Tests and acceptance criteria

### Backend tests
- Generates a cover letter from candidate profile facts.
- Extracts exact resume evidence quotes for job skills.
- Lists skills without resume evidence without claiming the candidate lacks them.
- Supports profile-based drafts without a resume while indicating CV evidence is unavailable.
- Preserves edited drafts when generate is called without explicit regeneration.
- Replaces drafts only when \`regenerate=true\`.
- Persists editable answers, suggestion decisions and checklist flags.
- Rejects unknown checklist flags.
- Returns 404 for unknown application IDs.

### Front-end acceptance
- A job card can open the Preparation Studio and create or reuse a single pipeline entry.
- A pipeline row can reopen the same saved preparation record.
- The selected role and company remain visible in the Studio.
- Draft generation has loading and error feedback.
- Cover letter and application answers can be edited and saved.
- Resume evidence decisions persist after leaving and reopening the Studio.
- Checklist percentage updates from stored conditions and user confirmations.
- Regeneration asks for explicit confirmation.
- Opening the source marks the source-review item; it never marks the application as submitted.
- The extension handoff accurately describes supported profile fields only.

### Safety / product guardrails
- Never invent candidate qualifications, experience or achievements.
- Never fabricate numbers or outcomes.
- Never assume notice period, salary, work authorisation, backlog status or availability.
- Never send drafts or candidate data to an employer automatically.
- Never mark an application as Applied until the candidate has confirmed submission through the pipeline status.
- The candidate reviews and submits every real application.

---

## 8. Next iterations

Recommended sequence after this MVP:
1. Candidate-approved resume versioning and export of an edited DOCX/PDF.
2. Stronger evidence extraction that keeps each suggestion linked to a specific resume section and job requirement.
3. ATS-aware extension mappings and safe custom-answer suggestions.
4. Question library for role-specific behavioural and technical application questions.
5. Application deadline/follow-up reminders.
6. Optional user-controlled email drafts for recruiter follow-ups.

Build each increment independently and preserve the evidence and user-confirmation rules above.
