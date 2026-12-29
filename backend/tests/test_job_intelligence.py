from app.job_intelligence import analyse_job_description


def test_analyser_extracts_explicit_early_career_requirements_with_evidence():
    description = """
    Graduate Business Analyst — 2027 Batch
    Eligible: Undergraduate degree in Data Science, Statistics or Business Analytics.
    Minimum 7.0 CGPA out of 10.
    Freshers are welcome. Internship / full-time conversion may be available.
    Skills: Excel, SQL, Power BI and stakeholder communication.
    Work mode: Hybrid.
    """

    result = analyse_job_description(description)

    assert "Undergraduate" in result["degree_levels"]
    assert "Data Science" in result["disciplines"]
    assert "Statistics" in result["disciplines"]
    assert "Business Analytics" in result["disciplines"]
    assert result["graduation_years"] == ["2027"]
    assert result["min_cgpa"] == 7.0
    assert result["cgpa_scale"] == 10.0
    assert {"Excel", "SQL", "Power BI"}.issubset(set(result["skills"]))
    assert result["experience_text"] == "Fresher / entry-level wording found"
    assert result["work_mode"] == "hybrid"
    assert result["confidence"] == "high"
    assert result["evidence"]


def test_analyser_does_not_invent_eligibility_when_no_requirements_exist():
    result = analyse_job_description("A great opportunity to work with a collaborative team.")

    assert result["degree_levels"] == []
    assert result["disciplines"] == []
    assert result["graduation_years"] == []
    assert result["min_cgpa"] is None
    assert result["skills"] == []
    assert result["confidence"] == "low"


def test_analyser_extracts_minimum_cgpa_without_explicit_scale():
    result = analyse_job_description("Candidates should have at least 7.5 CGPA.")
    assert result["min_cgpa"] == 7.5
    assert result["cgpa_scale"] is None


def test_analyser_detects_modern_data_engineering_and_cloud_stack():
    description = """
    Associate Analytics Engineer.
    Technical skills: dbt, Snowflake, Apache Spark, Kafka, Kubernetes, Terraform,
    Looker, BigQuery, Databricks, LangChain, FastAPI, Python and SQL.
    Candidates should be comfortable building data pipelines.
    """
    result = analyse_job_description(description)
    skills = set(result["skills"])

    assert {"dbt", "Snowflake", "Apache Spark", "Apache Kafka", "Kubernetes", "Terraform",
            "Looker", "BigQuery", "Databricks", "LangChain", "FastAPI", "Python", "SQL"} <= skills
    assert result["unparsed_requirements"] == []
    assert "curated local skill dictionary" in result["coverage_notice"]


def test_analyser_surfaces_unknown_skill_names_instead_of_silently_ignoring_them():
    result = analyse_job_description(
        "Technical skills: Python, SQL, Snowflake, Dataiku and Apache Spark."
    )
    assert "Python" in result["skills"]
    assert "Snowflake" in result["skills"]
    assert "Dataiku" in result["unparsed_requirements"]


def test_analyser_parses_minimum_cgpa_on_a_ten_scale():
    result = analyse_job_description(
        "Candidates should have minimum 7.5 CGPA on a 10 scale."
    )
    assert result["min_cgpa"] == 7.5
    assert result["cgpa_scale"] == 10.0


def test_analyser_parses_indian_plus_cgpa_shorthand_without_assuming_scale():
    result = analyse_job_description("Applicants must have 7.5+ CGPA.")
    assert result["min_cgpa"] == 7.5
    assert result["cgpa_scale"] is None



def test_analyser_uses_candidate_custom_skill_aliases_without_global_mutation():
    from app.skill_catalog import detect_skill_keys

    entries = [{"name": "Dataiku", "aliases": ["Dataiku DSS"]}]
    result = analyse_job_description(
        "Technical skills: Dataiku DSS, SQL and reporting.",
        custom_skill_entries=entries,
    )
    assert "Dataiku" in result["skills"]
    assert result["custom_skills"] == ["Dataiku"]
    assert "Dataiku" not in result["unparsed_requirements"]
    assert "candidate:dataiku" not in detect_skill_keys("Technical skills: Dataiku DSS, SQL.")



def test_unparsed_requirement_detector_ignores_unlabelled_descriptive_prose():
    result = analyse_job_description(
        "Graduate analyst role. Candidates should have experience with cross-functional teams, "
        "written communication and business reporting. The role involves learning on the job."
    )
    assert result["unparsed_requirements"] == []



def test_unparsed_detector_stops_labelled_skill_lists_before_following_job_prose():
    result = analyse_job_description(
        "Technical skills: Python, SQL and Spring Boot. Freshers may apply. "
        "Hybrid position in Ahmedabad."
    )
    assert result["unparsed_requirements"] == ["Spring Boot"]
