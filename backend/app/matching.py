import re

STOP = {"with", "from", "that", "this", "your", "will", "have", "and", "the",
        "for", "are", "you", "our", "job", "role", "years", "year", "work"}

def terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z][a-zA-Z0-9+#.-]{1,}", (text or "").lower())
            if w not in STOP}

def score_job(resume_text: str, job_text: str) -> dict:
    resume = terms(resume_text)
    job = terms(job_text)
    if not job:
        return {"score": 0, "matched_terms": [], "missing_terms": []}
    matched = sorted(resume & job)
    missing = sorted(job - resume)
    score = round(100 * len(matched) / max(1, min(len(job), 30)))
    return {"score": min(score, 100), "matched_terms": matched[:20], "missing_terms": missing[:20]}
