from app.text_utils import clean_job_text


def test_clean_job_text_removes_html_and_keeps_readable_structure():
    raw = (
        "<p><strong>Job Title:</strong> Data Analyst</p>"
        "<p><strong>Responsibilities:</strong> Build reports &amp; dashboards.</p>"
        "<ul><li>Use SQL</li><li>Use Python</li></ul>"
        "<script>alert('do not show')</script><style>.hidden{display:none}</style>"
    )

    cleaned = clean_job_text(raw)

    assert "<p>" not in cleaned
    assert "<strong>" not in cleaned
    assert "Job Title: Data Analyst" in cleaned
    assert "Build reports & dashboards." in cleaned
    assert "Use SQL" in cleaned
    assert "Use Python" in cleaned
    assert "alert(" not in cleaned
    assert ".hidden" not in cleaned


def test_clean_job_text_handles_already_escaped_html():
    cleaned = clean_job_text("&lt;p&gt;Business Analyst &amp; Finance&lt;/p&gt;")
    assert cleaned == "Business Analyst & Finance"


def test_clean_job_text_keeps_plain_text_and_limits_length():
    assert clean_job_text("Python, SQL and Excel") == "Python, SQL and Excel"
    assert len(clean_job_text("x" * 100, max_chars=20)) == 20
