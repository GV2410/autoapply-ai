from app.matching import score_job

def test_matching_finds_shared_terms():
    result = score_job("Python SQL Excel data analyst", "Data analyst Python SQL")
    assert result["score"] > 0
    assert "python" in result["matched_terms"]

def test_empty_job_text_is_zero():
    assert score_job("Python SQL", "")["score"] == 0
