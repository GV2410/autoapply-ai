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
        "Python and SQL required",
        candidate_location="Mumbai",
        job_location="Bengaluru",
    )
    assert result["breakdown"]["location"]["score"] == 0

def test_unknown_dimensions_are_not_scored_as_zero():
    result = score_job("Python SQL", "Teamwork and a positive attitude")
    assert result["dimensions_scored"] == 0
    assert result["score"] == 0
