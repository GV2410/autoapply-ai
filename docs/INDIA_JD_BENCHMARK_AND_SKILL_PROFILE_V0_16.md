# v0.16 — Candidate Skill Evidence Profile and India JD benchmark

## Candidate-owned skill records

AutoApply's built-in skill catalogue remains shared, deterministic and read-only. Candidate-defined skills are stored in a separate CandidateSkill table scoped to a candidate. A record contains:

- Canonical skill name and user-provided aliases.
- Category (analytics, data engineering, cloud/DevOps, programming, ML/AI, finance, business or other).
- Proficiency (Learning, Beginner, Intermediate or Advanced).
- Evidence type (self-reported, coursework, project, internship, freelance, self-study or work) and optional candidate note.

Endpoints: GET/POST /api/candidate/skills, PUT/DELETE /api/candidate/skills/{skill_id}. CRUD operations require a saved candidate profile. Names and aliases are case-insensitively checked against built-in terms and existing custom terms to prevent collisions.

Candidate custom names and aliases are passed as an additional per-candidate dictionary to JD analysis and scoring; they never mutate the shared built-in catalogue. This keeps custom terminology local to the candidate and avoids one user's synonyms changing another user's results.

A custom skill at Beginner, Intermediate or Advanced proficiency can be included as a candidate-declared skill for matching. A skill marked Learning is returned in developing_skills, not matched_skills, and does not increase the skill-match numerator. Evidence type/note is displayed as candidate-provided context, not as an independently verified credential.

Custom aliases are also used for exact CV evidence lookup. For example, a profile skill named Dataiku with alias Dataiku DSS can be supported by a CV sentence that contains Dataiku DSS; the stored quote is the exact source sentence and is not rewritten.

## Synthetic benchmark

Fixture: backend/tests/fixtures/india_jd_benchmark.json (dataset version 0.1.0, 20 cases). Every posting is original synthetic text. Nothing is copied from employer websites or job boards.

Coverage includes graduate/fresher examples from business analysis, data analytics, finance, investment research, actuarial work, operations, marketing/HR reporting, product analytics, data engineering, cloud support/DevOps, ML/NLP and software engineering/QA.

Gold labels include recognised skills, CGPA and scale, graduation-year batches, explicit degree levels, disciplines and selected unknown technical terms. Ambiguous statements such as 'Degree in Economics' deliberately have no expected degree level: they do not justify assuming an undergraduate or postgraduate qualification.

### Metrics and commands

Run from the backend directory:

```powershell
python scripts/evaluate_india_jd_benchmark.py
pytest -q
```

The evaluator reports:
- Skill extraction precision, recall and F1.
- Detection precision/recall for unknown requirements in labelled skill lists.
- Exact CGPA threshold plus grading-scale accuracy.
- Exact graduation-year extraction accuracy.
- Degree-level recall on cases where the synthetic JD explicitly states a level.

CI runs the evaluator after pytest so the metric JSON appears in the action log, then runs extension validation and the Chromium smoke test. Tests enforce minimum thresholds so regressions are caught as the dictionary evolves.

### Interpretation limits

This is an authored regression set designed to catch deterministic parsing mistakes. It is small, English-language and not statistically representative of Indian vacancies. It does not measure ranking quality, employer eligibility accuracy, multilingual descriptions, PDF extraction quality or performance on live job boards. High benchmark scores do not establish real-world accuracy.

A stronger future evaluation would use a separately sourced, permissioned and human-annotated sample with source/date metadata, annotator agreement, train/test separation and a blind holdout. Until then the product must keep the warning to inspect the original employer JD.

## Research references

- SkillNER (MIT): https://github.com/AnasAito/SkillNER — useful rule-based extraction and skill normalization reference; its documented setup uses spaCy en_core_web_lg, which is intentionally not added as an AutoApply default dependency.
- ESCO: https://esco.ec.europa.eu/en/about-esco/what-esco — a structured occupations/skills classification with machine-readable services. It is useful as a taxonomy reference, but its European labour-market context should not silently determine Indian eligibility.
- India's NCO-2015: https://dge.gov.in/dge/nco-2015 — a local occupation-classification reference for future India-specific role/skill mapping. Any imported mappings should retain source/version metadata and be reviewed before changing match scores.

## Cost and privacy

Custom skill profile CRUD, candidate-specific matching, synthetic benchmark evaluation and local batch review run locally and require no OpenAI, Google or other paid API. Skill records are stored in the local application database. Notes are user-entered and should not include confidential third-party or employer data.

## Initial CI baseline — 29 December 2026

On the 20-case authored fixture, the v0.16 CI run reported:

- Recognised skills: 118 true positives, 5 false positives, 1 false negative; precision 95.93%, recall 99.16%, F1 97.52%.
- Unparsed terms within labelled skills/tool lists: 3 true positives, 0 false positives, 0 false negatives; precision 100%, recall 100%, F1 100%. This metric has only three gold unknown terms in the current fixture.
- CGPA threshold and scale: 7/7 exact (100%).
- Graduation-year batches: 19/19 exact (100%).
- Explicit degree levels: 14/14 found (100%).

These figures are a baseline for this synthetic fixture, not estimates of expected production accuracy. In particular, 100% on three unknown terms is a very small denominator and should not be presented as generalised model performance. CI currently enforces minimum precision/recall gates, but the fixture should be expanded and independently labelled before relying on it as a broad quality benchmark.
