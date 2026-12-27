from app.eligibility import evaluate_eligibility


def test_all_explicit_criteria_match():
    candidate = {
        "degree_level": "Undergraduate",
        "discipline": "Data Science",
        "graduation_year": "2027",
        "cgpa": 7.8,
        "cgpa_scale": 10,
    }
    job = {
        "eligible_degree_levels": ["Undergraduate"],
        "eligible_disciplines": ["Data Science", "Statistics"],
        "graduation_years": ["2026", "2027"],
        "min_cgpa": 7.0,
        "cgpa_scale": 10,
    }

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "eligible_on_known_facts"
    assert len(result["checks"]) == 4
    assert all(item["result"] == "match" for item in result["checks"])


def test_degree_mismatch_is_flagged_without_using_fit_score():
    candidate = {"degree_level": "Postgraduate", "discipline": "Data Science"}
    job = {"eligible_degree_levels": ["Undergraduate"]}

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "potentially_ineligible"
    assert result["checks"][0]["result"] == "mismatch"


def test_missing_cgpa_is_unconfirmed_not_a_failure():
    candidate = {"degree_level": "Undergraduate"}
    job = {
        "eligible_degree_levels": ["Undergraduate"],
        "min_cgpa": 7.0,
        "cgpa_scale": 10,
    }

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "needs_confirmation"
    assert result["checks"][0]["result"] == "match"
    assert result["checks"][1]["result"] == "unconfirmed"


def test_different_cgpa_scales_are_not_automatically_converted():
    candidate = {"cgpa": 3.5, "cgpa_scale": 4}
    job = {"min_cgpa": 7.0, "cgpa_scale": 10}

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "needs_confirmation"
    assert result["checks"][0]["result"] == "unconfirmed"
    assert "no automatic conversion" in result["checks"][0]["explanation"]


def test_no_structured_job_criteria_returns_insufficient_information():
    result = evaluate_eligibility(
        {"degree_level": "Undergraduate", "graduation_year": "2027"},
        {},
    )

    assert result["overall_status"] == "insufficient_information"
    assert result["checks"] == []


def test_known_cgpa_below_minimum_is_flagged():
    candidate = {"cgpa": 6.8, "cgpa_scale": 10}
    job = {"min_cgpa": 7.0, "cgpa_scale": 10}

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "potentially_ineligible"
    assert result["checks"][0]["result"] == "mismatch"


def test_any_degree_level_is_an_explicit_wildcard():
    candidate = {"degree_level": "Undergraduate"}
    job = {"eligible_degree_levels": ["Any"]}

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "eligible_on_known_facts"
    assert result["checks"][0]["result"] == "match"


def test_full_degree_and_graduation_sentences_are_normalized():
    candidate = {
        "degree_level": "Undergraduate",
        "discipline": "Data Science",
        "graduation_year": "2027",
        "cgpa": 7.6,
        "cgpa_scale": 10,
    }
    job = {
        "eligible_degree_levels": [
            "Undergraduate degree in Data Science, Statistics or a related discipline"
        ],
        "graduation_years": ["Expected graduation in 2027 or 2028"],
        "min_cgpa": 7.0,
        "cgpa_scale": 10,
    }

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "eligible_on_known_facts"
    assert [check["result"] for check in result["checks"]] == [
        "match", "match", "match", "match"
    ]
    assert result["checks"][0]["requirement"] == "Undergraduate"
    assert result["checks"][1]["requirement"] == "Data Science, Statistics"
    assert result["checks"][2]["requirement"] == "2027, 2028"


def test_unparseable_free_text_is_unconfirmed_not_mismatch():
    candidate = {"degree_level": "Undergraduate", "graduation_year": "2027"}
    job = {
        "eligible_degree_levels": ["A recognised degree in a relevant field"],
        "graduation_years": ["Recent graduates only"],
    }

    result = evaluate_eligibility(candidate, job)

    assert result["overall_status"] == "needs_confirmation"
    assert all(check["result"] == "unconfirmed" for check in result["checks"])
