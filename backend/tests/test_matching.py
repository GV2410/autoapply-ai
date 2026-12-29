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
    assert "Python" in result["matched_skills"]
    assert "Power BI" in result["missing_skills"]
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
    assert set(result["matched_skills"]) >= {"Python", "SQL"}
    assert {"dbt", "Snowflake", "Apache Spark", "Apache Kafka", "Kubernetes", "Terraform"} <= set(result["missing_skills"])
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



def test_candidate_custom_skill_alias_matches_and_is_identified_as_custom():
    entries = [{
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "proficiency": "intermediate",
        "evidence_type": "project",
        "evidence_note": "Used in a university analytics project.",
    }]
    result = score_job(
        "BSc Data Science profile.",
        "Graduate reporting analyst role requiring Dataiku DSS and SQL to prepare reliable weekly business reports.",
        candidate_skills="SQL",
        candidate_skill_entries=entries,
    )
    assert "Dataiku" in result["matched_skills"]
    assert "SQL" in result["matched_skills"]
    assert result["custom_skills"] == ["Dataiku"]
    assert result["developing_skills"] == []


def test_learning_custom_skill_is_developing_not_a_matched_skill():
    entries = [{
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "proficiency": "learning",
        "evidence_type": "self_study",
        "evidence_note": "Following an introductory course.",
    }]
    result = score_job(
        "BSc Data Science profile.",
        "Graduate reporting analyst role requiring Dataiku DSS to prepare reliable weekly business reports.",
        candidate_skill_entries=entries,
    )
    assert result["matched_skills"] == []
    assert result["developing_skills"] == ["Dataiku"]
    assert result["missing_skills"] == []
    assert result["breakdown"]["skills"]["score"] == 0


def test_candidate_custom_skill_does_not_change_shared_builtin_taxonomy():
    from app.skill_catalog import detect_skill_keys

    entries = [{"name": "Dataiku", "aliases": ["Dataiku DSS"], "proficiency": "advanced"}]
    assert "candidate:dataiku" in detect_skill_keys("We use Dataiku DSS", entries)
    assert "candidate:dataiku" not in detect_skill_keys("We use Dataiku DSS")
