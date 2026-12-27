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
