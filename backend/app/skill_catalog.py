"""Curated, dependency-free skill dictionary shared by job analysis and matching.

Keep canonical labels and aliases in one place so extraction and fit scoring
cannot drift apart. This is intentionally conservative and explainable; it is
not a complete labour-market taxonomy.
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping, Any

# canonical key, display label, recognised surface forms
SKILL_ENTRIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("python", "Python", ("python",)),
    ("sql", "SQL", ("sql",)),
    ("excel", "Excel", ("excel", "microsoft excel", "spreadsheets")),
    ("power bi", "Power BI", ("power bi", "powerbi")),
    ("tableau", "Tableau", ("tableau",)),
    ("looker", "Looker", ("looker",)),
    ("looker studio", "Looker Studio", ("looker studio", "google data studio")),
    ("qlik", "Qlik", ("qlik", "qlik sense", "qlikview")),
    ("metabase", "Metabase", ("metabase",)),
    ("superset", "Apache Superset", ("apache superset", "superset")),
    ("dax", "DAX", ("dax", "data analysis expressions")),
    ("power query", "Power Query", ("power query", "m language")),
    ("pivot tables", "Pivot Tables", ("pivot table", "pivot tables")),
    ("google sheets", "Google Sheets", ("google sheets",)),
    ("powerpoint", "PowerPoint", ("powerpoint", "power point")),
    ("r", "R", ("r programming", "r language")),
    ("sas", "SAS", ("sas",)),
    ("spss", "SPSS", ("spss",)),
    ("statistics", "Statistics", ("statistics", "statistical analysis")),
    ("probability", "Probability", ("probability",)),
    ("data analysis", "Data Analysis", ("data analysis", "data analytics")),
    ("data visualisation", "Data Visualisation", ("data visualisation", "data visualization")),
    ("business analysis", "Business Analysis", ("business analysis", "business analyst")),
    ("financial analysis", "Financial Analysis", ("financial analysis", "financial analytics")),
    ("financial modelling", "Financial Modelling", ("financial modelling", "financial modeling")),
    ("financial forecasting", "Financial Forecasting", ("financial forecasting", "financial forecasts")),
    ("valuation", "Valuation", ("valuation", "company valuation")),
    ("accounting", "Accounting", ("accounting", "financial accounting")),
    ("budgeting", "Budgeting", ("budgeting", "budget management")),
    ("market research", "Market Research", ("market research",)),
    ("stakeholder management", "Stakeholder Management", ("stakeholder management", "stakeholder communication")),
    ("communication", "Communication", ("communication", "communication skills")),
    ("project management", "Project Management", ("project management",)),
    ("agile", "Agile", ("agile", "agile methodology")),
    ("jira", "Jira", ("jira",)),
    ("salesforce", "Salesforce", ("salesforce",)),
    ("hubspot", "HubSpot", ("hubspot",)),
    ("sap", "SAP", ("sap",)),
    ("etl", "ETL", ("etl", "extract transform load")),
    ("elt", "ELT", ("elt",)),
    ("dbt", "dbt", ("dbt", "data build tool")),
    ("snowflake", "Snowflake", ("snowflake",)),
    ("apache spark", "Apache Spark", ("apache spark", "spark", "pyspark")),
    ("apache kafka", "Apache Kafka", ("apache kafka", "kafka")),
    ("apache airflow", "Apache Airflow", ("apache airflow", "airflow")),
    ("kubernetes", "Kubernetes", ("kubernetes", "k8s")),
    ("terraform", "Terraform", ("terraform",)),
    ("docker", "Docker", ("docker", "containerization", "containerisation")),
    ("bigquery", "BigQuery", ("bigquery", "big query", "google bigquery")),
    ("databricks", "Databricks", ("databricks",)),
    ("aws", "AWS", ("aws", "amazon web services")),
    ("aws s3", "Amazon S3", ("aws s3", "amazon s3", "s3 bucket", "s3 buckets")),
    ("azure", "Microsoft Azure", ("microsoft azure", "azure cloud", "azure")),
    ("azure data factory", "Azure Data Factory", ("azure data factory", "adf")),
    ("azure synapse", "Azure Synapse", ("azure synapse", "synapse analytics")),
    ("google cloud", "Google Cloud", ("google cloud platform", "google cloud", "gcp")),
    ("data warehousing", "Data Warehousing", ("data warehouse", "data warehousing")),
    ("data modelling", "Data Modelling", ("data modelling", "data modeling")),
    ("data pipelines", "Data Pipelines", ("data pipeline", "data pipelines")),
    ("data lakes", "Data Lakes", ("data lake", "data lakes")),
    ("delta lake", "Delta Lake", ("delta lake",)),
    ("postgresql", "PostgreSQL", ("postgresql", "postgres")),
    ("mysql", "MySQL", ("mysql",)),
    ("mongodb", "MongoDB", ("mongodb", "mongo db")),
    ("redis", "Redis", ("redis",)),
    ("elasticsearch", "Elasticsearch", ("elasticsearch", "elastic search")),
    ("git", "Git", ("git", "version control")),
    ("github", "GitHub", ("github",)),
    ("github actions", "GitHub Actions", ("github actions",)),
    ("jenkins", "Jenkins", ("jenkins",)),
    ("ci/cd", "CI/CD", ("ci/cd", "continuous integration", "continuous deployment")),
    ("linux", "Linux", ("linux",)),
    ("bash", "Bash", ("bash", "shell scripting")),
    ("rest apis", "REST APIs", ("rest api", "rest apis", "restful api", "restful apis")),
    ("fastapi", "FastAPI", ("fastapi", "fast api")),
    ("flask", "Flask", ("flask",)),
    ("django", "Django", ("django",)),
    ("node.js", "Node.js", ("node.js", "node js", "nodejs")),
    ("javascript", "JavaScript", ("javascript", "js")),
    ("typescript", "TypeScript", ("typescript", "ts")),
    ("java", "Java", ("java",)),
    ("scala", "Scala", ("scala",)),
    ("c++", "C++", ("c++",)),
    ("c#", "C#", ("c#", "c sharp")),
    ("go", "Go", ("golang", "go language")),
    ("rust", "Rust", ("rust",)),
    ("react", "React", ("react", "react.js", "reactjs")),
    ("machine learning", "Machine Learning", ("machine learning", "ml models")),
    ("deep learning", "Deep Learning", ("deep learning",)),
    ("natural language processing", "NLP", ("natural language processing", "nlp")),
    ("computer vision", "Computer Vision", ("computer vision",)),
    ("pandas", "Pandas", ("pandas",)),
    ("numpy", "NumPy", ("numpy",)),
    ("scikit-learn", "Scikit-learn", ("scikit-learn", "scikit learn", "sklearn")),
    ("tensorflow", "TensorFlow", ("tensorflow",)),
    ("pytorch", "PyTorch", ("pytorch", "torch")),
    ("keras", "Keras", ("keras",)),
    ("hugging face", "Hugging Face", ("hugging face", "transformers library")),
    ("langchain", "LangChain", ("langchain",)),
    ("llm", "Large Language Models", ("llm", "llms", "large language model", "large language models")),
    ("generative ai", "Generative AI", ("generative ai", "gen ai")),
    ("a/b testing", "A/B Testing", ("a/b testing", "ab testing", "experimentation")),
    ("time series", "Time Series Analysis", ("time series", "time-series analysis")),
    ("data storytelling", "Data Storytelling", ("data storytelling",)),
    ("business intelligence", "Business Intelligence", ("business intelligence", "bi reporting")),
)

SKILL_LABELS = [label for _, label, _ in SKILL_ENTRIES]
SKILL_LABEL_BY_KEY = {canonical: label for canonical, label, _ in SKILL_ENTRIES}


def _normalise_custom_name(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().casefold())


def custom_skill_key(value: str) -> str:
    """Stable key for a candidate-owned skill; never shared between candidates."""
    normalised = _normalise_custom_name(value)
    slug = re.sub(r"[^a-z0-9]+", "-", normalised).strip("-")
    return "candidate:" + slug


def _entry_name(entry: Mapping[str, Any]) -> str:
    return str(entry.get("name") or "").strip()


def _entry_aliases(entry: Mapping[str, Any]) -> list[str]:
    values = entry.get("aliases") or []
    if isinstance(values, str):
        values = [values]
    return [str(value).strip() for value in values if str(value).strip()]


def detect_skill_map(
    text: str,
    custom_skill_entries: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, str]:
    """Map canonical keys to labels for built-in and candidate-owned skills.

    Candidate-owned aliases are local to the candidate whose profile supplied
    them. They extend extraction for that candidate without mutating the shared
    dictionary or changing another user's results.
    """
    haystack = (text or "").casefold()
    found: dict[str, str] = {}
    for canonical, label, aliases in SKILL_ENTRIES:
        if any(_phrase_pattern(alias).search(haystack) for alias in (label, *aliases)):
            found[canonical] = label

    for entry in custom_skill_entries or ():
        name = _entry_name(entry)
        if not name:
            continue
        aliases = [name, *_entry_aliases(entry)]
        key = custom_skill_key(name)
        if any(_phrase_pattern(alias).search(haystack) for alias in aliases):
            found[key] = name
    return found


def display_skill_labels(
    skill_keys: Iterable[str],
    custom_skill_entries: Iterable[Mapping[str, Any]] | None = None,
) -> list[str]:
    """Map stable keys to candidate-friendly labels."""
    labels = dict(SKILL_LABEL_BY_KEY)
    for entry in custom_skill_entries or ():
        name = _entry_name(entry)
        if name:
            labels[custom_skill_key(name)] = name
    return sorted(
        {labels.get(key, str(key)) for key in skill_keys},
        key=str.casefold,
    )


def detect_skill_labels(
    text: str,
    custom_skill_entries: Iterable[Mapping[str, Any]] | None = None,
) -> list[str]:
    return sorted(set(detect_skill_map(text, custom_skill_entries).values()), key=str.casefold)


def detect_skill_keys(
    text: str,
    custom_skill_entries: Iterable[Mapping[str, Any]] | None = None,
) -> set[str]:
    return set(detect_skill_map(text, custom_skill_entries).keys())

SKILL_ALIASES = {
    canonical: (label, *aliases)
    for canonical, label, aliases in SKILL_ENTRIES
}
ALL_SKILL_ALIASES = tuple(
    alias for _, label, aliases in SKILL_ENTRIES for alias in (label, *aliases)
)


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    # Keep punctuation inside real technical names (C++, C#, CI/CD, Node.js).
    return re.compile(
        r"(?<![a-z0-9])" + re.escape(phrase.casefold()) + r"(?![a-z0-9])",
        flags=re.IGNORECASE,
    )


def detect_skill_labels(text: str) -> list[str]:
    """Return each recognised skill once, using its canonical display label."""
    haystack = (text or "").casefold()
    found: list[str] = []
    for canonical, label, aliases in SKILL_ENTRIES:
        if any(_phrase_pattern(alias).search(haystack) for alias in (label, *aliases)):
            found.append(label)
    return found


def detect_skill_keys(text: str) -> set[str]:
    """Return stable, lower-case canonical keys for matching and scoring."""
    found: set[str] = set()
    haystack = (text or "").casefold()
    for canonical, label, aliases in SKILL_ENTRIES:
        if any(_phrase_pattern(alias).search(haystack) for alias in (label, *aliases)):
            found.add(canonical)
    return found


def is_known_skill_phrase(value: str) -> bool:
    normalised = re.sub(r"\s+", " ", (value or "").strip().casefold())
    return any(
        normalised == re.sub(r"\s+", " ", alias.casefold())
        for alias in ALL_SKILL_ALIASES
    )
