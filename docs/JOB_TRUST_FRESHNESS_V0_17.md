# Job Trust & Freshness Intelligence — v0.17

## What a job card reports

Each job card includes a collapsed Trust & freshness panel with:
- Feed provenance: public ATS feed, aggregator/catalogue, remote-job API, manually added/imported, or unknown.
- Employer-provided posting date, only when the provider supplied one.
- Provider-reported update date, when available.
- First-seen time in AutoApply and last observation from a provider search.
- Source-provided repost history, with repost counts incremented only for a same-source posting date at least seven days newer than the stored posting date.
- Content-change timestamp and alternate source/provider URLs where duplicate evidence is strong enough to safely link records.
- Rule-based review signals, with explanation and severity.

## Signals and interpretation

Current wording signals include job-related payment/deposit requests, requests to share identity or financial data, personal email domains, WhatsApp/Telegram contact instructions, shortened URLs, very short descriptions and missing application URLs. Payment and sensitive-data negation is scoped clause-by-clause so a harmless 'no application fee' clause cannot suppress a separate request for a training deposit.

These are review prompts, not a scam verdict, probability estimate or employer-verification result. No obvious signals does not mean that the vacancy is genuine. The system does not follow redirects, probe application URLs, upload resumes to unknown domains, contact recruiters or submit applications.

The feature links to India's National Career Service job-fraud advisory. That advisory discusses warning patterns such as demands for recruitment-related payments and requests for sensitive personal/banking information. AutoApply's rules do not capture every case; users should read the official guidance and verify independently.

## Freshness data semantics

- `posted_at`: provider/employer-supplied posting timestamp. If absent, the report says the posting date was not supplied.
- `source_updated_at`: provider-reported update timestamp, distinct from posted_at. For Himalayas, `pubDate` is an update timestamp, not an original employer posting date.
- `first_seen_at`: first time AutoApply persisted the listing. Legacy rows are backfilled from their original `created_at` timestamp.
- `last_seen_at`: most recent successful provider observation of that listing. Absence from a later search does not prove closure.
- `source_checked_at`: last time the source was checked as part of a successful ingestion observation.
- `repost_count`: only increments on same-source records when a newer `posted_at` is supplied and it is at least seven days after the previous posting date. Repeated identical sightings do not count.
- `content_changed_at`: when same-source description/normalised content changed.

## Deduplication and cross-source matching

Discovery/manual/CSV imports now use a shared upsert helper. Identity prefers a same-source external ID, then an exact application URL. The fallback identity uses normalised title, company (legal suffixes removed) and location. The content hash is normalised over these identity fields and the exact whitespace-normalised description.

Same-source candidates with different known external/requisition IDs are not merged. Cross-source records are linked only when the normalised identity and content hash match. Similar titles/companies/locations with different descriptions are retained as separate records. Alternate-source information is attached only to a strong duplicate match.

This is conservative exact-content matching, not a fuzzy entity-resolution system. It can miss cross-source duplicates when providers rewrite descriptions. It can also still merge records where two requisitions share the same source identity and the source reuses an ID; verify the employer posting.

## API

- `GET /api/jobs` includes a nested `trust_report` and top-level first-seen/repost/alternate-source fields.
- `GET /api/jobs/{job_id}/trust` returns the trust/freshness report for one saved job.
- Existing discovery endpoints retain their shape and now update existing records' observation metadata through the shared upsert.

## Test

Run backend tests:
```powershell
cd backend
pytest -q
```

The CI browser smoke test expands the trust panel and verifies the missing-posting-date, first-seen, last-seen and disclaimer text. Unit tests cover positive/negative fee wording, sensitive data requests, source attribution, repost rules, content changes, false cross-source merges and manual records without URLs.

## Remaining limitations

- No automatic live URL reachability/redirect/domain-health probe is implemented.
- No employer identity or recruiter verification is performed.
- No scheduled background polling is implemented; last-seen only advances when a provider search is executed.
- Provider timestamps can be absent, stale or semantically different; each provider's data dictionary must be checked.
- Signals are rules and can miss new scam language or flag benign descriptions.
- The test corpus is synthetic and does not measure real-world fraud-detection precision.
