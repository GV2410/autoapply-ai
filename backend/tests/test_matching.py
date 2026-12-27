from app.matching import score_job, terms

def test_terms_removes_filler_words():
    assert "python" in terms("Python and SQL for data work")
    assert "and" not in terms("Python and SQL")

def test_skill_matching_reports_missing_skills():
    result = score_job(
        "Python, SQL and Excel projects",
        "Required skills: Python, SQL, Power BI and Excel",
        candidate_skills="Python SQL Excel",
        job_title="Data Analyst",
        candidate_roles="Data Analyst",
    )
    assert result["score"] > 0
    assert "python" in result["matched_skills"]
    assert "power bi" in result["missing_skills"]
    assert result["breakdown"]["skills"]["score"] == 75

def test_role_score_rewards_matching_target_role():
    result = score_job(
        "Python SQL",
        "Analyst role requiring Python and SQL",
        candidate_roles="Business Analyst",
        job_title="Junior Business Analyst",
    )
    assert result["breakdown"]["role"]["score"] == 100

def test_location_mismatch_is_visible():
    result = score_job(
        "Python SQL",
        "Python and SQL are required for entry-level business data reporting work.",
        candidate_location="Mumbai",
        job_location="Bengaluru",
    )
    assert result["breakdown"]["location"]["score"] == 0

def test_unknown_dimensions_are_not_scored_as_zero():
    result = score_job("Python SQL", "Teamwork and a positive attitude")
    assert result["dimensions_scored"] == 0
    assert result["score"] is None
    assert result["status"] == "insufficient_data"



def test_data_engineering_stack_reports_missing_skills_not_zero_missing():
    description = (
        "Associate Analytics Engineer. Technical skills include dbt, Snowflake, Apache Spark, "
        "Kafka, Kubernetes, Terraform, Python and SQL. Build and maintain reliable data pipelines "
        "for analytics teams, collaborate with analysts, and monitor production data workflows."
    )
    result = score_job(
        "Python and SQL. Built database queries for analysis.",
        description,
        candidate_skills="Python, SQL",
        candidate_roles="Analytics Engineer",
        job_title="Associate Analytics Engineer",
    )
    assert result["status"] == "scored"
    assert set(result["matched_skills"]) >= {"python", "sql"}
    assert {"dbt", "snowflake", "apache spark", "apache kafka", "kubernetes", "terraform"} <= set(result["missing_skills"])
    assert result["breakdown"]["skills"]["score"] < 50


def test_empty_job_description_returns_na_even_when_title_and_location_match():
    result = score_job(
        "Python SQL Excel",
        "",
        candidate_skills="Python, SQL, Excel",
        candidate_roles="Analyst",
        candidate_location="Ahmedabad",
        job_title="Junior Analyst",
        job_location="Ahmedabad",
    )
    assert result["score"] is None
    assert result["status"] == "insufficient_data"
    assert result["dimensions_scored"] == 0
    assert "N/A" in result["notice"]


def test_short_job_description_returns_na_instead_of_a_numeric_percentage():
    result = score_job(
        "Python SQL Excel",
        "Python SQL analyst role.",
        candidate_skills="Python, SQL, Excel",
        candidate_roles="Analyst",
        job_title="Junior Analyst",
    )
    assert result["score"] is None
    assert result["status"] == "insufficient_data"
