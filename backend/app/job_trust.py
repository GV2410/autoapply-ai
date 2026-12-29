"""Transparent source, freshness and job-risk review helpers.

This module deliberately does not produce a scam probability or a "verified
employer" verdict. It reports observable metadata and text patterns for manual
review. It makes no outbound network requests.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any
from types import SimpleNamespace
from urllib.parse import urlparse

from .models import Job


_COMPANY_SUFFIXES = {
    "inc", "incorporated", "limited", "ltd", "llc", "llp", "private",
    "pvt", "company", "co",
}
_PRIVATE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com",
    "live.com", "rediffmail.com", "protonmail.com",
}
_SHORTENER_HOSTS = {
    "bit.ly", "tinyurl.com", "t.co", "ow.ly", "rebrand.ly", "cutt.ly",
    "rb.gy", "shorturl.at", "is.gd", "tiny.cc",
}
_ATS_SOURCES = {"greenhouse", "lever", "ashby"}
_AGGREGATOR_MARKERS = ("adzuna", "freehire", "google jobs", "himalayas")
_PAYMENT_REQUEST = re.compile(
    r"\b(?:pay|payment|transfer|deposit|remit|send|payable)\b.{0,90}"
    r"\b(?:fee|fees|charge|deposit|security money|training|joining|"
    r"registration|application|processing|interview|placement|recruitment)\b"
    r"|\b(?:registration|application|processing|interview|training|joining|"
    r"security|placement|recruitment)\s+(?:fee|fees|deposit|money|charge)\b"
    r".{0,70}\b(?:pay|payment|transfer|deposit|remit|send|required|mandatory)\b",
    re.IGNORECASE,
)
_FEE_NEGATION = re.compile(
    r"\b(?:no|zero|without|never|not|required|waived|free|do not|don't|"
    r"does not|doesn't|will not|won't|not required|not payable|not needed)\b"
    r".{0,55}\b(?:pay|payment|fee|fees|deposit|charge|money)\b"
    r"|\b(?:fee|fees|payment|deposit|charge)\b.{0,35}"
    r"\b(?:not required|not payable|not needed|waived|free)\b",
    re.IGNORECASE,
)
_SENSITIVE_REQUEST = re.compile(
    r"\b(?:share|send|submit|provide|upload|enter|supply)\b.{0,75}"
    r"\b(?:aadhaar|aadhar|pan card|bank account|bank details|debit card|"
    r"credit card|upi pin|one[- ]time password|otp|cvv)\b"
    r"|\b(?:aadhaar|aadhar|pan card|bank account|bank details|debit card|"
    r"credit card|upi pin|one[- ]time password|otp|cvv)\b.{0,75}"
    r"\b(?:share|send|submit|provide|upload|enter|supply)\b",
    re.IGNORECASE,
)
_SENSITIVE_NEGATION = re.compile(
    r"\b(?:never|do not|don't|does not|doesn't|will not|won't|not required|"
    r"not needed|no need to)\b.{0,70}"
    r"\b(?:share|send|submit|provide|upload|enter|supply)\b",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@([A-Z0-9.-]+\.[A-Z]{2,})\b", re.IGNORECASE)


def _normalise_words(value: str, *, company: bool = False) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).casefold()
    tokens = re.findall(r"[a-z0-9]+", text)
    if company:
        tokens = [token for token in tokens if token not in _COMPANY_SUFFIXES]
    return " ".join(tokens)


def listing_fingerprint(title: str, company: str, location: str) -> str:
    """Stable exact-normalised identity key; intentionally not fuzzy matching."""
    identity = "|".join((
        _normalise_words(title),
        _normalise_words(company, company=True),
        _normalise_words(location),
    ))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def listing_content_hash(item: dict[str, Any]) -> str:
    payload = "\n".join((
        _normalise_words(str(item.get("title") or "")),
        _normalise_words(str(item.get("company") or ""), company=True),
        _normalise_words(str(item.get("location") or "")),
        re.sub(r"\s+", " ", str(item.get("description") or "")).strip().casefold(),
    ))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_source_datetime(value: Any) -> datetime | None:
    """Parse ISO dates/timestamps and epoch values; return UTC-naive datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        raw = str(value).strip()
        try:
            if re.fullmatch(r"\d{10,13}", raw):
                timestamp = int(raw)
                if len(raw) == 13:
                    timestamp = timestamp / 1000
                parsed = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            else:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except (ValueError, TypeError, OverflowError, OSError):
            return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _as_utc_naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _age_days(value: Any, now: datetime) -> int | None:
    parsed = _as_utc_naive(value if isinstance(value, datetime) else parse_source_datetime(value))
    if parsed is None:
        return None
    return max(0, (now - parsed).days)


def _host(value: str) -> str:
    try:
        parsed = urlparse(str(value or "").strip())
        if parsed.scheme not in {"http", "https"}:
            return ""
        return (parsed.hostname or "").lower()
    except ValueError:
        return ""


def _source_class(job: Any) -> tuple[str, str]:
    source = str(getattr(job, "source", "") or "").strip()
    lowered = source.casefold()
    source_type = str(getattr(job, "source_type", "") or "").casefold()
    if any(name in lowered for name in _ATS_SOURCES) or source_type == "public_ats":
        return "public_ats", "Public ATS posting feed"
    if source_type == "remote_api" or "himalayas" in lowered:
        return "remote_api", "Remote-jobs API feed"
    if source_type == "aggregator" or any(name in lowered for name in _AGGREGATOR_MARKERS):
        return "aggregator", "Job catalogue / aggregator"
    if any(name in lowered for name in ("manual", "csv", "user submitted", "test source")):
        return "manual", "Manually added or imported"
    return "unknown", "Source type not established"


def _split_sentences(text: str) -> list[str]:
    return [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+|\n+", text or "")
        if item.strip()
    ]


def _clauses(sentence: str) -> list[str]:
    # Negation must be scoped to its clause. A "no application fee" clause
    # must not suppress a separate "pay a training deposit" instruction.
    return [
        part.strip()
        for part in re.split(r"\b(?:but|however|although|yet)\b|[;]", sentence, flags=re.I)
        if part.strip()
    ]


def _payment_request_sentence(sentence: str) -> bool:
    return any(
        _PAYMENT_REQUEST.search(clause) and not _FEE_NEGATION.search(clause)
        for clause in _clauses(sentence)
    )


def build_trust_report(job: Any, now: datetime | None = None) -> dict[str, Any]:
    """Build explainable trust and freshness signals without claiming verification."""
    now = _as_utc_naive(now) or datetime.utcnow()
    description = str(getattr(job, "description", "") or "")
    source = str(getattr(job, "source", "") or "Unknown source")
    source_url = str(getattr(job, "source_url", "") or "")
    apply_url = str(getattr(job, "url", "") or "")
    source_host = _host(source_url) or _host(apply_url)
    apply_host = _host(apply_url)
    source_class, source_label = _source_class(job)

    first_seen = getattr(job, "first_seen_at", None) or getattr(job, "created_at", None)
    last_seen = getattr(job, "last_seen_at", None)
    posted_at = str(getattr(job, "posted_at", "") or "")
    source_updated_at = str(getattr(job, "source_updated_at", "") or "")
    # The Himalayas API documents pubDate as an update timestamp. Legacy
    # records put it in posted_at, so preserve the old value as "updated"
    # and leave the actual employer posting date unknown.
    if source.casefold() == "himalayas":
        source_updated_at = source_updated_at or posted_at
        posted_at = ""
    posted_age = _age_days(posted_at, now)
    updated_age = _age_days(source_updated_at, now)
    first_seen_age = _age_days(first_seen, now)
    last_seen_age = _age_days(last_seen, now)

    if posted_age is None:
        posting_status = "Employer posting date not supplied"
    elif posted_age <= 7:
        posting_status = "Employer posting date is within 7 days"
    elif posted_age <= 30:
        posting_status = "Employer posting date is within 30 days"
    else:
        posting_status = "Older employer posting date — confirm the role is still open"

    if updated_age is None:
        source_update_status = "Source update date not supplied"
    elif updated_age <= 7:
        source_update_status = "Source reports an update within 7 days"
    elif updated_age <= 30:
        source_update_status = "Source reports an update within 30 days"
    else:
        source_update_status = "Source update is older than 30 days"

    if last_seen_age is None:
        observation_status = "Not re-observed in a later provider search"
    elif last_seen_age <= 7:
        observation_status = "Returned by a provider search within 7 days"
    elif last_seen_age <= 14:
        observation_status = "Last returned by a provider search within 14 days"
    else:
        observation_status = (
            "Not returned in a recent matching search; this does not prove the vacancy is closed"
        )

    signals: list[dict[str, str]] = []

    def add_signal(code: str, severity: str, title: str, detail: str) -> None:
        signals.append({
            "code": code,
            "severity": severity,
            "title": title,
            "detail": detail,
        })

    sentences = _split_sentences(description)
    if any(_payment_request_sentence(sentence) for sentence in sentences):
        add_signal(
            "payment_request", "high", "Payment or fee request mentioned",
            "The job text appears to ask candidates to pay or transfer money for a fee, deposit or job-related service. Do not pay before independently verifying the employer and request.",
        )

    sensitive_sentences = [
        clause
        for sentence in sentences
        for clause in _clauses(sentence)
        if _SENSITIVE_REQUEST.search(clause) and not _SENSITIVE_NEGATION.search(clause)
    ]
    if sensitive_sentences:
        severity = "high" if re.search(r"\b(?:otp|upi pin|cvv|debit card|credit card)\b", " ".join(sensitive_sentences), re.I) else "medium"
        add_signal(
            "sensitive_data_request", severity, "Identity or financial details requested",
            "The job text appears to request identity or financial information. Verify the request on the employer's official domain; never share OTPs, PINs or card security codes.",
        )

    email_domains = sorted({
        match.group(1).lower()
        for match in _EMAIL.finditer(description)
        if match.group(1).lower() in _PRIVATE_EMAIL_DOMAINS
    })
    if email_domains:
        add_signal(
            "personal_email", "medium", "Personal email domain appears in the job text",
            "Contact details include " + ", ".join(email_domains) + ". Verify the recruiter and vacancy through the organisation's official website.",
        )

    if re.search(r"\b(?:contact|message|send your cv|share your resume|apply)\b.{0,60}\b(?:whatsapp|telegram)\b|\b(?:whatsapp|telegram)\b.{0,60}\b(?:contact|message|send your cv|share your resume|apply)\b", description, re.I):
        add_signal(
            "messaging_app_contact", "medium", "Messaging-app contact is requested",
            "The description directs candidates to WhatsApp or Telegram. Confirm the recruiter and application route independently before sharing personal information.",
        )

    shortened_hosts = sorted({
        host for host in (_host(apply_url), _host(source_url))
        if host in _SHORTENER_HOSTS
    })
    if shortened_hosts:
        add_signal(
            "shortened_url", "medium", "Shortened application/source link",
            "A shortened URL hides the final destination (" + ", ".join(shortened_hosts) + "). Do not enter credentials or upload documents until you have confirmed the destination.",
        )

    if len(re.sub(r"\s+", " ", description).strip()) < 120:
        add_signal(
            "thin_description", "info", "Limited job-description detail",
            "The saved description is short or incomplete. Open the original employer listing and review responsibilities, eligibility and application instructions.",
        )

    if not apply_host:
        add_signal(
            "missing_application_url", "info", "Application URL not available",
            "AutoApply does not have a usable HTTP(S) application URL for this record.",
        )

    if source_class in {"manual", "unknown"}:
        add_signal(
            "provenance_unconfirmed", "info", "Source provenance is not independently established",
            "This record was added manually/imported or the provider type is unknown. Check the employer's official careers page.",
        )

    severities = {item["severity"] for item in signals}
    if "high" in severities:
        review_level = "high"
        review_label = "High-risk wording detected — review before proceeding"
    elif "medium" in severities:
        review_level = "review"
        review_label = "Verify recruiter and destination before applying"
    elif signals:
        review_level = "check"
        review_label = "Check the original listing for missing information"
    else:
        review_level = "no_obvious_flags"
        review_label = "No obvious warning signals detected"

    alternate_sources = list(getattr(job, "alternate_sources", None) or [])
    alternate_urls = list(getattr(job, "alternate_source_urls", None) or [])
    return {
        "provenance": {
            "category": source_class,
            "label": source_label,
            "source": source,
            "source_host": source_host,
            "application_host": apply_host,
            "alternate_sources": alternate_sources,
            "alternate_source_count": len(set(alternate_sources)),
            "alternate_source_urls": alternate_urls[:8],
            "note": "A public ATS feed or aggregator attribution confirms the record's feed source, not the employer's identity or current hiring status.",
        },
        "freshness": {
            "posted_at": posted_at,
            "posted_age_days": posted_age,
            "posting_status": posting_status,
            "source_updated_at": source_updated_at,
            "source_updated_age_days": updated_age,
            "source_update_status": source_update_status,
            "first_seen_at": first_seen.isoformat() + "Z" if isinstance(first_seen, datetime) else "",
            "first_seen_age_days": first_seen_age,
            "last_seen_at": last_seen.isoformat() + "Z" if isinstance(last_seen, datetime) else "",
            "last_seen_age_days": last_seen_age,
            "observation_status": observation_status,
            "repost_count": int(getattr(job, "repost_count", 0) or 0),
            "last_reposted_at": (
                getattr(job, "last_reposted_at").isoformat() + "Z"
                if getattr(job, "last_reposted_at", None) else ""
            ),
            "content_changed_at": (
                getattr(job, "content_changed_at").isoformat() + "Z"
                if getattr(job, "content_changed_at", None) else ""
            ),
        },
        "review": {
            "level": review_level,
            "label": review_label,
            "signals": signals,
            "disclaimer": (
                "Rule-based review signals, not a scam verdict or employer verification. "
                "Absence of warning signals does not prove a job is genuine."
            ),
        },
    }


def _date_is_newer_repost(old_value: Any, new_value: Any) -> bool:
    old_date = parse_source_datetime(old_value)
    new_date = parse_source_datetime(new_value)
    if old_date is None or new_date is None or new_date <= old_date:
        return False
    return (new_date - old_date).days >= 7


def upsert_discovered_job(item: dict[str, Any], db: Any, now: datetime | None = None) -> bool:
    """Insert a source listing or refresh an exact/normalised duplicate.

    Returns True for a new row and False when an existing row was refreshed.
    A newer employer-provided posted_at date (at least seven days later) is
    recorded as a repost; a simple repeat search observation is not.
    """
    now = _as_utc_naive(now) or datetime.utcnow()
    allowed = set(Job.__table__.columns.keys())
    data = {key: value for key, value in item.items() if key in allowed}
    title = str(data.get("title") or "").strip()
    company = str(data.get("company") or "").strip()
    location = str(data.get("location") or "Not specified").strip()
    url = str(data.get("url") or "").strip()
    if not title or not company:
        return False

    source = str(data.get("source") or "Unknown source").strip()
    fingerprint = listing_fingerprint(title, company, location)
    data["listing_fingerprint"] = fingerprint
    data["content_hash"] = listing_content_hash(data)
    existing = None

    external_id = str(data.get("external_id") or "").strip()
    if external_id:
        existing = db.query(Job).filter(
            Job.external_id == external_id,
            Job.source == source,
        ).first()
    if existing is None and url:
        existing = db.query(Job).filter(Job.url == url).first()

    incoming_hash = str(data.get("content_hash") or "")
    if existing is None:
        possible = db.query(Job).filter(Job.listing_fingerprint == fingerprint).first()
        if possible is not None:
            same_source = str(possible.source or "").strip() == source
            old_external_id = str(possible.external_id or "").strip()
            new_external_id = str(data.get("external_id") or "").strip()
            different_known_ids = bool(old_external_id and new_external_id and old_external_id != new_external_id)
            old_hash = str(possible.content_hash or "") or listing_content_hash({
                "title": possible.title,
                "company": possible.company,
                "location": possible.location,
                "description": possible.description,
            })
            # Do not collapse two different requisition IDs from the same ATS.
            # Cross-source matches are merged only when the normalised content
            # is identical; otherwise keep both candidate-visible opportunities.
            if same_source and not different_known_ids:
                existing = possible
            elif not same_source and incoming_hash and incoming_hash == old_hash:
                existing = possible

    if existing is None:
        possible = db.query(Job).filter(
            Job.title.ilike(title),
            Job.company.ilike(company),
            Job.location.ilike(location),
        ).first()
        if possible is not None:
            same_source = str(possible.source or "").strip() == source
            old_external_id = str(possible.external_id or "").strip()
            new_external_id = str(data.get("external_id") or "").strip()
            different_known_ids = bool(old_external_id and new_external_id and old_external_id != new_external_id)
            old_hash = str(possible.content_hash or "") or listing_content_hash({
                "title": possible.title,
                "company": possible.company,
                "location": possible.location,
                "description": possible.description,
            })
            if (same_source and not different_known_ids) or (
                not same_source and incoming_hash and incoming_hash == old_hash
            ):
                existing = possible

    provider_observation = _source_class(SimpleNamespace(
        source=source,
        source_type=str(data.get("source_type") or ""),
    ))[0] != "manual"

    if existing is None:
        data["first_seen_at"] = now
        data["last_seen_at"] = now if provider_observation else None
        data["source_checked_at"] = now if provider_observation else None
        data.setdefault("alternate_sources", [])
        data.setdefault("alternate_source_urls", [])
        data.setdefault("repost_count", 0)
        db.add(Job(**data))
        db.flush()
        return True

    if not existing.first_seen_at:
        existing.first_seen_at = existing.created_at or now
    if provider_observation:
        existing.last_seen_at = now
        existing.source_checked_at = now
    if not existing.listing_fingerprint:
        existing.listing_fingerprint = fingerprint

    primary_source = str(existing.source or "").strip()
    alternate_sources = list(existing.alternate_sources or [])
    alternate_urls = list(existing.alternate_source_urls or [])
    if source and source != primary_source and source not in alternate_sources:
        alternate_sources.append(source)
    for candidate_url in (str(data.get("source_url") or "").strip(), url):
        if candidate_url and candidate_url != existing.url and candidate_url not in alternate_urls:
            alternate_urls.append(candidate_url)
    existing.alternate_sources = alternate_sources[:12]
    existing.alternate_source_urls = alternate_urls[:12]

    same_source = not source or not primary_source or source == primary_source
    if same_source:
        incoming_posted_at = str(data.get("posted_at") or "").strip()
        old_posted_at = str(existing.posted_at or "").strip()
        if source.casefold() == "himalayas":
            # Himalayas pubDate is an update timestamp; never count it as a repost.
            incoming_updated_at = str(data.get("source_updated_at") or incoming_posted_at).strip()
            if incoming_updated_at:
                existing.source_updated_at = incoming_updated_at
        else:
            if incoming_posted_at and _date_is_newer_repost(old_posted_at, incoming_posted_at):
                existing.repost_count = int(existing.repost_count or 0) + 1
                existing.last_reposted_at = now
                existing.posted_at = incoming_posted_at
            elif incoming_posted_at and not old_posted_at:
                existing.posted_at = incoming_posted_at

            incoming_updated_at = str(data.get("source_updated_at") or "").strip()
            if incoming_updated_at:
                existing.source_updated_at = incoming_updated_at

        incoming_hash = str(data.get("content_hash") or "")
        old_hash = str(existing.content_hash or "")
        if incoming_hash and old_hash and incoming_hash != old_hash:
            existing.content_changed_at = now
            if str(data.get("description") or "").strip():
                existing.description = str(data["description"])
            existing.content_hash = incoming_hash
        elif incoming_hash and not old_hash:
            existing.content_hash = incoming_hash

        # Fill missing metadata from a later source response without replacing
        # non-empty candidate-visible values with blank provider fields.
        for field in (
            "source_type", "source_url", "external_id", "application_deadline",
            "work_mode", "employment_type", "seniority", "source_updated_at",
        ):
            incoming = data.get(field)
            if incoming and not getattr(existing, field, None):
                setattr(existing, field, incoming)

    db.flush()
    return False
