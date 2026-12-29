from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "style.css").read_text(encoding="utf-8")


def test_frontend_has_unique_ids_and_all_navigation_destinations():
    ids = re.findall(r'\bid=["\']([^"\']+)["\']', HTML)
    assert len(ids) == len(set(ids)), "HTML contains duplicate IDs"

    view_ids = set(re.findall(r'id=["\'](view-[^"\']+)["\']', HTML))
    nav_targets = set(re.findall(r'data-view=["\']([^"\']+)["\']', HTML))
    assert nav_targets == {"discover", "pipeline", "preparation", "profile", "sources"}
    assert {f"view-{target}" for target in nav_targets} <= view_ids

    controls = re.findall(r'aria-controls=["\']([^"\']+)["\']', HTML)
    assert all(control in ids for control in controls)


def test_frontend_top_level_function_declarations_are_unique():
    names = re.findall(r'(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(', JS)
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, f"Duplicate function declarations silently shadow each other: {duplicates}"


def test_inline_event_handlers_call_existing_frontend_functions():
    defined = set(re.findall(r'(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(', JS))
    handlers = re.findall(r'\bon(?:click|change|input|submit|keydown|blur|focus)=["\']([^"\']+)["\']', HTML)
    called = set()
    for handler in handlers:
        called.update(re.findall(r'\b([A-Za-z_$][\w$]*)\s*\(', handler))

    native_or_syntax = {
        "if", "Math", "max", "min", "floor", "ceil", "round", "Number",
        "String", "JSON", "Date", "confirm", "alert", "setTimeout",
        "clearTimeout", "parseInt", "parseFloat",
    }
    missing = sorted(called - defined - native_or_syntax)
    assert not missing, f"Inline controls call missing functions: {missing}"


def test_static_assets_are_versioned_together_and_use_no_remote_font_dependency():
    css_versions = re.findall(r'style\.css\?v=([^"\']+)', HTML)
    js_versions = re.findall(r'app\.js\?v=([^"\']+)', HTML)
    assert css_versions and js_versions
    assert len(set(css_versions)) == 1
    assert len(set(js_versions)) == 1
    assert css_versions[0] == js_versions[0] == "0.17.0"
    assert "fonts.googleapis.com" not in HTML + CSS
    assert "[hidden]{display:none!important}" in CSS
    assert "@media(max-width:880px)" in CSS and ".toast{bottom:92px" in CSS


def test_key_workflows_have_real_controls_and_accessible_feedback():
    required_html = [
        'id="indiaSearchQuery"',
        'id="indiaSearchCategory"',
        'id="indiaSourceBadge"',
        'id="apps"',
        'id="application-notes-' ,
        'id="resumeVersionSelect"',
        'id="saveResumeVersionButton"',
        'id="humanizeButton"',
        'id="sourceStatus"',
        'class="skip-link"',
        'id="batchAutomationPanel"',
        'id="batchRunBtn"',
        'id="batchSaveBtn"',
        'id="batchAutomationResults"',
        'id="batchExternalAiConsent"',
        'id="batchGoogleResumeDoc"',
        'id="integrationStatusRows"',
        'id="candidateSkillName"',
        'id="candidateSkillAliases"',
        'id="candidateSkillProficiency"',
        'id="candidateSkillEvidenceNote"',
        'id="candidateSkillsList"',
    ]
    for marker in required_html:
        if marker.endswith('application-notes-'):
            assert "application-notes-" in JS
        else:
            assert marker in HTML

    assert 'aria-live="polite"' in HTML
    assert "role=\"status\"" in HTML
    assert "function resetDiscoveryFilters()" in JS
    assert "async function saveApplicationNotes(" in JS
    assert "pipeline-row-feedback" in JS
    assert "async function downloadResumeExport(" in JS
    assert "async function markResumeReviewed(" in JS
    assert "async function loadAutomationIntegrationStatus(" in JS
    assert "async function runAutomationBatch(" in JS
    assert "async function saveAutomationSelection(" in JS
    assert "async function syncAutomationSelection(" in JS
    assert "async function importResumeFromGoogleDocs(" in JS
    assert "async function quickPrepJob(" in JS
    assert "function setIntegrationRow(" in JS
    assert "data-quick-prep-job" in JS
    assert "Quick Prep ⚡" in JS
    assert "Unparsed requirements? Check the original job description" in JS
    assert "toggleApify" not in HTML
    assert "async function loadCandidateSkills(" in JS
    assert "function editCandidateSkill(" in JS
    assert "async function saveCandidateSkill(" in JS
    assert "async function deleteCandidateSkill(" in JS
    assert "Still learning:" in JS
    assert "custom_skills" in JS
    assert "function renderJobTrust(" in JS
    assert "Employer posting date" in JS
    assert "review.disclaimer" in JS
    assert "National Career Service: job-fraud advisory" in JS
    assert "trust-freshness" in CSS or ".job-trust-panel" in CSS


def test_small_screen_navigation_and_reduced_motion_have_explicit_rules():
    assert "@media(max-width:880px)" in CSS
    assert "@media(max-width:390px)" in CSS
    assert "prefers-reduced-motion:reduce" in CSS
    assert ".nav-link>span:not(.nav-icon){font-size:10px}" in CSS
    assert ".job-actions button,.job-actions a{font-size:12px" in CSS
