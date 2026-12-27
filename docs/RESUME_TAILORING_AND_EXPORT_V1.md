# AutoApply AI — Resume Tailoring & Export v0.12

## 1. Purpose

Create a separate, role-specific resume version for each saved job application. The original uploaded PDF and its extracted text remain untouched.

The feature is intended to make an existing resume easier to align with a vacancy while avoiding invented experience or achievements.

## 2. User workflow

1. Upload a selectable-text PDF in **My profile & CV**.
2. Open a saved opportunity in **Preparation Studio**.
3. Review the CV evidence matches in the preparation area.
4. Choose **Create new tailored version**.
5. AutoApply creates the first version for that application and shows the sections in a relevance-ranked order.
6. Edit a professional summary in your own words if you want one.
7. Include/exclude sections, change a section heading, and edit the section text.
8. Save edits.
9. Download DOCX or PDF.
10. Review the exported file in Word/Google Docs/PDF viewer before submitting it.

Create another version whenever you want to try a different order or preserve a previous edit. Older versions remain available in the selector.

## 3. How tailoring works

### Input evidence
- The text extracted from the candidate's uploaded PDF.
- Job title, description and structured job skills.
- Candidate-approved skill prioritisation decisions already saved for that application.
- Confirmed contact information in the candidate profile.

### Deterministic process
1. Convert the extracted resume text into named sections using common headings such as Summary, Experience, Internships, Projects, Skills, Education, Certifications, Achievements and Leadership.
2. Preserve source paragraphs inside each section.
3. Find exact phrase matches between job skill terms and the extracted resume text.
4. Rank whole sections using skill overlap; a candidate's explicit “Prioritise in CV” decision receives additional ordering weight.
5. Keep Summary/Profile/Objective sections at the top when present.
6. Store the resulting section order as a new version linked to the current application.
7. Provide a list of matched terms, terms not found in the PDF text and section-level evidence for review.

### What it does not do
- Does not invent achievements, project descriptions, employer names, metrics, dates, qualifications or skills.
- Does not rewrite an existing bullet into a stronger claim.
- Does not automatically create a professional summary from model-generated text.
- Does not infer a skill from a job title.
- Does not mark a skill as absent from the candidate's experience merely because an exact phrase was not found in the PDF.
- Does not change the original PDF, candidate.resume_text or versions belonging to other applications.

The current release reorders complete sections only. It deliberately preserves paragraph order within each section to avoid detaching dates, employers and project titles from the right details.

## 4. Version model

Each ResumeVersion is associated with exactly one Application row and has:
- application_id
- version_number
- role_title and company
- profile header fields
- optional user-authored summary
- ordered section list (heading, paragraphs, included state, evidence matches)
- tailoring notes (matched terms, terms not found, section order and safeguards)
- SHA-256 hash of the extracted source resume text
- created_at and updated_at

Version numbers start at 1 per application. Creating a new version never overwrites an earlier version. Editing changes only the selected version.

The uploaded source resume remains the candidate's master source. If the candidate later uploads a new PDF, previously saved tailored versions remain intact and keep their original source hash.

## 5. API

| Method | Endpoint | Function |
|---|---|---|
| GET | /api/applications/{application_id}/resume-versions | List versions for one application |
| POST | /api/applications/{application_id}/resume-versions | Create a new tailored version from the current source resume |
| GET | /api/applications/{application_id}/resume-versions/{version_id} | Load a selected version |
| PUT | /api/applications/{application_id}/resume-versions/{version_id} | Save edits to summary/header/sections |
| GET | /api/applications/{application_id}/resume-versions/{version_id}/export.docx | Download Word file |
| GET | /api/applications/{application_id}/resume-versions/{version_id}/export.pdf | Download PDF |

Versions are checked against their parent application on every read, update and export. A version ID belonging to another application returns 404.

## 6. Local open-source export libraries

- python-docx creates editable Word documents.
- reportlab creates PDF documents.
- Both are installed locally from the backend requirements file. There is no paid API or hosted conversion service.

Run in the backend virtual environment:

    python -m pip install -r requirements.txt

## 7. Export layout

DOCX and PDF exports use:
- Name and confirmed contact details centred at the top.
- A restrained single-column layout.
- Clear section headings and readable body typography.
- Bullet styles for source lines that begin with bullet markers.
- Page numbers in the PDF.
- No photo, graphics-heavy columns, skill bars, invented proficiency ratings or decorative charts.

The application and version number are reflected in the downloaded filename. No hidden watermark or fabricated employer branding is added.

The export is a clean reconstruction from extracted PDF text, not a pixel-perfect clone of the original PDF's visual design. Always check page breaks, links, punctuation and dates before applying.

## 8. Database compatibility

The resume_versions table is created additively by SQLAlchemy's existing Base.metadata.create_all() startup process. No existing table or candidate/job/application data is deleted or rebuilt.

## 9. Tests

The test suite covers:
- Section extraction and relevance ordering.
- Exact matched-skill reporting.
- Source paragraph preservation.
- Creation of version 1 and subsequent version history.
- Version numbering scoped per application.
- Refusal to access a version through another application's URL.
- Editing and persistence of summary/sections.
- Valid DOCX ZIP output and PDF signature.
- The original extracted resume text remaining unchanged.
- Missing-resume validation.

## 10. Current limitations and future improvements

Current:
- PDF input only, requiring selectable text.
- First-pass section detection uses common heading names.
- Relevance ordering is deterministic keyword matching, not semantic understanding.
- Whole-section reordering only; bullets are not moved independently.
- Summary is blank unless the candidate writes it.
- The output is a clean rebuilt one-column resume, not the original document's exact design.

Future:
1. DOCX resume input and original source-document parsing.
2. Candidate-reviewed bullet-level reordering while preserving employer/date grouping.
3. Suggested bullet edits with exact source evidence and explicit accept/edit/reject decisions.
4. Multiple ATS-friendly visual themes and font choices.
5. Version comparison between original and tailored copies.
6. Optional PDF/DOCX section quality checks.
