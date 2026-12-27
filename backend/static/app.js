const api = async (path, options = {}) => {
  const response = await fetch(path, options);
  let data = {};
  try { data = await response.json(); } catch (_) {}
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(item => item.msg || "Invalid input").join("; ")
      : data.detail;
    throw new Error(detail || "The request could not be completed.");
  }
  return data;
};

const $ = (id) => document.getElementById(id);
const val = (id) => $(id)?.value?.trim() || "";
const optionalNumber = (id) => val(id) === "" ? null : Number(val(id));
const commaList = (id) => val(id).split(",").map(item => item.trim()).filter(Boolean);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, char => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[char]));

const APPLICATION_STATUSES = ["Saved", "Applied", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"];
let indiaSearchOffset = 0;
let trackedJobIds = new Set();
let toastTimer = null;
let lastSearchPayload = null;

function toast(message, type = "success") {
  const element = $("toast");
  if (!element) return;
  element.textContent = message;
  element.className = "toast show " + type;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.remove("show"), 3400);
}

function setFeedback(id, message, type = "") {
  const element = $(id);
  if (!element) return;
  element.textContent = message || "";
  element.className = "inline-feedback" + (type ? " " + type : "");
}

function showView(name) {
  document.querySelectorAll(".view").forEach(view => view.classList.toggle("active", view.id === "view-" + name));
  document.querySelectorAll(".nav-link").forEach(button => button.classList.toggle("active", button.dataset.view === name));
  const labels = {
    discover: "Discover jobs",
    pipeline: "Application pipeline",
    profile: "My profile & CV",
    sources: "Sources & tools"
  };
  $("topbarSection").textContent = labels[name] || "Workspace";
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (name === "pipeline") loadApplications();
  if (name === "profile") loadProfile();
  if (name === "discover") loadJobs();
  if (name === "sources") loadSourceStatus();
}

document.querySelectorAll(".nav-link").forEach(button => {
  button.addEventListener("click", () => showView(button.dataset.view));
});

function profilePayload() {
  return {
    full_name: val("name"),
    email: val("email"),
    location: val("location"),
    target_roles: val("roles"),
    skills: val("skills"),
    education: val("education"),
    graduation_year: val("graduation_year"),
    phone: val("phone"),
    linkedin_url: val("linkedin_url"),
    github_url: val("github_url"),
    portfolio_url: val("portfolio_url"),
    degree_level: val("degree_level"),
    discipline: val("discipline"),
    cgpa: optionalNumber("cgpa"),
    cgpa_scale: optionalNumber("cgpa_scale")
  };
}

async function saveProfile() {
  try {
    await api("/api/candidate", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profilePayload())
    });
    setFeedback("profileSaveMsg", "Profile saved. Your matching profile is up to date.", "success");
    updateProfileReadiness();
    toast("Profile saved successfully.");
  } catch (error) {
    setFeedback("profileSaveMsg", error.message, "error");
    toast(error.message, "error");
  }
}

async function loadProfile() {
  try {
    const profile = await api("/api/candidate");
    if (!profile) return;
    const fields = {
      name: "full_name", email: "email", location: "location", roles: "target_roles",
      skills: "skills", education: "education", graduation_year: "graduation_year",
      phone: "phone", linkedin_url: "linkedin_url", github_url: "github_url",
      portfolio_url: "portfolio_url", degree_level: "degree_level",
      discipline: "discipline", cgpa: "cgpa", cgpa_scale: "cgpa_scale"
    };
    for (const [id, key] of Object.entries(fields)) {
      const input = $(id);
      if (input) input.value = profile[key] ?? "";
    }
    const initial = (profile.full_name || "G").trim().charAt(0).toUpperCase();
    $("avatarInitial").textContent = initial || "G";
    updateProfileReadiness(profile);
  } catch (error) {
    console.warn("Could not load candidate profile:", error.message);
  }
}

function updateProfileReadiness(profile) {
  const p = profile || profilePayload();
  const checks = [
    p.full_name, p.email, p.location, p.target_roles, p.skills,
    p.education, p.graduation_year, p.degree_level, p.discipline
  ];
  const completed = checks.filter(Boolean).length;
  const percent = Math.round(completed / checks.length * 100);
  $("profileCompletion").textContent = percent + "%";
}

async function uploadResume() {
  const file = $("resume")?.files?.[0];
  if (!file) {
    setFeedback("resumeMsg", "Choose a PDF resume first.", "error");
    return;
  }
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    setFeedback("resumeMsg", "Only PDF resumes are supported.", "error");
    return;
  }
  const form = new FormData();
  form.append("file", file);
  setFeedback("resumeMsg", "Reading your resume…");
  try {
    const result = await api("/api/resume", { method: "POST", body: form });
    setFeedback("resumeMsg", "Extracted " + result.characters_extracted.toLocaleString() + " characters. Resume is ready for matching.", "success");
    toast("Resume processed successfully.");
  } catch (error) {
    setFeedback("resumeMsg", error.message, "error");
  }
}

function setSearchButtonBusy(busy) {
  const button = $("searchButton");
  if (!button) return;
  button.disabled = busy;
  button.innerHTML = busy
    ? '<span class="button-spinner"></span><span>Searching…</span>'
    : '<span>Search jobs</span><span class="button-arrow">↗</span>';
}

async function searchIndiaJobs(offset = 0) {
  const query = val("indiaSearchQuery");
  const message = $("indiaSearchMsg");
  if (query.length < 2) {
    setFeedback("indiaSearchMsg", "Enter at least two characters for your role or skill.", "error");
    $("indiaSearchQuery").focus();
    return;
  }

  const freshersMode = $("freshersMode")?.checked !== false;
  const freshnessDays = Number(val("indiaSearchPosted") || 30);
  const payload = {
    query,
    country_code: "IN",
    city: val("indiaSearchCity"),
    category: val("indiaSearchCategory"),
    seniority: freshersMode ? "intern,junior" : "",
    employment_type: val("indiaSearchEmployment"),
    work_mode: val("indiaSearchWorkMode"),
    posted_within_days: freshnessDays,
    open_within_days: freshnessDays,
    experience_years_max: freshersMode ? Number(val("indiaSearchExperience") || 2) : null,
    include_unspecified_seniority: freshersMode,
    include_unspecified_experience: freshersMode,
    source_type: "",
    limit: 50,
    offset: Math.max(0, Number(offset) || 0)
  };
  lastSearchPayload = payload;
  setSearchButtonBusy(true);
  message.textContent = "Searching India listings and checking duplicate records…";
  message.className = "inline-feedback";
  try {
    const result = await api("/api/jobs/discover/freehire", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    indiaSearchOffset = payload.offset;
    $("q").value = query;
    $("locFilter").value = payload.city;
    const total = Number.isInteger(result.meta?.total) ? result.meta.total.toLocaleString() : null;
    let summary = result.found + " listings returned · " + result.added + " new · " + result.skipped + " already in your workspace";
    if (total) summary += " · " + total + " catalogue matches";
    if (result.meta?.ignored_params?.length) {
      summary += " · Provider ignored: " + result.meta.ignored_params.map(item => item.param || item).join(", ");
    }
    message.textContent = summary;
    message.className = "inline-feedback success";
    $("searchSummary").textContent = "Showing saved workspace records for “" + query + "”" +
      (payload.city ? " in " + payload.city : " across India") + ". Open the original source before applying.";
    $("pageLabel").textContent = "Page " + (Math.floor(indiaSearchOffset / 50) + 1);
    $("indiaPrev").disabled = indiaSearchOffset === 0;
    $("indiaNext").disabled = result.page?.has_more === false || result.found === 0;
    await loadJobs();
    await refreshStats();
    toast(result.added ? result.added + " new opportunities added." : "Search complete. Existing matches are shown below.");
  } catch (error) {
    message.textContent = error.message;
    message.className = "inline-feedback error";
    toast(error.message, "error");
  } finally {
    setSearchButtonBusy(false);
  }
}

async function loadJobs() {
  const root = $("jobs");
  if (!root) return;
  root.innerHTML = '<div class="empty-state"><span class="empty-icon">◌</span><h3>Loading opportunities…</h3></div>';
  try {
    const params = new URLSearchParams({ q: val("q"), location: val("locFilter") });
    const jobs = await api("/api/jobs?" + params.toString());
    renderJobs(jobs);
    $("resultCount").textContent = jobs.length.toLocaleString();
    if (jobs.length >= 500) {
      $("searchSummary").textContent = "Showing the latest 500 matching records. Refine your search to narrow the list.";
    }
  } catch (error) {
    root.innerHTML = '<div class="empty-state"><h3>Could not load jobs</h3><p>' + escapeHtml(error.message) + '</p></div>';
  }
}

function safeHttpUrl(value) {
  try {
    const url = new URL(String(value || "").trim());
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch (_) {
    return "";
  }
}

function sourceLabel(job) {
  const source = String(job.source || "Job listing");
  if (source.startsWith("Freehire")) return "Freehire catalogue";
  if (source.startsWith("Google Jobs")) return "Google Jobs";
  if (source.startsWith("Greenhouse")) return "Greenhouse";
  if (source.startsWith("Lever")) return "Lever";
  if (source.startsWith("Ashby")) return "Ashby";
  return source;
}

function postedLabel(value) {
  if (!value) return "Date not supplied";
  const raw = String(value);
  const parsed = new Date(raw);
  if (!Number.isNaN(parsed.getTime()) && /^(19|20)\d{2}-\d{2}-\d{2}/.test(raw)) {
    const days = Math.max(0, Math.floor((Date.now() - parsed.getTime()) / 86400000));
    if (days === 0) return "Posted today";
    if (days === 1) return "Posted yesterday";
    return "Posted " + days + " days ago";
  }
  return raw.length > 42 ? raw.slice(0, 39) + "…" : raw;
}

function renderJobs(jobs) {
  const root = $("jobs");
  if (!jobs.length) {
    root.innerHTML = '<div class="empty-state"><span class="empty-icon">⌕</span><h3>No matching jobs in your workspace yet.</h3><p>Broaden the filters or run another India search. A zero result here does not mean no vacancies exist on the job boards.</p></div>';
    return;
  }

  root.innerHTML = jobs.map(job => {
    const source = sourceLabel(job);
    const jobUrl = safeHttpUrl(job.url);
    const sourceUrl = safeHttpUrl(job.source_url);
    const freehire = String(job.source || "").startsWith("Freehire");
    const description = String(job.description || "").trim();
    const preview = description.length > 230 ? description.slice(0, 230).trim() + "…" : description;
    const skills = (Array.isArray(job.skills) ? job.skills : []).slice(0, 6);
    const meta = [
      job.location || "Location not specified",
      job.work_mode,
      job.employment_type?.replaceAll("_", " "),
      job.seniority
    ].filter(Boolean);
    const tracked = trackedJobIds.has(job.id);
    const originalLink = sourceUrl && sourceUrl !== jobUrl
      ? '<a href="' + escapeHtml(sourceUrl) + '" target="_blank" rel="noopener noreferrer">Source ↗</a>'
      : "";
    const applyLink = jobUrl
      ? '<a href="' + escapeHtml(jobUrl) + '" target="_blank" rel="noopener noreferrer">' + (freehire ? "Open via Freehire ↗" : "Open listing ↗") + '</a>'
      : "";
    return '<article class="job-card" id="job-' + job.id + '">' +
      '<div class="job-card-top"><div class="company-identity"><div class="company-monogram">' + escapeHtml((job.company || "?").trim().charAt(0).toUpperCase()) + '</div><div class="job-title-wrap"><h3 class="job-title">' + escapeHtml(job.title) + '</h3><p class="job-company">' + escapeHtml(job.company) + ' · ' + escapeHtml(source) + '</p></div></div><span class="job-age">' + escapeHtml(postedLabel(job.posted_at)) + '</span></div>' +
      '<div class="job-meta">' + meta.map((item, index) => '<span class="meta-pill ' + (index === 0 ? "location" : "") + '">' + escapeHtml(item) + '</span>').join("") + '</div>' +
      (skills.length ? '<div class="job-tags">' + skills.map(skill => '<span class="skill-tag">' + escapeHtml(skill) + '</span>').join("") + '</div>' : "") +
      (preview ? '<p class="job-description">' + escapeHtml(preview) + '</p>' : '<p class="job-description">The source did not provide a readable description. Open the original listing for complete details.</p>') +
      (description.length > 230 ? '<details class="job-extra"><summary>Read full description</summary><div class="job-extra-content">' + escapeHtml(description) + '</div></details>' : '') +
      '<div class="job-card-spacer"></div>' +
      '<div class="job-actions">' +
      '<button class="primary-mini" onclick="analyseJob(' + job.id + ',false)">Analyse role</button>' +
      '<button class="soft-mini" onclick="reviewFit(' + job.id + ')">Check my fit</button>' +
      '<button class="outline-mini" ' + (tracked ? "disabled" : "") + ' onclick="saveToPipeline(' + job.id + ')">' + (tracked ? "In pipeline ✓" : "Save role +") + '</button>' +
      applyLink + originalLink +
      '</div><div id="job-result-' + job.id + '" class="job-action-result"></div></article>';
  }).join("");
}

async function refreshStats() {
  try {
    const [jobs, applications] = await Promise.all([
      api("/api/jobs"),
      api("/api/applications")
    ]);
    $("statJobs").textContent = jobs.length.toLocaleString();
    $("statSaved").textContent = applications.filter(item => item.status === "Saved").length.toLocaleString();
    $("statApplied").textContent = applications.filter(item => ["Applied", "Assessment", "Interview", "Offer"].includes(item.status)).length.toLocaleString();
    trackedJobIds = new Set(applications.map(item => item.job_id));
  } catch (error) {
    console.warn("Could not refresh workspace counts:", error.message);
  }
}

async function saveToPipeline(jobId) {
  try {
    const result = await api("/api/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId, status: "Saved" })
    });
    trackedJobIds.add(jobId);
    await loadJobs();
    await refreshStats();
    toast(result.duplicate ? "This role is already in your pipeline." : "Role saved to your pipeline.");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function analyseJob(jobId, applySuggestions = false) {
  const root = $("job-result-" + jobId);
  if (!root) return;
  root.innerHTML = '<div class="match-card">Reading the job description and collecting explicit requirements…</div>';
  try {
    const result = await api("/api/jobs/" + jobId + "/analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apply_suggestions: applySuggestions })
    });
    renderJobAnalysis(jobId, result);
    if (applySuggestions) {
      toast(result.applied_fields?.length
        ? "Confirmed extracted fields were added to this job's eligibility criteria."
        : "No new structured criteria could be safely added.");
    }
  } catch (error) {
    root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
  }
}

function renderJobAnalysis(jobId, result) {
  const data = result.extracted || {};
  const fields = [
    ["Degree", data.degree_levels], ["Disciplines", data.disciplines],
    ["Graduation batches", data.graduation_years], ["Skills", data.skills]
  ].filter(([, values]) => values?.length);
  if (data.min_cgpa !== null && data.min_cgpa !== undefined) fields.push(["Minimum CGPA", [data.min_cgpa + (data.cgpa_scale ? "/" + data.cgpa_scale : "")]]);
  if (data.experience_text) fields.push(["Experience wording", [data.experience_text]]);
  if (data.work_mode) fields.push(["Work mode", [data.work_mode]]);
  if (data.employment_type) fields.push(["Employment", [data.employment_type]]);

  const evidence = (data.evidence || []).map(item =>
    '<li><strong>' + escapeHtml(item.field.replaceAll("_", " ")) + ':</strong> ' + escapeHtml(item.text) + '</li>'
  ).join("");
  const fieldHtml = fields.length
    ? fields.map(([name, values]) => '<div><dt>' + escapeHtml(name) + '</dt><dd>' + escapeHtml(values.join(", ")) + '</dd></div>').join("")
    : '<p>No explicit structured criteria were recognised. The original description remains available below.</p>';

  const root = $("job-result-" + jobId);
  root.innerHTML = '<div class="match-card"><p><strong>Job intelligence · ' + escapeHtml((data.confidence || "low").toUpperCase()) + ' confidence</strong></p>' +
    '<dl class="analysis-grid">' + fieldHtml + '</dl>' +
    (evidence ? '<details><summary>Evidence found in description</summary><ul>' + evidence + '</ul></details>' : '') +
    '<p>' + escapeHtml(data.notice || "") + '</p>' +
    (fields.length ? '<button class="soft-mini" onclick="analyseJob(' + jobId + ',true)">Use detected criteria</button>' : '') +
    '</div>';
}

async function reviewFit(jobId) {
  const root = $("job-result-" + jobId);
  if (!root) return;
  root.innerHTML = '<div class="match-card">Reviewing job requirements and comparing your saved profile…</div>';
  try {
    const [matchResult, eligibility] = await Promise.all([
      api("/api/jobs/" + jobId + "/match"),
      api("/api/jobs/" + jobId + "/eligibility")
    ]);
    const mismatch = eligibility.overall_status === "potentially_ineligible";
    const needsReview = eligibility.overall_status === "needs_confirmation" || eligibility.overall_status === "insufficient_information";
    const score = Number(matchResult.score || 0);
    let recommendation = "Consider this opportunity";
    let explanation = "Review the requirements and missing skills before applying.";
    if (mismatch) {
      recommendation = "Check eligibility before applying";
      explanation = "At least one structured hard criterion does not match your saved profile.";
    } else if (needsReview) {
      recommendation = "Needs a quick review";
      explanation = "Some eligibility criteria are missing or have not been extracted from the job description yet.";
    } else if (score >= 70) {
      recommendation = "Prioritise this opportunity";
      explanation = "Known eligibility criteria match and your resume has a strong heuristic fit.";
    } else if (score < 45) {
      recommendation = "Skill-gap opportunity";
      explanation = "Your current resume has limited evidence for this role's requirements.";
    }

    const rows = Object.entries(matchResult.breakdown || {}).map(([name, item]) =>
      '<div class="eligibility-check"><strong>' + escapeHtml(name) + ' · ' +
      (item.score === null ? "NOT SCORED" : item.score + "%") +
      '</strong><p>' + escapeHtml(item.evidence || item.note || "") + '</p></div>'
    ).join("");
    root.innerHTML = '<div class="match-card"><p class="score">' + escapeHtml(recommendation) + ' · ' + score + '% resume fit</p>' +
      '<p>' + escapeHtml(explanation) + '</p><p><strong>Eligibility:</strong> ' + escapeHtml(eligibility.label) + '</p>' +
      '<p>' + escapeHtml(eligibility.summary) + '</p>' + rows +
      '<p class="muted-copy">' + escapeHtml(matchResult.notice || "Heuristic compatibility indicator, not a hiring probability.") + '</p></div>';
  } catch (error) {
    root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
  }
}

async function checkEligibility(jobId) {
  const root = $("job-result-" + jobId);
  try {
    const result = await api("/api/jobs/" + jobId + "/eligibility");
    renderEligibility(root, result);
  } catch (error) {
    root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
  }
}

function renderEligibility(root, result) {
  const checks = (result.checks || []).map(item =>
    '<div class="eligibility-check"><strong>' + escapeHtml(item.key.replaceAll("_", " ")) + ' · ' + escapeHtml(item.result.toUpperCase()) +
    '</strong><p>' + escapeHtml(item.explanation) + '</p><p>Requirement: ' + escapeHtml(item.requirement) +
    ' · Your record: ' + escapeHtml(item.candidate_value ?? "Not provided") + '</p></div>'
  ).join("");
  root.innerHTML = '<div class="match-card"><p><strong>' + escapeHtml(result.label) + '</strong></p><p>' +
    escapeHtml(result.summary) + '</p>' + checks +
    '<p>' + escapeHtml(result.disclaimer) + '</p></div>';
}

async function makeCoverLetter(jobId) {
  const root = $("job-result-" + jobId);
  try {
    const result = await api("/api/jobs/" + jobId + "/cover-letter", { method: "POST" });
    root.innerHTML = '<div class="match-card"><p><strong>Draft cover letter</strong></p><textarea id="cover-' + jobId + '" rows="8">' +
      escapeHtml(result.draft) + '</textarea><button class="soft-mini" onclick="copyText(\\'cover-' + jobId + '\\')">Copy draft</button><p>' +
      escapeHtml(result.note) + '</p></div>';
  } catch (error) {
    root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
  }
}

async function copyText(id) {
  const value = $(id)?.value || "";
  try {
    await navigator.clipboard.writeText(value);
    toast("Copied to clipboard.");
  } catch (_) {
    $(id)?.select();
    toast("Select the text and copy it with Ctrl+C.");
  }
}

async function loadApplications() {
  const root = $("apps");
  if (!root) return;
  try {
    const filter = val("pipelineFilter");
    const params = filter ? "?status=" + encodeURIComponent(filter) : "";
    const items = await api("/api/applications" + params);
    trackedJobIds = new Set(items.map(item => item.job_id));
    renderPipeline(items);
    await refreshStats();
  } catch (error) {
    root.innerHTML = '<div class="pipeline-empty">' + escapeHtml(error.message) + '</div>';
  }
}

function renderPipeline(items) {
  const root = $("apps");
  const allStatuses = APPLICATION_STATUSES;
  const counts = Object.fromEntries(allStatuses.map(status => [status, 0]));
  // Counts for the summary are calculated from all rows when not filtered.
  items.forEach(item => { counts[item.status] = (counts[item.status] || 0) + 1; });
  const categories = [
    ["Saved", "Saved"], ["Applied", "Applied"], ["Assessment", "Assessment"],
    ["Interview", "Interview"], ["Offer", "Offers"]
  ];
  $("pipelineStats").innerHTML = categories.map(([key, label]) =>
    '<div class="pipeline-stat"><strong>' + (counts[key] || 0) + '</strong><span>' + label + '</span></div>'
  ).join("");

  if (!items.length) {
    root.innerHTML = '<div class="pipeline-empty">No opportunities in this view yet. Save a role from Discover to add it here.</div>';
    return;
  }
  root.innerHTML = items.map(item => {
    const applyUrl = safeHttpUrl(item.job_url);
    return '<article class="pipeline-item"><div class="pipeline-role"><strong>' + escapeHtml(item.job_title) +
      ' · ' + escapeHtml(item.company) + '</strong><small>' + escapeHtml(item.location || "Location not specified") +
      ' · ' + escapeHtml(item.source || "Saved job") + '</small></div><div class="pipeline-source">' +
      (item.applied_at ? "Added " + escapeHtml(new Date(item.applied_at).toLocaleDateString()) : "") +
      '</div><select aria-label="Update status for ' + escapeHtml(item.job_title) + '" onchange="updateApplication(' + item.id + ',this.value)">' +
      allStatuses.map(status => '<option ' + (item.status === status ? "selected" : "") + '>' + status + '</option>').join("") +
      '</select>' + (applyUrl ? '<a href="' + escapeHtml(applyUrl) + '" target="_blank" rel="noopener noreferrer">Open source ↗</a>' : '<span></span>') +
      '</article>';
  }).join("");
}

async function updateApplication(id, status) {
  try {
    await api("/api/applications/" + id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status })
    });
    toast("Pipeline status updated.");
    await loadApplications();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function addJob() {
  try {
    const result = await api("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: val("jobTitle"), company: val("company"),
        location: val("jobLocation") || "Not specified",
        url: val("jobUrl"), description: val("description"), source: "User submitted"
      })
    });
    toast(result.duplicate ? "This listing is already saved." : "Opportunity added.");
    ["jobTitle", "company", "jobLocation", "jobUrl", "description"].forEach(id => { if ($(id)) $(id).value = ""; });
    loadJobs();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function importCSV() {
  const file = $("csvFile")?.files?.[0];
  if (!file) {
    setFeedback("csvMsg", "Choose a CSV file first.", "error");
    return;
  }
  const form = new FormData();
  form.append("file", file);
  try {
    const result = await api("/api/jobs/import-csv", { method: "POST", body: form });
    setFeedback("csvMsg", result.added + " added · " + result.skipped + " duplicates/invalid rows skipped.", "success");
    loadJobs();
  } catch (error) {
    setFeedback("csvMsg", error.message, "error");
  }
}

async function searchGoogleJobs() {
  const query = val("googleJobsQuery");
  if (query.length < 2) return setFeedback("googleJobsMsg", "Enter at least two characters.", "error");
  setFeedback("googleJobsMsg", "Searching Google Jobs…");
  try {
    const result = await api("/api/jobs/discover/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, location: val("googleJobsLocation") || "India", limit: 20 })
    });
    setFeedback("googleJobsMsg", result.found + " returned · " + result.added + " new · " + result.skipped + " duplicates.", "success");
    $("q").value = query;
    $("locFilter").value = "";
    showView("discover");
    await loadJobs();
    await refreshStats();
  } catch (error) {
    setFeedback("googleJobsMsg", error.message, "error");
  }
}

function buildPlatformSearchLinks() {
  const query = val("platformQuery");
  const location = val("platformLocation") || "India";
  const root = $("platformSearchLinks");
  if (!query) return root.textContent = "Enter role keywords first.";
  const city = location.split(",")[0].trim() || "India";
  const slug = value => String(value).toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const scoped = domain => "https://www.google.com/search?" + new URLSearchParams({ q: "site:" + domain + " " + query + " " + location });
  const links = [
    ["LinkedIn Jobs", "https://www.linkedin.com/jobs/search/?" + new URLSearchParams({ keywords: query, location })],
    ["Naukri", "https://www.naukri.com/" + slug(query) + "-jobs-in-" + slug(city)],
    ["Indeed India", "https://in.indeed.com/jobs?" + new URLSearchParams({ q: query, l: location })],
    ["Foundit", scoped("foundit.in")], ["Internshala", scoped("internshala.com")],
    ["Instahyre", scoped("instahyre.com")], ["Cutshort", scoped("cutshort.io")],
    ["Wellfound", scoped("wellfound.com")], ["Freshersworld", scoped("freshersworld.com")],
    ["Apna", scoped("apna.co")]
  ];
  root.innerHTML = links.map(([label, url]) =>
    '<a class="platform-link" href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(label) + ' ↗</a>'
  ).join("");
}

async function discoverCompanyBoard() {
  const careerUrl = val("companyBoardUrl");
  if (!careerUrl) return setFeedback("companyBoardMsg", "Enter one employer board URL.", "error");
  setFeedback("companyBoardMsg", "Checking board…");
  try {
    const result = await api("/api/jobs/discover/company-board", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ career_url: careerUrl, query: val("companyBoardQuery"), limit: 50 })
    });
    setFeedback("companyBoardMsg", result.found + " found · " + result.added + " new · " + result.skipped + " duplicates.", "success");
    showView("discover");
    await loadJobs();
  } catch (error) {
    setFeedback("companyBoardMsg", error.message, "error");
  }
}

async function discoverJobSources() {
  const sites = val("discoverSites").split(",").map(item => item.trim().toLowerCase()).filter(Boolean);
  if (!sites.length) return setFeedback("discoverMsg", "Enter an allowed source ID or use India-first search.", "error");
  try {
    const status = await api("/api/jobs/sources");
    if (!status.jobspy?.installed) return setFeedback("discoverMsg", "JobSpy is not installed. This tool is optional.", "error");
    const missing = sites.filter(site => !(status.jobspy.allowed_sites || []).includes(site));
    if (missing.length) return setFeedback("discoverMsg", "Not enabled in JOBSPY_ALLOWED_SITES: " + missing.join(", "), "error");
    const restricted = sites.filter(site => ["linkedin", "naukri", "indeed"].includes(site));
    const notAuthorised = restricted.filter(site => !(status.jobspy.authorized_sites || []).includes(site));
    if (notAuthorised.length) return setFeedback("discoverMsg", "Written permission required for: " + notAuthorised.join(", "), "error");
    setFeedback("discoverMsg", "Searching selected sources…");
    const result = await api("/api/jobs/discover", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: val("discoverQuery"), location: val("discoverLocation") || "India",
        sites, results_wanted: 10, hours_old: Number(val("discoverHours") || 72)
      })
    });
    setFeedback("discoverMsg", result.found + " found · " + result.added + " new · " + result.skipped + " duplicates.", "success");
    showView("discover");
    await loadJobs();
  } catch (error) {
    setFeedback("discoverMsg", error.message, "error");
  }
}

async function loadSourceStatus() {
  try {
    const status = await api("/api/jobs/sources");
    const parts = [
      status.freehire.enabled ? "Freehire enabled" : "Freehire disabled",
      status.google_jobs?.enabled ? "Google Jobs enabled" : "Google Jobs optional",
      status.jobspy?.installed ? "JobSpy installed" : "JobSpy optional"
    ];
    $("sourceStatus").textContent = parts.join(" · ") + ". LinkedIn, Naukri and Indeed open as native searches.";
  } catch (error) {
    $("sourceStatus").textContent = "Could not read source status: " + error.message;
  }
}

function renderAppsCounts(items) {
  const counts = Object.fromEntries(APPLICATION_STATUSES.map(status => [status, 0]));
  items.forEach(item => { counts[item.status] = (counts[item.status] || 0) + 1; });
  const categories = [["Saved", "Saved"], ["Applied", "Applied"], ["Assessment", "Assessment"], ["Interview", "Interview"], ["Offer", "Offers"]];
  $("pipelineStats").innerHTML = categories.map(([key, label]) =>
    '<div class="pipeline-stat"><strong>' + (counts[key] || 0) + '</strong><span>' + label + '</span></div>'
  ).join("");
}

function renderPipeline(items) {
  const root = $("apps");
  if (!items.length) {
    root.innerHTML = '<div class="pipeline-empty">No opportunities in this view yet. Save a role from Discover to start your pipeline.</div>';
    return;
  }
  root.innerHTML = items.map(item => {
    const url = safeHttpUrl(item.job_url);
    return '<article class="pipeline-item"><div class="pipeline-role"><strong>' + escapeHtml(item.job_title) + ' · ' + escapeHtml(item.company) +
      '</strong><small>' + escapeHtml(item.location || "Location not specified") + ' · ' + escapeHtml(item.source || "Saved listing") + '</small></div>' +
      '<div class="pipeline-source">' + (item.applied_at ? "Added " + escapeHtml(new Date(item.applied_at).toLocaleDateString()) : "") + '</div>' +
      '<select aria-label="Update status for ' + escapeHtml(item.job_title) + '" onchange="updateApplication(' + item.id + ',this.value)">' +
      APPLICATION_STATUSES.map(status => '<option ' + (item.status === status ? "selected" : "") + '>' + status + '</option>').join("") +
      '</select>' + (url ? '<a href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">Open source ↗</a>' : '<span></span>') +
      '</article>';
  }).join("");
}

async function loadApplications() {
  try {
    const filter = val("pipelineFilter");
    const items = await api("/api/applications" + (filter ? "?status=" + encodeURIComponent(filter) : ""));
    renderPipeline(items);
    renderAppsCounts(items);
    trackedJobIds = new Set(items.map(item => item.job_id));
    await refreshStats();
  } catch (error) {
    $("apps").innerHTML = '<div class="pipeline-empty">' + escapeHtml(error.message) + '</div>';
  }
}

async function updateApplication(id, status) {
  try {
    await api("/api/applications/" + id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status })
    });
    toast("Application status updated.");
    await loadApplications();
  } catch (error) {
    toast(error.message, "error");
  }
}

async function refreshStats() {
  try {
    const [jobs, applications] = await Promise.all([api("/api/jobs"), api("/api/applications")]);
    $("statJobs").textContent = jobs.length.toLocaleString();
    $("statSaved").textContent = applications.filter(item => item.status === "Saved").length.toLocaleString();
    $("statApplied").textContent = applications.filter(item => ["Applied", "Assessment", "Interview", "Offer"].includes(item.status)).length.toLocaleString();
    trackedJobIds = new Set(applications.map(item => item.job_id));
  } catch (error) {
    console.warn("Could not refresh dashboard metrics:", error.message);
  }
}

async function loadEverything() {
  await loadProfile();
  await Promise.all([loadJobs(), refreshStats(), loadSourceStatus()]);
}

loadEverything();
