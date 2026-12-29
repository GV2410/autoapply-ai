import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./autoapply.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

# Additive SQLite migration for existing local MVP databases.
# The column definitions are static constants, never user input.
_CANDIDATE_ADDITIVE_COLUMNS = {
    "phone": "VARCHAR(40) NOT NULL DEFAULT ''",
    "linkedin_url": "VARCHAR(300) NOT NULL DEFAULT ''",
    "github_url": "VARCHAR(300) NOT NULL DEFAULT ''",
    "portfolio_url": "VARCHAR(300) NOT NULL DEFAULT ''",
    "graduation_year": "VARCHAR(10) NOT NULL DEFAULT ''",
    "degree_level": "VARCHAR(60) NOT NULL DEFAULT ''",
    "discipline": "VARCHAR(120) NOT NULL DEFAULT ''",
    "cgpa": "FLOAT NULL",
    "cgpa_scale": "FLOAT NULL",
    "voice_preference": "VARCHAR(24) NOT NULL DEFAULT 'natural'",
    "voice_sample": "TEXT NOT NULL DEFAULT ''",
}

_PREPARATION_ADDITIVE_COLUMNS = {
    "writing_method": "VARCHAR(32) NOT NULL DEFAULT 'fact_based'",
}

_JOB_ADDITIVE_COLUMNS = {
    "source_type": "VARCHAR(40) NOT NULL DEFAULT ''",
    "source_url": "TEXT NOT NULL DEFAULT ''",
    "external_id": "VARCHAR(200) NOT NULL DEFAULT ''",
    "posted_at": "VARCHAR(40) NOT NULL DEFAULT ''",
    "application_deadline": "VARCHAR(40) NOT NULL DEFAULT ''",
    "work_mode": "VARCHAR(40) NOT NULL DEFAULT ''",
    "employment_type": "VARCHAR(60) NOT NULL DEFAULT ''",
    "seniority": "VARCHAR(40) NOT NULL DEFAULT ''",
    "skills": "JSON NOT NULL DEFAULT '[]'",
    "eligible_degree_levels": "JSON NOT NULL DEFAULT '[]'",
    "eligible_disciplines": "JSON NOT NULL DEFAULT '[]'",
    "graduation_years": "JSON NOT NULL DEFAULT '[]'",
    "min_cgpa": "FLOAT NULL",
    "cgpa_scale": "FLOAT NULL",
    "salary_min": "FLOAT NULL",
    "salary_max": "FLOAT NULL",
    "salary_currency": "VARCHAR(10) NOT NULL DEFAULT ''",
    "salary_period": "VARCHAR(20) NOT NULL DEFAULT ''",
    "last_seen_at": "DATETIME NULL",
    "source_checked_at": "DATETIME NULL",
    "first_seen_at": "DATETIME NULL",
    "source_updated_at": "VARCHAR(40) NOT NULL DEFAULT ''",
    "listing_fingerprint": "VARCHAR(64) NOT NULL DEFAULT ''",
    "content_hash": "VARCHAR(64) NOT NULL DEFAULT ''",
    "content_changed_at": "DATETIME NULL",
    "repost_count": "INTEGER NOT NULL DEFAULT 0",
    "last_reposted_at": "DATETIME NULL",
    "alternate_sources": "JSON NOT NULL DEFAULT '[]'",
    "alternate_source_urls": "JSON NOT NULL DEFAULT '[]'",
}

def init_db():
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    # Additive migrations preserve existing candidate, job and application rows.
    # All identifiers and SQL definitions come from static constants above.
    migrations = {
        "candidates": _CANDIDATE_ADDITIVE_COLUMNS,
        "jobs": _JOB_ADDITIVE_COLUMNS,
        "application_preparations": _PREPARATION_ADDITIVE_COLUMNS,
    }
    with engine.begin() as connection:
        for table_name, definitions in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }
            for column_name, definition in definitions.items():
                if column_name not in existing_columns:
                    connection.execute(text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {definition}'
                    ))

        # Existing rows predate the explicit first-seen field. Their original
        # created_at value is the best available local observation timestamp.
        if "jobs" in existing_tables:
            columns = {column["name"] for column in inspect(engine).get_columns("jobs")}
            if "first_seen_at" in columns and "created_at" in columns:
                connection.execute(text(
                    "UPDATE jobs SET first_seen_at = created_at WHERE first_seen_at IS NULL"
                ))

            if "listing_fingerprint" in columns:
                connection.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_jobs_listing_fingerprint "
                    "ON jobs (listing_fingerprint)"
                ))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
