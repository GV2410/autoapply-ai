from types import SimpleNamespace

from app.application_preparation import build_application_materials, build_resume_evidence


def _candidate(**overrides):
    values = {
        "full_name": "Gwal Buddhadev",
        "education": "BSc Data Science",
        "graduation_year": "2027",
        "skills": "Python, SQL, Excel, Power BI",
        "resume_text": (
            "Built SQL queries to clean and analyse operational data.\n"
            "Created Excel reports for weekly business reviews.\n"
            "Collaborated with stakeholders to define reporting requirements."
        ),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _job(**overrides):
    values = {
        "title": "Graduate Business Analyst",
        "company": "Example India",
        "skills": ["SQL", "Power BI", "Excel"],
        "description": "Graduate role requiring SQL, Power BI and Excel.",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_resume_suggestions_quote_exact_candidate_evidence_only():
    candidate = _candidate()
    job = _job()

    suggestions, not_found = build_resume_evidence(candidate, job)

    sql = next(item for item in suggestions if item["requirement"] == "SQL")
    excel = next(item for item in suggestions if item["requirement"] == "Excel")
    assert sql["evidence_quote"] == "Built SQL queries to clean and analyse operational data."
    assert excel["evidence_quote"] == "Created Excel reports for weekly business reviews."
    assert "Power BI" in not_found
    assert all(item["decision"] == "pending" for item in suggestions)


def test_generated_materials_use_confirmed_profile_facts_and_do_not_invent_metrics():
    materials = build_application_materials(_candidate(), _job())

    assert "Gwal Buddhadev" in materials["cover_letter_draft"]
    assert "BSc Data Science" in materials["cover_letter_draft"]
    assert "expected graduation 2027" in materials["cover_letter_draft"]
    assert "Built SQL queries to clean and analyse operational data." in materials["cover_letter_draft"]
    assert "increased revenue by 30%" not in materials["cover_letter_draft"]
    assert len(materials["application_answers"]) == 3


def test_materials_can_be_prepared_without_resume_but_do_not_claim_cv_evidence():
    candidate = _candidate(resume_text="")
    materials = build_application_materials(candidate, _job())

    assert "Gwal Buddhadev" in materials["cover_letter_draft"]
    assert materials["resume_suggestions"] == []
    assert {"SQL", "Power BI", "Excel"}.issubset(set(materials["skills_without_resume_evidence"]))
    assert "Story Bank" in materials["application_answers"][2]["answer"]


def test_story_bank_example_is_used_instead_of_generic_role_fillers():
    candidate = _candidate(voice_preference="natural")
    story = {
        "id": 7,
        "category": "project",
        "title": "Operations dashboard project",
        "situation": "A student club tracked registrations in several spreadsheets and could not see weekly changes.",
        "actions": "I combined the sheets, cleaned duplicate rows and built a Power BI dashboard for the committee.",
        "result": "The committee could review registrations and pending tasks in one place.",
        "learning": "How to check data quality before presenting metrics.",
        "skills": ["Excel", "Power BI", "data cleaning"],
    }

    materials = build_application_materials(candidate, _job(), [story])

    about = materials["application_answers"][0]["answer"]
    why = materials["application_answers"][1]["answer"]
    cover = materials["cover_letter_draft"]
    assert "Operations dashboard project" not in about
    assert "Operations dashboard project" not in why
    assert "Operations dashboard project" not in cover
    assert "a student club tracked registrations" in about.lower()
    assert "I combined the sheets" in about
    assert "Power BI dashboard" in why
    assert "committee could review registrations" in cover
    assert "I am writing to express my interest" not in cover
    assert "dynamic environment" not in cover


def test_unrelated_story_bank_example_is_not_inserted_into_role_answers():
    story = {
        "id": 12,
        "category": "leadership",
        "title": "College cultural festival",
        "situation": "I helped coordinate volunteers for a campus cultural event.",
        "actions": "I managed the volunteer schedule and communicated event updates.",
        "result": "The event activities ran according to the published schedule.",
        "learning": "How to coordinate a team.",
        "skills": ["event coordination", "volunteer management"],
    }

    materials = build_application_materials(_candidate(), _job(), [story])

    assert "College cultural festival" not in materials["application_answers"][0]["answer"]
    assert "College cultural festival" not in materials["cover_letter_draft"]
    assert materials["selected_story_id"] is None


def test_resume_sentence_without_job_skill_does_not_become_a_suggestion():
    candidate = _candidate(resume_text="Organised a college festival with 150 volunteers.")
    suggestions, not_found = build_resume_evidence(candidate, _job())

    assert suggestions == []
    assert "SQL" in not_found



def test_story_bank_action_fragments_are_turned_into_first_person_sentences():
    candidate = _candidate()
    story = {
        "id": 99,
        "category": "project",
        "title": "Private working label - never paste this",
        "situation": "A local team needed a weekly report from disconnected files.",
        "actions": "Built a consolidated Excel tracker and checked duplicate records",
        "result": "Reduced the time spent preparing the report",
        "learning": "How to validate source data before sharing a dashboard",
        "skills": ["Excel", "data cleaning"],
    }
    materials = build_application_materials(candidate, _job(), [story])
    all_copy = materials["cover_letter_draft"] + " " + " ".join(
        item["answer"] for item in materials["application_answers"]
    )
    assert "Private working label" not in all_copy
    assert "I built a consolidated Excel tracker" in all_copy
    assert "This reduced the time spent preparing the report" in all_copy
    assert "I learned how to validate source data" in all_copy



def test_custom_skill_alias_can_anchor_resume_evidence_without_inventing_text():
    candidate = _candidate(
        skills="SQL",
        resume_text="Used Dataiku DSS to prepare a reporting dataset for a university project.",
    )
    job = _job(
        skills=[],
        description=(
            "Graduate reporting role. Technical skills include Dataiku DSS and SQL "
            "for repeatable weekly business reporting."
        ),
    )
    custom_entries = [{
        "name": "Dataiku",
        "aliases": ["Dataiku DSS"],
        "proficiency": "intermediate",
    }]
    suggestions, not_found = build_resume_evidence(
        candidate,
        job,
        candidate_skill_entries=custom_entries,
    )
    dataiku = next(item for item in suggestions if item["requirement"] == "Dataiku")
    assert dataiku["evidence_quote"] == "Used Dataiku DSS to prepare a reporting dataset for a university project."
    assert "Dataiku" not in not_found
