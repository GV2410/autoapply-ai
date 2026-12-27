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
}

def init_db():
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    if "candidates" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("candidates")}
    with engine.begin() as connection:
        for name, definition in _CANDIDATE_ADDITIVE_COLUMNS.items():
            if name not in existing:
                connection.execute(text(
                    f'ALTER TABLE candidates ADD COLUMN "{name}" {definition}'
                ))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
