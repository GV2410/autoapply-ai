from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.job_trust import build_trust_report, listing_fingerprint, upsert_discovered_job
from app.models import Job


@pytest.fixture
def job_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _job(**overrides):
    values = {
        "id": 1,
        "title": "Graduate Data Analyst",
        "company": "Example Analytics Pvt Ltd",
        "location": "Ahmedabad",
        "description": (
            "Graduate data analyst role. Work with SQL, Excel and Power BI to prepare "
            "weekly reporting and support business decisions. Apply through the official careers page."
        ),
        "url": "https://jobs.ashbyhq.com/example/role",
        "source": "Ashby",
        "source_type": "public_ats",
        "source_url": "https://jobs.ashbyhq.com/example/role",
        "posted_at": "2026-12-22T10:00:00Z",
        "source_updated_at": "",
        "first_seen_at": datetime(2026, 12, 24),
        "last_seen_at": datetime(2026, 12, 28),
        "created_at": datetime(2026, 12, 24),
        "repost_count": 0,
        "last_reposted_at": None,
        "content_changed_at": None,
        "alternate_sources": [],
        "alternate_source_urls": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_payment_request_is_a_high_risk_review_signal():
    job = _job(
        description=(
            "Candidates must pay a registration fee of ₹1,000 via UPI before the interview. "
            "The amount will be refunded after joining."
        )
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert report["review"]["level"] == "high"
    assert any(item["code"] == "payment_request" for item in report["review"]["signals"])


def test_explicit_no_fee_language_does_not_trigger_payment_warning():
    job = _job(
        description=(
            "There is no application fee and candidates do not need to pay any money. "
            "The company does not charge for interviews or training."
        )
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert not any(item["code"] == "payment_request" for item in report["review"]["signals"])


def test_sensitive_identity_or_financial_data_request_is_reported():
    job = _job(description="Before the interview, send your Aadhaar number and bank account details to the recruiter.")
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert any(item["code"] == "sensitive_data_request" for item in report["review"]["signals"])


def test_personal_email_and_messaging_app_are_review_signals():
    job = _job(
        description=(
            "Send your CV to hiring.example@gmail.com or contact the recruiter on WhatsApp "
            "to continue the application."
        )
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    codes = {item["code"] for item in report["review"]["signals"]}
    assert "personal_email" in codes
    assert "messaging_app_contact" in codes


def test_shortened_application_url_is_flagged_without_calling_the_url():
    job = _job(url="https://bit.ly/example-job")
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert any(item["code"] == "shortened_url" for item in report["review"]["signals"])


def test_public_ats_provenance_is_not_mislabelled_as_employer_verification():
    report = build_trust_report(_job(), now=datetime(2026, 12, 29))
    assert report["provenance"]["category"] == "public_ats"
    assert report["provenance"]["label"] == "Public ATS posting feed"
    assert "not the employer's identity" in report["provenance"]["note"]


def test_aggregator_is_attributed_as_catalogue_not_primary_employer_source():
    job = _job(source="Adzuna", source_type="aggregator", source_url="https://www.adzuna.in/")
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert report["provenance"]["category"] == "aggregator"
    assert report["provenance"]["label"] == "Job catalogue / aggregator"


def test_posting_date_is_separate_from_first_seen_date():
    job = _job(posted_at="", first_seen_at=datetime(2026, 12, 28), last_seen_at=datetime(2026, 12, 29))
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert report["freshness"]["posted_age_days"] is None
    assert report["freshness"]["posting_status"] == "Employer posting date not supplied"
    assert report["freshness"]["first_seen_age_days"] == 1


def test_old_posting_and_recent_provider_observation_are_shown_separately():
    job = _job(
        posted_at="2026-10-01T09:00:00Z",
        last_seen_at=datetime(2026, 12, 28),
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert report["freshness"]["posted_age_days"] == 88
    assert "Older employer posting date" in report["freshness"]["posting_status"]
    assert report["freshness"]["last_seen_age_days"] == 1
    assert "within 7 days" in report["freshness"]["observation_status"]


def test_old_provider_observation_does_not_claim_that_job_is_closed():
    job = _job(last_seen_at=datetime(2026, 12, 1))
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert "does not prove the vacancy is closed" in report["freshness"]["observation_status"]


def test_missing_description_is_an_information_gap_not_a_scam_verdict():
    job = _job(description="")
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert any(item["code"] == "thin_description" for item in report["review"]["signals"])
    assert "not a scam verdict" in report["review"]["disclaimer"]


def test_listing_fingerprint_normalises_punctuation_and_company_suffixes():
    first = listing_fingerprint("Data Analyst — Graduate", "Example Analytics Pvt. Ltd.", "Ahmedabad, Gujarat")
    second = listing_fingerprint("Data Analyst Graduate", "Example Analytics", "Ahmedabad Gujarat")
    assert first == second


def test_upsert_preserves_first_seen_and_tracks_cross_source_sightings(job_session):
    first_seen = datetime(2026, 12, 1, 10, 0)
    first = {
        "title": "Graduate Data Analyst",
        "company": "Example Analytics Pvt Ltd",
        "location": "Ahmedabad",
        "description": "SQL and Excel graduate analyst role with weekly reporting responsibilities.",
        "url": "https://jobs.ashbyhq.com/example/role",
        "source": "Ashby",
        "source_type": "public_ats",
        "source_url": "https://jobs.ashbyhq.com/example/role",
        "external_id": "role-1",
        "posted_at": "2026-11-28T09:00:00Z",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    job_session.commit()
    row = job_session.query(Job).one()
    original_first_seen = row.first_seen_at

    later = {
        **first,
        "company": "Example Analytics",
        "url": "https://www.adzuna.in/details/123",
        "source": "Adzuna",
        "source_type": "aggregator",
        "source_url": "https://www.adzuna.in/",
        "external_id": "adzuna-123",
        "posted_at": "2026-11-28T09:00:00Z",
    }
    assert upsert_discovered_job(later, job_session, now=first_seen + timedelta(days=8)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.first_seen_at == original_first_seen
    assert row.last_seen_at == first_seen + timedelta(days=8)
    assert row.repost_count == 0
    assert row.alternate_sources == ["Adzuna"]
    assert "https://www.adzuna.in/" in row.alternate_source_urls


def test_repost_count_requires_newer_source_posting_date_not_repeat_sighting(job_session):
    first_seen = datetime(2026, 12, 1, 9, 0)
    first = {
        "title": "Graduate Data Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "SQL and Excel graduate analyst role with weekly reporting responsibilities.",
        "url": "https://jobs.ashbyhq.com/example/role",
        "source": "Ashby",
        "source_type": "public_ats",
        "source_url": "https://jobs.ashbyhq.com/example/role",
        "external_id": "role-1",
        "posted_at": "2026-11-28T09:00:00Z",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    job_session.commit()

    same_post = {**first}
    assert upsert_discovered_job(same_post, job_session, now=first_seen + timedelta(days=10)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.repost_count == 0

    repost = {**first, "posted_at": "2026-12-12T09:00:00Z"}
    assert upsert_discovered_job(repost, job_session, now=first_seen + timedelta(days=12)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.repost_count == 1
    assert row.last_reposted_at == first_seen + timedelta(days=12)
    assert row.posted_at == "2026-12-12T09:00:00Z"


def test_same_source_content_change_is_recorded_without_creating_second_job(job_session):
    first_seen = datetime(2026, 12, 1, 9, 0)
    first = {
        "title": "Graduate Data Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "Original job description containing SQL and Excel.",
        "url": "https://jobs.ashbyhq.com/example/role",
        "source": "Ashby",
        "source_type": "public_ats",
        "source_url": "https://jobs.ashbyhq.com/example/role",
        "external_id": "role-1",
        "posted_at": "2026-11-28T09:00:00Z",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    job_session.commit()

    changed = {**first, "description": "Updated description now includes Python, SQL and Excel."}
    assert upsert_discovered_job(changed, job_session, now=first_seen + timedelta(days=3)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.description == changed["description"]
    assert row.content_changed_at == first_seen + timedelta(days=3)
    assert row.repost_count == 0



def test_no_application_fee_does_not_hide_a_separate_training_deposit_demand():
    job = _job(
        description=(
            "There is no application fee, but candidates must pay a refundable training deposit of ₹2,000 before joining."
        )
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert any(item["code"] == "payment_request" for item in report["review"]["signals"])


def test_negated_otp_clause_does_not_hide_a_separate_aadhaar_request():
    job = _job(
        description=(
            "Never share your OTP, but provide your Aadhaar number to the recruiter before the interview."
        )
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert any(item["code"] == "sensitive_data_request" for item in report["review"]["signals"])



def test_cross_source_fingerprint_does_not_merge_different_job_descriptions(job_session):
    first_seen = datetime(2026, 12, 1)
    first = {
        "title": "Graduate Data Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "SQL and Excel reporting for the finance analytics team.",
        "url": "https://jobs.ashbyhq.com/example/role-1",
        "source": "Ashby",
        "source_type": "public_ats",
        "external_id": "role-1",
    }
    other = {
        **first,
        "description": "Python machine learning analyst role for a different business unit.",
        "url": "https://adzuna.example/job/2",
        "source": "Adzuna",
        "source_type": "aggregator",
        "external_id": "adz-2",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    assert upsert_discovered_job(other, job_session, now=first_seen + timedelta(days=1)) is True
    job_session.commit()
    assert job_session.query(Job).count() == 2


def test_different_known_requisition_ids_from_same_ats_are_not_merged(job_session):
    first_seen = datetime(2026, 12, 1)
    first = {
        "title": "Graduate Data Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "SQL and Excel reporting role with weekly dashboards.",
        "url": "https://jobs.ashbyhq.com/example/role-1",
        "source": "Ashby",
        "source_type": "public_ats",
        "external_id": "role-1",
    }
    second = {
        **first,
        "url": "https://jobs.ashbyhq.com/example/role-2",
        "external_id": "role-2",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    assert upsert_discovered_job(second, job_session, now=first_seen + timedelta(days=1)) is True
    job_session.commit()
    assert job_session.query(Job).count() == 2


def test_himalayas_pubdate_is_reported_as_source_update_not_employer_posted_date():
    job = _job(
        source="Himalayas",
        source_type="remote_api",
        posted_at="2026-12-28T10:00:00Z",
        source_updated_at="",
    )
    report = build_trust_report(job, now=datetime(2026, 12, 29))
    assert report["freshness"]["posted_at"] == ""
    assert report["freshness"]["posting_status"] == "Employer posting date not supplied"
    assert report["freshness"]["source_updated_at"] == "2026-12-28T10:00:00Z"
    assert report["freshness"]["source_updated_age_days"] == 0



def test_himalayas_update_timestamp_never_increments_repost_counter(job_session):
    first_seen = datetime(2026, 12, 1)
    first = {
        "title": "Remote Analyst Intern",
        "company": "Example Remote",
        "location": "Remote · India eligible",
        "description": "Support SQL reporting and business analysis from India.",
        "url": "https://employer.example/apply/remote-1",
        "source": "Himalayas",
        "source_type": "remote_api",
        "source_url": "https://himalayas.app",
        "external_id": "him-1",
        "posted_at": "2026-11-28T09:00:00Z",
        "source_updated_at": "2026-11-28T09:00:00Z",
    }
    assert upsert_discovered_job(first, job_session, now=first_seen) is True
    job_session.commit()
    updated = {
        **first,
        "posted_at": "2026-12-12T09:00:00Z",
        "source_updated_at": "2026-12-12T09:00:00Z",
    }
    assert upsert_discovered_job(updated, job_session, now=first_seen + timedelta(days=12)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.repost_count == 0
    assert row.source_updated_at == "2026-12-12T09:00:00Z"


def test_blank_url_manual_jobs_do_not_deduplicate_against_an_unrelated_blank_url(job_session):
    first = {
        "title": "Business Analyst",
        "company": "Company One",
        "location": "Ahmedabad",
        "description": "Work with Excel and stakeholders.",
        "url": "",
        "source": "Manual",
    }
    second = {
        **first,
        "title": "Data Analyst",
        "company": "Company Two",
    }
    assert upsert_discovered_job(first, job_session) is True
    assert upsert_discovered_job(second, job_session) is True
    job_session.commit()
    assert job_session.query(Job).count() == 2



def test_manual_entry_sets_first_seen_but_not_provider_observation_timestamps(job_session):
    now = datetime(2026, 12, 29, 10, 0)
    item = {
        "title": "Graduate Business Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "Graduate business analyst role supporting reporting and stakeholder communication.",
        "url": "",
        "source": "Manual",
    }
    assert upsert_discovered_job(item, job_session, now=now) is True
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.first_seen_at == now
    assert row.last_seen_at is None
    assert row.source_checked_at is None


def test_later_provider_observation_advances_last_seen_for_previously_manual_job(job_session):
    now = datetime(2026, 12, 29, 10, 0)
    manual = {
        "title": "Graduate Business Analyst",
        "company": "Example Analytics",
        "location": "Ahmedabad",
        "description": "Graduate business analyst role supporting reporting and stakeholder communication.",
        "url": "https://careers.example.com/graduate-ba",
        "source": "Manual",
    }
    assert upsert_discovered_job(manual, job_session, now=now) is True
    job_session.commit()

    provider = {
        **manual,
        "source": "Greenhouse",
        "source_type": "public_ats",
        "source_url": "https://boards.greenhouse.io/example/jobs/123",
        "external_id": "123",
    }
    assert upsert_discovered_job(provider, job_session, now=now + timedelta(days=1)) is False
    job_session.commit()
    row = job_session.query(Job).one()
    assert row.first_seen_at == now
    assert row.last_seen_at == now + timedelta(days=1)
    assert row.source_checked_at == now + timedelta(days=1)
    assert row.alternate_sources == ["Greenhouse"]
