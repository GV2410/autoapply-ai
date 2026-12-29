const api = async (path, options = {}) => {
  const response = await fetch(path, options);
  let data = {};
  try { data = await response.json(); } catch (_) {}
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(item => item.msg || "Invalid input").join("; ")
      : data.detail;
    const error = new Error(detail || "The request could not be completed.");
    error.status = response.status;
    error.data = data;
    throw error;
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
let preparationData = null;
let preparationApplicationId = null;
let currentResumeVersionData = null;
let lastAutomationBatchRun = null;
let automationIntegrationStatus = null;
let candidateSkillRecords = [];
let editingCandidateSkillId = null;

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
  document.querySelectorAll(".view").forEach(view => {
    const active = view.id === "view-" + name;
    view.classList.toggle("active", active);
    view.setAttribute("aria-hidden", String(!active));
  });
  document.querySelectorAll(".nav-link").forEach(button => {
    const active = button.dataset.view === name;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const labels = {
    discover: "Discover jobs",
    pipeline: "Application pipeline",
    preparation: "Preparation studio",
    profile: "My profile & CV",
    sources: "Sources & tools"
  };
  $("topbarSection").textContent = labels[name] || "Workspace";
  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
  window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
  if (name === "pipeline") loadApplications();
  if (name === "preparation") {
    loadPreparationList(preparationApplicationId);
    loadLocalWriterStatus();
  }
  if (name === "profile") {
    loadProfile();
    loadCandidateSkills();
    loadCandidateStories();
  }
  if (name === "discover") loadJobs();
  if (name === "sources") {
    loadSourceStatus();
    loadAutomationIntegrationStatus();
  }
}

document.querySelectorAll(".nav-link").forEach(button => {
  button.addEventListener("click", () => showView(button.dataset.view));
});

$("indiaSearchQuery")?.addEventListener("input", event => {
  event.currentTarget.dataset.userEdited = "true";
});
$("indiaSearchCity")?.addEventListener("change", event => {
  event.currentTarget.dataset.userEdited = "true";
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
    cgpa_scale: optionalNumber("cgpa_scale"),
    voice_preference: val("voice_preference") || "natural",
    voice_sample: val("voice_sample")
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
    await loadCandidateSkills();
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
      discipline: "discipline", cgpa: "cgpa", cgpa_scale: "cgpa_scale",
      voice_preference: "voice_preference", voice_sample: "voice_sample"
    };
    for (const [id, key] of Object.entries(fields)) {
      const input = $(id);
      if (input) input.value = profile[key] ?? "";
    }
    const initial = (profile.full_name || "G").trim().charAt(0).toUpperCase();
    $("avatarInitial").textContent = initial || "G";
    updateProfileReadiness(profile);

    // Use candidate preferences as a starting point without overriding fields
    // the candidate has already edited during this browser session.
    const searchRole = $("indiaSearchQuery");
    if (searchRole && !searchRole.dataset.userEdited && profile.target_roles) {
      const preferredRole = String(profile.target_roles).split(/[,;\n]/).map(item => item.trim()).find(Boolean);
      if (preferredRole) searchRole.value = preferredRole;
    }
    const searchCity = $("indiaSearchCity");
    if (searchCity && !searchCity.dataset.userEdited && profile.location) {
      const preferredCity = String(profile.location).split(",")[0].trim().toLowerCase();
      const option = [...searchCity.options].find(item => item.value.trim().toLowerCase() === preferredCity || item.text.trim().toLowerCase() === preferredCity);
      if (option) searchCity.value = option.value;
    }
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

async function loadCandidateSkills() {
  const root = $("candidateSkillsList");
  if (!root) return;
  try {
    candidateSkillRecords = await api("/api/candidate/skills");
    renderCandidateSkills(candidateSkillRecords);
  } catch (error) {
    root.innerHTML = '<div class="prep-placeholder">' + escapeHtml(error.message) + '</div>';
  }
}

function renderCandidateSkills(skills) {
  const root = $("candidateSkillsList");
  if (!root) return;
  if (!skills.length) {
    root.innerHTML = '<div class="prep-placeholder"><strong>No custom skills yet.</strong><p>Add a skill such as Dataiku, VBA or a specialised finance tool when it is missing from the built-in catalogue.</p></div>';
    return;
  }
  const categoryLabels = {
    analytics: "Analytics / BI",
    data_engineering: "Data engineering",
    cloud_devops: "Cloud / DevOps",
    programming: "Programming",
    machine_learning: "Machine learning / AI",
    finance: "Finance",
    business: "Business",
    other: "Other"
  };
  const levelLabels = {
    learning: "Learning",
    beginner: "Beginner",
    intermediate: "Intermediate",
    advanced: "Advanced"
  };
  const sourceLabels = {
    self_reported: "Self-reported",
    coursework: "Coursework",
    project: "Project",
    internship: "Internship",
    freelance: "Freelance",
    self_study: "Self-study",
    work: "Work experience"
  };
  root.innerHTML = skills.map(item => {
    const aliases = (item.aliases || []).length
      ? '<p class="candidate-skill-aliases"><b>Aliases:</b> ' + item.aliases.map(escapeHtml).join(" · ") + '</p>' : "";
    const note = item.evidence_note
      ? '<p class="candidate-skill-evidence"><b>Evidence note:</b> ' + escapeHtml(item.evidence_note) + '</p>' : "";
    return '<article class="candidate-skill-item">' +
      '<div class="candidate-skill-main"><h3>' + escapeHtml(item.name) + '</h3><div class="candidate-skill-meta">' +
      '<span>' + escapeHtml(categoryLabels[item.category] || "Other") + '</span>' +
      '<span class="skill-level ' + escapeHtml(item.proficiency) + '">' + escapeHtml(levelLabels[item.proficiency] || item.proficiency) + '</span>' +
      '<span>' + escapeHtml(sourceLabels[item.evidence_type] || "Self-reported") + '</span></div>' +
      aliases + note +
      '<p class="candidate-skill-disclaimer">Candidate-provided profile detail; not independently verified.</p></div>' +
      '<div class="candidate-skill-actions"><button class="quiet-button" onclick="editCandidateSkill(' + Number(item.id) + ')">Edit</button>' +
      '<button class="story-delete" onclick="deleteCandidateSkill(' + Number(item.id) + ')" aria-label="Remove ' + escapeHtml(item.name) + '">Remove</button></div>' +
      '</article>';
  }).join("");
}

function resetCandidateSkillForm() {
  editingCandidateSkillId = null;
  ["candidateSkillName", "candidateSkillAliases", "candidateSkillEvidenceNote"].forEach(id => {
    if ($(id)) $(id).value = "";
  });
  if ($("candidateSkillCategory")) $("candidateSkillCategory").value = "other";
  if ($("candidateSkillProficiency")) $("candidateSkillProficiency").value = "beginner";
  if ($("candidateSkillEvidenceType")) $("candidateSkillEvidenceType").value = "self_reported";
  if ($("candidateSkillSaveButton")) $("candidateSkillSaveButton").textContent = "Add custom skill ↗";
  if ($("candidateSkillCancelButton")) $("candidateSkillCancelButton").hidden = true;
  setFeedback("candidateSkillFeedback", "");
}

function editCandidateSkill(skillId) {
  const item = candidateSkillRecords.find(skill => Number(skill.id) === Number(skillId));
  if (!item) return;
  editingCandidateSkillId = Number(skillId);
  $("candidateSkillName").value = item.name || "";
  $("candidateSkillAliases").value = (item.aliases || []).join(", ");
  $("candidateSkillCategory").value = item.category || "other";
  $("candidateSkillProficiency").value = item.proficiency || "beginner";
  $("candidateSkillEvidenceType").value = item.evidence_type || "self_reported";
  $("candidateSkillEvidenceNote").value = item.evidence_note || "";
  $("candidateSkillSaveButton").textContent = "Save skill changes";
  $("candidateSkillCancelButton").hidden = false;
  setFeedback("candidateSkillFeedback", "Editing " + item.name + ". Save to update this skill.");
  $("candidateSkillName").focus();
}

async function saveCandidateSkill() {
  const name = val("candidateSkillName");
  if (name.length < 2) {
    setFeedback("candidateSkillFeedback", "Enter a skill name with at least two characters.", "error");
    $("candidateSkillName").focus();
    return;
  }
  const payload = {
    name,
    aliases: commaList("candidateSkillAliases"),
    category: val("candidateSkillCategory") || "other",
    proficiency: val("candidateSkillProficiency") || "beginner",
    evidence_type: val("candidateSkillEvidenceType") || "self_reported",
    evidence_note: val("candidateSkillEvidenceNote")
  };
  const button = $("candidateSkillSaveButton");
  if (button) button.disabled = true;
  try {
    const path = editingCandidateSkillId
      ? "/api/candidate/skills/" + editingCandidateSkillId
      : "/api/candidate/skills";
    await api(path, {
      method: editingCandidateSkillId ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    resetCandidateSkillForm();
    await loadCandidateSkills();
    toast("Skill profile updated. Matching will use your new skill aliases.");
  } catch (error) {
    setFeedback("candidateSkillFeedback", error.message, "error");
    toast(error.message, "error");
  } finally {
    if (button) button.disabled = false;
  }
}

async function deleteCandidateSkill(skillId) {
  const item = candidateSkillRecords.find(skill => Number(skill.id) === Number(skillId));
  if (!item || !window.confirm("Remove " + item.name + " and its aliases from your custom skill profile?")) return;
  try {
    await api("/api/candidate/skills/" + Number(skillId), { method: "DELETE" });
    if (editingCandidateSkillId === Number(skillId)) resetCandidateSkillForm();
    await loadCandidateSkills();
    toast("Custom skill removed from your profile.");
  } catch (error) {
    toast(error.message, "error");
  }
}

async function loadCandidateStories() {
  const root = $("candidateStories");
  if (!root) return;
  try {
    const stories = await api("/api/candidate/stories");
    renderCandidateStories(stories);
  } catch (error) {
    root.innerHTML = '<div class="prep-placeholder">' + escapeHtml(error.message) + '</div>';
  }
}

function renderCandidateStories(stories) {
  const root = $("candidateStories");
  if (!root) return;
  if (!stories.length) {
    root.innerHTML = '<div class="prep-placeholder"><strong>No stories added yet.</strong><p>Start with one internship or project. A few specific examples work better than a long generic biography.</p></div>';
    return;
  }
  root.innerHTML = stories.map(story => {
    const skills = (story.skills || []).map(skill => '<span class="skill-tag">' + escapeHtml(skill) + '</span>').join("");
    return '<article class="candidate-story"><div class="candidate-story-head"><div><span class="story-category">' +
      escapeHtml(String(story.category || "project").replaceAll("_", " ")) + '</span><h3>' + escapeHtml(story.title) +
      '</h3></div><button class="story-delete" onclick="deleteCandidateStory(' + story.id + ')" aria-label="Delete ' + escapeHtml(story.title) + '">Remove</button></div>' +
      '<p><b>Context:</b> ' + escapeHtml(story.situation) + '</p><p><b>Your actions:</b> ' + escapeHtml(story.actions) + '</p>' +
      (story.result ? '<p><b>Result:</b> ' + escapeHtml(story.result) + '</p>' : '') +
      (story.learning ? '<p><b>Learning:</b> ' + escapeHtml(story.learning) + '</p>' : '') +
      (skills ? '<div class="job-tags">' + skills + '</div>' : '') +
      '</article>';
  }).join("");
}

async function saveCandidateStory() {
  const title = val("storyTitle");
  const situation = val("storySituation");
  const actions = val("storyActions");
  if (title.length < 3 || situation.length < 10 || actions.length < 10) {
    setFeedback("storySaveMsg", "Add a title, the context and what you personally did.", "error");
    return;
  }
  try {
    await api("/api/candidate/stories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        category: val("storyCategory") || "project",
        title,
        situation,
        actions,
        result: val("storyResult"),
        learning: val("storyLearning"),
        skills: commaList("storySkills")
      })
    });
    ["storyTitle", "storySituation", "storyActions", "storyResult", "storyLearning", "storySkills"].forEach(id => { $(id).value = ""; });
    setFeedback("storySaveMsg", "Story saved locally. It can now support role-specific answers.", "success");
    await loadCandidateStories();
    toast("Experience story added.");
  } catch (error) {
    setFeedback("storySaveMsg", error.message, "error");
  }
}

async function deleteCandidateStory(storyId) {
  if (!window.confirm("Remove this story from your private Story Bank?")) return;
  try {
    await api("/api/candidate/stories/" + storyId, { method: "DELETE" });
    await loadCandidateStories();
    toast("Story removed.");
  } catch (error) {
    toast(error.message, "error");
  }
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
  button.setAttribute("aria-busy", String(busy));
  button.innerHTML = busy
    ? '<span class="button-spinner"></span><span>Searching…</span>'
    : '<span>Search jobs</span><span class="button-arrow">↗</span>';
}

function resetDiscoveryFilters() {
  const defaults = {
    indiaSearchCity: "",
    indiaSearchCategory: "",
    indiaSearchEmployment: "full_time,internship",
    indiaSearchWorkMode: "",
    indiaSearchPosted: "30",
    indiaSearchExperience: "2"
  };
  for (const [id, value] of Object.entries(defaults)) {
    const control = $(id);
    if (control) control.value = value;
  }
  if ($("freshersMode")) $("freshersMode").checked = true;
  if ($("indiaSearchCity")) delete $("indiaSearchCity").dataset.userEdited;
  searchIndiaJobs(0);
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
    experience_years_max: freshersMode ? Number(val("indiaSearchExperience") || 2) : null,
    include_unspecified_seniority: freshersMode,
    include_unspecified_experience: freshersMode,
    limit: 20,
    offset: Math.max(0, Number(offset) || 0)
  };
  lastSearchPayload = payload;
  setSearchButtonBusy(true);
  message.textContent = "Searching India job sources in parallel…";
  message.className = "inline-feedback";
  try {
    const result = await api("/api/jobs/discover/india", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    indiaSearchOffset = payload.offset;
    $("q").value = query;
    $("locFilter").value = payload.city;
    const sourceSummary = Object.entries(result.sources || {}).map(([name, item]) => {
      if (item.status === "success") {
        return name + ": " + item.found + " found, " + item.added + " new";
      }
      if (item.status === "error") return name + ": unavailable";
      if (item.status === "filtered") return name + ": filtered";
      return name + ": not configured";
    });
    const summary = result.found + " listings returned · " + result.added +
      " new · " + result.skipped + " duplicates. " + sourceSummary.join(" | ");
    const successes = Object.values(result.sources || {}).filter(item => item.status === "success").length;
    message.textContent = successes
      ? summary
      : summary + " No provider completed this search. Open Sources & tools to configure a catalogue or check the provider status.";
    message.className = successes ? "inline-feedback success" : "inline-feedback error";
    $("searchSummary").textContent = "Showing local workspace matches for “" + query + "”" +
      (payload.city ? " in " + payload.city + " plus India-eligible remote roles" : " across India") +
      ". Sources are checked independently; open the original employer listing before applying.";
    $("pageLabel").textContent = "Source batch " + (Math.floor(indiaSearchOffset / 20) + 1);
    $("indiaNext").disabled = result.page?.has_more === false;
    await loadJobs();
    await refreshStats();
    toast(result.added ? result.added + " new opportunities added from " + successes + " sources." : "Source search complete. No new unique listings were added.");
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
  root.setAttribute("aria-busy", "true");
  root.innerHTML = '<div class="job-skeleton" aria-hidden="true"><span></span><span></span><span></span><span></span></div>';
  try {
    const params = new URLSearchParams({ q: val("q"), location: val("locFilter") });
    const jobs = await api("/api/jobs?" + params.toString());
    renderJobs(jobs);
    $("resultCount").textContent = jobs.length.toLocaleString();
    if (jobs.length >= 500) {
      $("searchSummary").textContent = "Showing up to 500 matching workspace records. Use source search and its next-batch control to discover more.";
    }
  } catch (error) {
    root.innerHTML = '<div class="empty-state" role="alert"><h3>Could not load opportunities</h3><p>' + escapeHtml(error.message) + '</p><button class="secondary-button" onclick="loadJobs()">Try again</button></div>';
  } finally {
    root.setAttribute("aria-busy", "false");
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
  if (source.startsWith("Freehire")) {
    const provider = source.split("·").slice(1).join("·").trim();
    return provider ? "Freehire · " + provider : "Freehire catalogue";
  }
  if (source.startsWith("Google Jobs")) return "Google Jobs";
  if (source.startsWith("Greenhouse")) return "Greenhouse";
  if (source.startsWith("Lever")) return "Lever";
  if (source.startsWith("Ashby")) return "Ashby";
  return source;
}

function postedLabel(value, source = "") {
  if (!value) return "Date not supplied";
  const raw = String(value);
  const parsed = new Date(raw);
  const prefix = source === "Himalayas" ? "Updated" : "Posted";
  if (!Number.isNaN(parsed.getTime())) {
    const days = Math.max(0, Math.floor((Date.now() - parsed.getTime()) / 86400000));
    if (days === 0) return prefix + " today";
    if (days === 1) return prefix + " yesterday";
    return prefix + " " + days + " days ago";
  }
  return raw.length > 42 ? raw.slice(0, 39) + "…" : raw;
}

function trustDateLabel(value) {
  if (!value) return "Not supplied";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleDateString();
}

function renderJobTrust(job) {
  const report = job.trust_report || {};
  const provenance = report.provenance || {};
  const freshness = report.freshness || {};
  const review = report.review || {};
  const level = ["high", "review", "check"].includes(review.level) ? review.level : "clear";
  const signals = Array.isArray(review.signals) ? review.signals : [];
  const signalHtml = signals.length
    ? '<ul class="job-trust-signals">' + signals.map(signal =>
        '<li class="trust-signal ' + escapeHtml(signal.severity || "info") + '">' +
        '<strong>' + escapeHtml(signal.title || "Review signal") + '</strong>' +
        '<span>' + escapeHtml(signal.detail || "") + '</span></li>'
      ).join("") + '</ul>'
    : '<p class="trust-no-signals">No obvious warning patterns were detected in the saved text. This does not prove the vacancy or employer is genuine.</p>';
  const alternateSources = Array.isArray(provenance.alternate_sources) ? provenance.alternate_sources : [];
  const alternateUrls = Array.isArray(provenance.alternate_source_urls) ? provenance.alternate_source_urls : [];
  const altHtml = alternateSources.length
    ? '<div class="trust-detail-row"><span>Also found via</span><strong>' + alternateSources.map(escapeHtml).join(" · ") + '</strong></div>' : "";
  const altLinks = alternateUrls.length
    ? '<div class="trust-alternate-links">' + alternateUrls.slice(0, 4).map((url, index) => {
        const safe = safeHttpUrl(url);
        return safe ? '<a href="' + escapeHtml(safe) + '" target="_blank" rel="noopener noreferrer">Alternate source ' + (index + 1) + ' ↗</a>' : "";
      }).join("") + '</div>' : "";
  const repost = Number(freshness.repost_count || 0);
  const contentChanged = freshness.content_changed_at
    ? '<div class="trust-detail-row"><span>Listing text last changed</span><strong>' + escapeHtml(trustDateLabel(freshness.content_changed_at)) + '</strong></div>' : "";
  return '<details class="job-trust-panel">' +
    '<summary><span class="trust-status ' + level + '">' + escapeHtml(review.label || "Check listing details") + '</span><span class="trust-summary-hint">Trust & freshness · Details</span></summary>' +
    '<div class="job-trust-body">' +
      '<div class="job-trust-grid">' +
        '<div class="trust-detail-row"><span>Source type</span><strong>' + escapeHtml(provenance.label || "Not established") + '</strong></div>' +
        '<div class="trust-detail-row"><span>Provider</span><strong>' + escapeHtml(provenance.source || job.source || "Unknown") + '</strong></div>' +
        '<div class="trust-detail-row"><span>Employer posting date</span><strong>' + escapeHtml(trustDateLabel(freshness.posted_at)) + '</strong></div>' +
        '<div class="trust-detail-row"><span>Posting-age assessment</span><strong>' + escapeHtml(freshness.posting_status || "Date not supplied") + '</strong></div>' +
        '<div class="trust-detail-row"><span>First added to AutoApply</span><strong>' + escapeHtml(trustDateLabel(freshness.first_seen_at)) + '</strong></div>' +
        '<div class="trust-detail-row"><span>Last seen in a provider search</span><strong>' + escapeHtml(trustDateLabel(freshness.last_seen_at)) + '</strong></div>' +
        '<div class="trust-detail-row"><span>Observation</span><strong>' + escapeHtml(freshness.observation_status || "Not available") + '</strong></div>' +
        '<div class="trust-detail-row"><span>Reposts with a newer source date</span><strong>' + repost + '</strong></div>' +
        (freshness.source_updated_at ? '<div class="trust-detail-row"><span>Source-reported update</span><strong>' + escapeHtml(trustDateLabel(freshness.source_updated_at)) + ' · ' + escapeHtml(freshness.source_update_status || "") + '</strong></div>' : '') +
        contentChanged +
        (provenance.source_host ? '<div class="trust-detail-row"><span>Source domain</span><strong>' + escapeHtml(provenance.source_host) + '</strong></div>' : '') +
        (provenance.application_host ? '<div class="trust-detail-row"><span>Application domain</span><strong>' + escapeHtml(provenance.application_host) + '</strong></div>' : '') +
        altHtml +
      '</div>' +
      altLinks +
      '<div class="trust-review-signals"><h4>Signals to review</h4>' + signalHtml + '</div>' +
      '<p class="trust-disclaimer">' + escapeHtml(review.disclaimer || "These are rule-based review signals, not an employer verification.") + '</p>' +
      '<a class="trust-advisory-link" href="https://jan-sampark.nic.in/campaigns/2023/16-Aug/NCS3/index.html" target="_blank" rel="noopener noreferrer">India National Career Service: job-fraud advisory ↗</a>' +
    '</div></details>';
}

function renderJobs(jobs) {
  const root = $("jobs");
  if (!jobs.length) {
    root.innerHTML = '<div class="empty-state"><span class="empty-icon">⌕</span><h3>No matching jobs in your workspace yet.</h3><p>Broaden the filters or search another role. This only describes your current workspace results, not every vacancy on Indian job boards.</p><button class="secondary-button" onclick="resetDiscoveryFilters()">Search this role across India</button></div>';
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
    const salaryKnown = (job.salary_min !== null && job.salary_min !== undefined) || (job.salary_max !== null && job.salary_max !== undefined);
    const money = value => Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 });
    const salaryLabel = salaryKnown
      ? (job.salary_currency || "") + " " + [job.salary_min, job.salary_max].filter(value => value !== null && value !== undefined).map(money).join("–") +
        (job.salary_period ? " / " + job.salary_period : " · period not supplied")
      : "";
    const meta = [
      job.location || "Location not specified",
      job.work_mode,
      job.employment_type?.replaceAll("_", " "),
      job.seniority,
      salaryLabel
    ].filter(Boolean);
    const trustMarkup = renderJobTrust(job);
    const tracked = trackedJobIds.has(job.id);
    const sourceAttribution = job.source === "Adzuna"
      ? '<a class="adzuna-attribution" href="' + escapeHtml(sourceUrl || "https://www.adzuna.in/") + '" target="_blank" rel="noopener noreferrer" aria-label="Adzuna source">Adzuna</a>'
      : job.source === "Himalayas"
        ? '<a class="himalayas-attribution" href="' + escapeHtml(sourceUrl || "https://himalayas.app") + '" target="_blank" rel="noopener noreferrer" aria-label="Himalayas source">Himalayas ↗</a>'
        : sourceUrl && sourceUrl !== jobUrl
          ? '<a href="' + escapeHtml(sourceUrl) + '" target="_blank" rel="noopener noreferrer">Source ↗</a>'
          : "";
    const applyLabel = freehire
      ? "Open via Freehire ↗"
      : job.source === "Himalayas"
        ? "Open via Himalayas ↗"
        : "Open listing ↗";
    const applyLink = jobUrl
      ? '<a href="' + escapeHtml(jobUrl) + '" target="_blank" rel="noopener noreferrer">' + applyLabel + '</a>'
      : "";
    return '<article class="job-card" id="job-' + job.id + '">' +
      '<div class="job-card-top"><div class="company-identity"><div class="company-monogram">' + escapeHtml((job.company || "?").trim().charAt(0).toUpperCase()) + '</div><div class="job-title-wrap"><h3 class="job-title">' + escapeHtml(job.title) + '</h3><p class="job-company">' + escapeHtml(job.company) + ' · ' + escapeHtml(source) + '</p></div></div><span class="job-age">' + escapeHtml(postedLabel(job.posted_at, source)) + '</span></div>' +
      '<div class="job-meta">' + meta.map((item, index) => '<span class="meta-pill ' + (index === 0 ? "location" : "") + '">' + escapeHtml(item) + '</span>').join("") + '</div>' +
      (skills.length ? '<div class="job-tags">' + skills.map(skill => '<span class="skill-tag">' + escapeHtml(skill) + '</span>').join("") + '</div>' : "") +
      (preview ? '<p class="job-description">' + escapeHtml(preview) + '</p>' : '<p class="job-description">The source did not provide a readable description. Open the original listing for complete details.</p>') +
      trustMarkup +
      (description.length > 230 ? '<details class="job-extra"><summary>Read full description</summary><div class="job-extra-content">' + escapeHtml(description) + '</div></details>' : '') +
      '<div class="job-card-spacer"></div>' +
      '<div class="job-actions">' +
      '<button class="primary-mini quick-prep-mini" onclick="quickPrepJob(' + job.id + ')" data-quick-prep-job="' + job.id + '">Quick Prep ⚡</button>' +
      '<button class="soft-mini" onclick="reviewJob(' + job.id + ')">Review role ↗</button>' +
      '<button class="soft-mini" onclick="prepareJob(' + job.id + ')">Open Prep Studio ↗</button>' +
      '<button class="outline-mini" ' + (tracked ? "disabled" : "") + ' onclick="saveToPipeline(' + job.id + ')">' + (tracked ? "In pipeline ✓" : "Save role +") + '</button>' +
      applyLink + sourceAttribution +
      '</div><div id="job-result-' + job.id + '" class="job-action-result"></div></article>';
  }).join("");
}

async function reviewJob(jobId) {
  const root = $("job-result-" + jobId);
  if (!root) return;
  root.innerHTML = '<div class="match-card">Analysing the job description, checking your profile and preparing a next-step recommendation…</div>';

  const requests = await Promise.allSettled([
    api("/api/jobs/" + jobId + "/analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ apply_suggestions: false })
    }),
    api("/api/jobs/" + jobId + "/eligibility"),
    api("/api/jobs/" + jobId + "/match")
  ]);

  const analysis = requests[0].status === "fulfilled" ? requests[0].value : null;
  const eligibility = requests[1].status === "fulfilled" ? requests[1].value : null;
  const fit = requests[2].status === "fulfilled" ? requests[2].value : null;
  const reasons = [];
  if (requests[0].status === "rejected") reasons.push("Job analysis: " + requests[0].reason.message);
  if (requests[1].status === "rejected") reasons.push("Eligibility: " + requests[1].reason.message);
  if (requests[2].status === "rejected") reasons.push("Resume fit: " + requests[2].reason.message);

  const score = fit && typeof fit.score === "number" && Number.isFinite(fit.score) ? fit.score : null;
  let recommendation = "Review the employer requirements";
  let explanation = "Some information is not available yet. Check the original posting before applying.";
  if (eligibility?.overall_status === "potentially_ineligible") {
    recommendation = "Resolve a possible eligibility mismatch";
    explanation = eligibility.summary;
  } else if (score === null) {
    recommendation = "Insufficient job information for a match score";
    explanation = "AutoApply will not calculate a percentage from an empty or very short description. Open the employer's original listing and check the full requirements.";
  } else if (eligibility?.overall_status === "eligible_on_known_facts" && score >= 70) {
    recommendation = "Prioritise this opportunity";
    explanation = "The structured requirements match your recorded profile and your resume has a strong heuristic fit.";
  } else if (eligibility?.overall_status === "eligible_on_known_facts") {
    recommendation = "Potential fit — review skill gaps";
    explanation = "Known eligibility criteria match. Compare the missing skills and role expectations before applying.";
  } else if (eligibility?.overall_status === "needs_confirmation") {
    recommendation = "A few details need confirmation";
    explanation = eligibility.summary;
  } else if (eligibility?.overall_status === "insufficient_information") {
    recommendation = "Requirements not fully structured";
    explanation = "Review the extracted job criteria and confirm any eligibility restrictions in the original listing.";
  }

  const extracted = analysis?.extracted || {};
  const extractedFields = [
    ["Degree", extracted.degree_levels],
    ["Discipline", extracted.disciplines],
    ["Graduation", extracted.graduation_years],
    ["Skills", extracted.skills]
  ].filter(([, value]) => value?.length);
  if (extracted.min_cgpa !== null && extracted.min_cgpa !== undefined) {
    extractedFields.push(["Minimum CGPA", [extracted.min_cgpa + (extracted.cgpa_scale ? "/" + extracted.cgpa_scale : "")]]);
  }
  if (extracted.experience_text) extractedFields.push(["Experience", [extracted.experience_text]]);
  if (extracted.work_mode) extractedFields.push(["Work mode", [extracted.work_mode]]);
  if (extracted.employment_type) extractedFields.push(["Employment", [extracted.employment_type]]);

  const criteriaHtml = extractedFields.length
    ? '<div class="review-extract">' + extractedFields.map(([label, values]) =>
        '<span><b>' + escapeHtml(label) + '</b> ' + escapeHtml(values.join(", ")) + '</span>'
      ).join("") + '</div>'
    : '<p class="review-muted">No explicit eligibility facts were confidently extracted.</p>';

  const evidenceHtml = (extracted.evidence || []).slice(0, 5).map(item =>
    '<li><b>' + escapeHtml(item.field.replaceAll("_", " ")) + ':</b> ' + escapeHtml(item.text) + '</li>'
  ).join("");
  const fitSkillsHtml = fit && (fit.matched_skills?.length || fit.missing_skills?.length || fit.developing_skills?.length)
    ? '<div class="review-skill-detail">' +
      (fit.matched_skills?.length ? '<p><b>Matched in your profile:</b> ' + fit.matched_skills.map(escapeHtml).join(" · ") + '</p>' : '') +
      (fit.developing_skills?.length ? '<p><b>Still learning:</b> ' + fit.developing_skills.map(escapeHtml).join(" · ") + '</p>' : '') +
      (fit.missing_skills?.length ? '<p><b>Not found in your profile:</b> ' + fit.missing_skills.map(escapeHtml).join(" · ") + '</p>' : '') +
      (fit.custom_skills?.length ? '<p><b>Matched using your custom aliases:</b> ' + fit.custom_skills.map(escapeHtml).join(" · ") + '</p>' : '') +
      '</div>' : "";
  const unparsed = (fit?.unparsed_requirements?.length ? fit.unparsed_requirements : extracted.unparsed_requirements) || [];
  const coverageHtml = '<div class="review-coverage-warning"><strong>Unparsed requirements? Check the original job description.</strong><p>' +
    escapeHtml(unparsed.length
      ? "Potentially unparsed requirements: " + unparsed.join(", ") + ". "
      : "No unparsed term was detected, but the curated dictionary is not exhaustive. ") +
    escapeHtml(fit?.coverage_notice || extracted.coverage_notice || "Compare the employer's full technical requirements manually.") +
    '</p></div>';
  const fitHtml = fit
    ? '<div class="review-fit"><strong>' + (score === null ? 'N/A · insufficient data' : score + '% resume compatibility') + '</strong><span>' +
      escapeHtml((fit.matched_skills || []).length + ' matched skills') + ' · ' +
      escapeHtml((fit.missing_skills || []).length + ' skill gaps') + '</span></div>' +
      fitSkillsHtml + coverageHtml
    : '<p class="review-muted">Resume fit unavailable: ' + escapeHtml(requests[2].status === "rejected" ? requests[2].reason.message : "Upload your CV in Profile & CV.") + '</p>' + coverageHtml;

  root.innerHTML = '<div class="match-card review-card"><div class="review-topline"><span class="section-kicker">AUTO REVIEW</span><span class="review-confidence">' +
    escapeHtml((extracted.confidence || "low").toUpperCase()) + ' EXTRACTION CONFIDENCE</span></div>' +
    '<h4>' + escapeHtml(recommendation) + '</h4><p>' + escapeHtml(explanation) + '</p>' +
    (eligibility ? '<p class="review-muted"><b>Eligibility:</b> ' + escapeHtml(eligibility.label) + ' — ' + escapeHtml(eligibility.summary) + '</p>' : '') +
    fitHtml + '<h5>What the job description says</h5>' + criteriaHtml +
    (evidenceHtml ? '<details><summary>Show supporting wording</summary><ul>' + evidenceHtml + '</ul></details>' : '') +
    (extractedFields.length ? '<button class="soft-mini" onclick="applyExtractedCriteria(' + jobId + ')">Use detected criteria</button>' : '') +
    '<button class="outline-mini" onclick="makeCoverLetter(' + jobId + ')">Draft cover letter</button>' +
    (reasons.length ? '<details><summary>Review notes</summary><ul>' + reasons.map(reason => '<li>' + escapeHtml(reason) + '</li>').join("") + '</ul></details>' : '') +
    '<p class="review-disclaimer">Recommendation is a decision aid, not a hiring probability. Verify all requirements and details on the employer’s original posting.</p></div>';
}

async function applyExtractedCriteria(jobId) {
  await analyseJob(jobId, true);
  await reviewJob(jobId);
}

async function quickPrepJob(jobId) {
  const button = document.querySelector('[data-quick-prep-job="' + Number(jobId) + '"]');
  const root = $("job-result-" + jobId);
  if (button) {
    button.disabled = true;
    button.textContent = "Preparing…";
  }
  if (root) root.innerHTML = '<div class="match-card">Saving this role, preparing local drafts and building a separate resume version where a CV is available…</div>';
  try {
    const result = await api("/api/jobs/" + Number(jobId) + "/quick-prep", { method: "POST" });
    trackedJobIds.add(Number(jobId));
    preparationApplicationId = Number(result.application_id);
    await refreshStats();
    toast(result.resume_version_created_or_reused
      ? "Quick Prep complete — drafts and tailored resume are ready."
      : "Quick Prep complete — drafts are ready. Upload your CV to create a tailored resume.");
    if (root) {
      root.innerHTML = '<div class="match-card quick-prep-result"><strong>Quick Prep complete</strong><p>' +
        escapeHtml(result.preparation_created ? "Local application drafts were created." : "Existing application drafts were preserved.") +
        '</p><p>' + escapeHtml(result.resume_notice || "") + '</p><p>' +
        escapeHtml("Application status: " + result.application_status + ". No external AI or paid service was used.") +
        '</p><button class="soft-mini" onclick="openQuickPreparedApplication(' + Number(result.application_id) + ')">Open prepared application ↗</button></div>';
    }
    await loadJobs();
    showView("preparation");
  } catch (error) {
    if (root) root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
    toast(error.message, "error");
  } finally {
    const current = document.querySelector('[data-quick-prep-job="' + Number(jobId) + '"]');
    if (current) {
      current.disabled = false;
      current.textContent = "Quick Prep ⚡";
    }
  }
}

function openQuickPreparedApplication(applicationId) {
  preparationApplicationId = Number(applicationId);
  showView("preparation");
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

  const unparsedHtml = (data.unparsed_requirements || []).length
    ? '<div class="review-coverage-warning"><strong>Unparsed requirements — check the original JD</strong><p>' +
      data.unparsed_requirements.map(escapeHtml).join(" · ") + '</p></div>'
    : '<div class="review-coverage-warning"><strong>Check the original job description</strong><p>' +
      escapeHtml(data.coverage_notice || "This curated skill dictionary may not recognise every employer requirement.") + '</p></div>';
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
    unparsedHtml +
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
    const score = typeof matchResult.score === "number" && Number.isFinite(matchResult.score) ? matchResult.score : null;
    let recommendation = "Consider this opportunity";
    let explanation = "Review the requirements and missing skills before applying.";
    if (score === null) {
      recommendation = "Insufficient information for a match score";
      explanation = "The job description is empty or too short. Check the full employer listing instead of relying on a percentage.";
    } else if (mismatch) {
      recommendation = "Check eligibility before applying";
      explanation = "At least one structured hard criterion does not match your saved profile.";
    } else if (needsReview) {
      recommendation = "Needs a quick review";
      explanation = "Some eligibility criteria are missing or have not been extracted from the job description yet.";
    } else if (score !== null && score >= 70) {
      recommendation = "Prioritise this opportunity";
      explanation = "Known eligibility criteria match and your resume has a strong heuristic fit.";
    } else if (score !== null && score < 45) {
      recommendation = "Skill-gap opportunity";
      explanation = "Your current resume has limited evidence for this role's requirements.";
    }

    const rows = Object.entries(matchResult.breakdown || {}).map(([name, item]) => {
      const detail = item.score === null ? "Not enough profile data" :
        item.matched?.length ? "Matched: " + item.matched.join(", ") :
        item.missing?.length ? "Evidence to strengthen: " + item.missing.join(", ") : "Scored from your saved profile";
      return '<div class="eligibility-check"><strong>' + escapeHtml(name) + ' · ' +
        (item.score === null ? "NOT SCORED" : item.score + "%") +
        '</strong><p>' + escapeHtml(detail) + '</p></div>';
    }).join("");
    const missingSkills = (matchResult.missing_skills || []).length
      ? '<p><strong>Not detected in your CV/profile:</strong> ' + matchResult.missing_skills.map(escapeHtml).join(" · ") + '</p>' : "";
    const unparsedSkills = (matchResult.unparsed_requirements || []).length
      ? "Unparsed requirements identified: " + matchResult.unparsed_requirements.join(", ") + ". "
      : "No unparsed term was detected, but the curated dictionary is not exhaustive. ";
    root.innerHTML = '<div class="match-card"><p class="score">' + escapeHtml(recommendation) + ' · ' + (score === null ? 'N/A' : score + '%') + ' profile fit</p>' +
      '<p>' + escapeHtml(explanation) + '</p><p><strong>Eligibility:</strong> ' + escapeHtml(eligibility.label) + '</p>' +
      '<p>' + escapeHtml(eligibility.summary) + '</p>' + rows + missingSkills +
      '<div class="review-coverage-warning"><strong>Unparsed requirements? Check the original job description.</strong><p>' + escapeHtml(unparsedSkills + (matchResult.coverage_notice || "")) + '</p></div>' +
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
    root.innerHTML = `<div class="match-card"><p><strong>Draft cover letter</strong></p><textarea id="cover-${jobId}" rows="8">${escapeHtml(result.draft)}</textarea><button class="soft-mini" onclick="copyText('cover-${jobId}')">Copy draft</button><p>${escapeHtml(result.note)}</p></div>`;
  } catch (error) {
    root.innerHTML = '<div class="match-card">' + escapeHtml(error.message) + '</div>';
  }
}

function downloadText(elementId, filename) {
  const content = $(elementId)?.value || "";
  if (!content.trim()) {
    toast("There is no draft content to download.", "error");
    return;
  }
  const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = (filename || "application-draft") + ".txt";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  toast("Draft downloaded as a text file.");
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

function prepareExistingApplication(applicationId) {
  preparationApplicationId = Number(applicationId);
  showView("preparation");
}

async function prepareJob(jobId) {
  try {
    const result = await api("/api/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId, status: "Saved" })
    });
    trackedJobIds.add(jobId);
    preparationApplicationId = result.id;
    await refreshStats();
    showView("preparation");
    const prepNotice = $("prepNotice");
    if (prepNotice) prepNotice.textContent = result.duplicate
      ? "This opportunity was already in your pipeline. Your existing preparation materials have been opened."
      : "Opportunity added to your pipeline. Review its requirements and prepare your application materials below.";
  } catch (error) {
    toast(error.message, "error");
  }
}

async function loadPreparationList(selectedId = null) {
  const select = $("prepApplicationSelect");
  if (!select) return;
  const loading = $("prepLoading");
  const empty = $("prepEmpty");
  const workspace = $("prepWorkspace");
  if (loading) loading.hidden = false;
  if (empty) empty.hidden = true;
  if (workspace) workspace.hidden = true;
  select.disabled = true;
  try {
    const items = await api("/api/applications");
    select.replaceChildren();
    if (!items.length) {
      select.add(new Option("No saved opportunities yet", ""));
      if (loading) loading.hidden = true;
      if (empty) empty.hidden = false;
      return;
    }
    for (const item of items) {
      const label = item.job_title + " · " + item.company + " · " + item.status;
      select.add(new Option(label, String(item.id)));
    }
    const chosen = selectedId || preparationApplicationId || items[0].id;
    select.value = String(chosen);
    if (select.value !== String(chosen)) select.value = String(items[0].id);
    await loadPreparation(select.value);
  } catch (error) {
    select.replaceChildren(new Option("Could not load saved opportunities", ""));
    if (loading) loading.hidden = true;
    if (empty) empty.hidden = false;
    if (workspace) workspace.hidden = true;
    toast(error.message, "error");
  } finally {
    select.disabled = false;
  }
}

async function loadPreparation(applicationId) {
  if (!applicationId) return;
  preparationApplicationId = Number(applicationId);
  const workspace = $("prepWorkspace");
  const empty = $("prepEmpty");
  const loading = $("prepLoading");
  if (loading) loading.hidden = false;
  empty.hidden = true;
  workspace.hidden = true;
  try {
    const data = await api("/api/applications/" + preparationApplicationId + "/preparation");
    preparationData = data;
    if (loading) loading.hidden = true;
    empty.hidden = true;
    workspace.hidden = false;
    $("prepRoleTitle").textContent = data.application.job_title + " · " + data.application.company;
    $("prepRoleMeta").textContent = [
      data.application.location,
      data.application.source,
      data.application.status
    ].filter(Boolean).join(" · ");
    const originalSourceUrl = safeHttpUrl(data.application.source_url);
    const applicationUrl = safeHttpUrl(data.application.application_url);
    const freehire = String(data.application.source || "").startsWith("Freehire");
    const link = $("prepSourceLink");
    link.href = originalSourceUrl || applicationUrl || "#";
    link.textContent = freehire && !originalSourceUrl ? "Open via Freehire ↗" : "Open source listing ↗";
    const sourceUrl = originalSourceUrl || applicationUrl;
    link.hidden = !sourceUrl;
    link.onclick = sourceUrl ? () => markPrepFlag("source_opened", true) : null;
    $("prepCoverLetter").value = data.cover_letter_draft || "";
    $("prepGenerateButton").hidden = Boolean(data.cover_letter_draft);
    $("prepRegenerateButton").hidden = !data.cover_letter_draft;
    $("prepNotice").textContent = data.cover_letter_draft
      ? "Your saved drafts are loaded. Changes are kept with this opportunity; regenerate only when you explicitly choose to replace the drafts."
      : "Generate editable materials from your saved profile and resume. Your originals will not be changed.";
    renderPrepSuggestions(data.resume_suggestions || [], data.skills_without_resume_evidence || [], data.candidate || {});
    renderPrepAnswers(data.application_answers || []);
    renderPreparationReadiness(data.readiness || {});
    setFeedback("prepSaveFeedback", "");
    await loadResumeVersions();
  } catch (error) {
    if (loading) loading.hidden = true;
    empty.hidden = false;
    workspace.hidden = true;
    toast(error.message, "error");
  }
}

async function loadResumeVersions(selectedId = null) {
  if (!preparationApplicationId) return;
  const select = $("resumeVersionSelect");
  const empty = $("resumeVersionEmpty");
  const workspace = $("resumeVersionWorkspace");
  if (!select || !empty || !workspace) return;
  try {
    const result = await api("/api/applications/" + preparationApplicationId + "/resume-versions");
    const versions = result.versions || [];
    select.replaceChildren();
    if (!versions.length) {
      select.add(new Option("No tailored versions yet", ""));
      empty.hidden = false;
      workspace.hidden = true;
      currentResumeVersionData = null;
      return;
    }
    for (const item of versions) {
      select.add(new Option(
        "Version " + item.version_number + " · " + item.role_title + " · " + item.company,
        String(item.id)
      ));
    }
    const chosen = selectedId || (currentResumeVersionData && currentResumeVersionData.id) || versions[0].id;
    select.value = String(chosen);
    if (select.value !== String(chosen)) select.value = String(versions[0].id);
    await loadResumeVersion(select.value);
  } catch (error) {
    select.replaceChildren(new Option("Could not load resume versions", ""));
    empty.hidden = false;
    workspace.hidden = true;
    setFeedback("resumeVersionFeedback", error.message, "error");
  }
}

async function loadResumeVersion(versionId) {
  if (!preparationApplicationId || !versionId) return;
  try {
    const data = await api(
      "/api/applications/" + preparationApplicationId + "/resume-versions/" + Number(versionId)
    );
    currentResumeVersionData = data;
    $("resumeVersionEmpty").hidden = true;
    $("resumeVersionWorkspace").hidden = false;
    $("resumeVersionTitle").textContent = "Version " + data.version_number + " · " + data.role_title;
    $("resumeVersionMeta").textContent = data.company + " · Created " +
      (data.created_at ? new Date(data.created_at).toLocaleString() : "just now");
    $("resumeVersionSummary").value = data.summary || "";
    renderResumeVersionSections(data.sections || []);
    renderResumeTailoringNotes(data.tailoring_notes || {});
    setFeedback("resumeVersionFeedback", "");
  } catch (error) {
    setFeedback("resumeVersionFeedback", error.message, "error");
  }
}

function renderResumeTailoringNotes(notes) {
  const root = $("resumeTailoringNotes");
  const matched = notes.matched_job_skills || [];
  const missing = notes.skills_not_found_in_resume_text || [];
  const prioritised = notes.candidate_prioritised_skills || [];
  root.innerHTML =
    '<div class="resume-note-line"><strong>Relevant terms found in your original CV</strong><div class="resume-keyword-list">' +
      (matched.length ? matched.map(item => '<span class="resume-keyword-match">' + escapeHtml(item) + '</span>').join("") : '<span class="resume-note-muted">No exact keyword matches detected.</span>') +
    '</div></div>' +
    (prioritised.length ? '<div class="resume-note-line"><strong>You chose to prioritise</strong><div class="resume-keyword-list">' +
      prioritised.map(item => '<span class="resume-keyword-priority">' + escapeHtml(item) + '</span>').join("") + '</div></div>' : '') +
    (missing.length ? '<div class="resume-note-line"><strong>Not found in the extracted CV text — review manually</strong><div class="resume-keyword-list">' +
      missing.map(item => '<span class="resume-keyword-missing">' + escapeHtml(item) + '</span>').join("") +
    '</div><p class="resume-note-muted">This does not mean you lack these skills; they may be phrased differently or absent from the PDF text layer.</p></div>' : '') +
    '<p class="resume-note-muted">AutoApply reorders complete sections only. It does not add new achievements or edit your original PDF.</p>';
}

function renderResumeVersionSections(sections) {
  const root = $("resumeVersionSections");
  if (!sections.length) {
    root.innerHTML = '<div class="prep-placeholder">No text sections were extracted. Try uploading a text-based PDF with standard section headings.</div>';
    return;
  }
  root.innerHTML = sections.map((section, index) => {
    const id = escapeHtml(section.id);
    const matches = (section.matched_skills || []).slice(0, 8);
    return '<article class="resume-section-editor" data-resume-section="' + id + '">' +
      '<div class="resume-section-toolbar"><label><input type="checkbox" data-resume-include="' + id + '" ' +
      (section.included !== false ? "checked" : "") + '> Include this section</label>' +
      '<span class="resume-section-relevance">' + matches.length + ' relevant term(s)</span></div>' +
      '<label class="resume-edit-label">Section heading<input data-resume-heading="' + id + '" value="' + escapeHtml(section.heading) + '" maxlength="100"></label>' +
      '<label class="resume-edit-label">Original content — edit only what you want to change<textarea data-resume-paragraphs="' + id + '" rows="' +
      Math.min(12, Math.max(3, (section.paragraphs || []).join("\n").split("\n").length)) + '">' +
      escapeHtml((section.paragraphs || []).join("\n")) + '</textarea></label>' +
      (matches.length ? '<div class="resume-section-matches">' + matches.map(item => '<span>' + escapeHtml(item) + '</span>').join("") + '</div>' : '') +
      '</article>';
  }).join("");
}

async function refreshPreparationReadiness() {
  if (!preparationApplicationId) return;
  try {
    const data = await api("/api/applications/" + preparationApplicationId + "/preparation");
    preparationData = data;
    renderPreparationReadiness(data.readiness || {});
  } catch (error) {
    setFeedback("resumeVersionFeedback", error.message, "error");
  }
}

async function generateResumeVersion() {
  if (!preparationApplicationId) return;
  const button = $("generateResumeVersionButton");
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Building a separate copy…";
  setFeedback("resumeVersionFeedback", "Reading the extracted CV text and ranking sections for this role…");
  try {
    const data = await api("/api/applications/" + preparationApplicationId + "/resume-versions", {
      method: "POST"
    });
    currentResumeVersionData = data;
    await loadResumeVersions(data.id);
    await refreshPreparationReadiness();
    setFeedback("resumeVersionFeedback", data.notice || "New tailored version created.", "success");
    toast("Resume version " + data.version_number + " created. Your original CV is unchanged.");
  } catch (error) {
    setFeedback("resumeVersionFeedback", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

async function saveResumeVersion() {
  if (!preparationApplicationId || !currentResumeVersionData) return false;
  const sections = [...document.querySelectorAll("[data-resume-section]")].map(article => {
    const id = article.dataset.resumeSection;
    const original = (currentResumeVersionData.sections || []).find(item => item.id === id) || {};
    return {
      id,
      heading: article.querySelector("[data-resume-heading]")?.value || "Section",
      paragraphs: (article.querySelector("[data-resume-paragraphs]")?.value || "").split(/\r?\n/).map(line => line.trim()).filter(Boolean),
      included: article.querySelector("[data-resume-include]")?.checked !== false,
      matched_skills: original.matched_skills || [],
      relevance_score: original.relevance_score || 0
    };
  });
  const button = $("saveResumeVersionButton");
  if (button) button.disabled = true;
  try {
    const updated = await api(
      "/api/applications/" + preparationApplicationId + "/resume-versions/" + currentResumeVersionData.id,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          summary: $("resumeVersionSummary").value,
          sections
        })
      }
    );
    currentResumeVersionData = updated;
    renderResumeVersionSections(updated.sections || []);
    renderResumeTailoringNotes(updated.tailoring_notes || {});
    await refreshPreparationReadiness();
    setFeedback("resumeVersionFeedback", "Resume edits saved to this application only. The source CV remains unchanged.", "success");
    toast("Tailored resume saved.");
    return true;
  } catch (error) {
    setFeedback("resumeVersionFeedback", error.message, "error");
    return false;
  } finally {
    if (button) button.disabled = false;
  }
}

async function markResumeReviewed() {
  const saved = await saveResumeVersion();
  if (!saved) return;
  await markPrepFlag("resume_version_reviewed", true);
}

async function downloadResumeExport(format) {
  if (!preparationApplicationId || !currentResumeVersionData) {
    toast("Create or select a tailored resume version first.", "error");
    return;
  }
  if (!["docx", "pdf"].includes(format)) return;
  const saved = await saveResumeVersion();
  if (!saved) return;
  const url = "/api/applications/" + preparationApplicationId +
    "/resume-versions/" + currentResumeVersionData.id + "/export." + format;
  const link = document.createElement("a");
  link.href = url;
  link.download = "";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

function renderPrepSuggestions(suggestions, missingSkills, candidate) {
  const root = $("prepResumeSuggestions");
  const status = $("prepResumeStatus");
  if (!candidate.resume_uploaded) {
    root.innerHTML = '<div class="prep-placeholder"><strong>No resume uploaded yet.</strong><p>Upload a selectable-text PDF in My profile & CV to identify exact supporting excerpts. You can still prepare a cover letter and answers from your saved profile.</p><button class="secondary-button" onclick="showView(&#39;profile&#39;)">Open profile & CV</button></div>';
    status.textContent = "Resume evidence unavailable.";
    $("prepMissingSkills").innerHTML = "";
    return;
  }
  if (!suggestions.length) {
    root.innerHTML = '<div class="prep-placeholder">No exact resume excerpts were found for the skills identified in this posting. This does not mean you lack those skills; review your CV manually.</div>';
    status.textContent = "No matching excerpts detected.";
  } else {
    root.innerHTML = suggestions.map(item => {
      const id = escapeHtml(item.id);
      const choice = ["pending", "prioritise", "ignore"].includes(item.decision) ? item.decision : "pending";
      return '<article class="prep-evidence-item"><div class="prep-evidence-top"><strong>' + escapeHtml(item.requirement) + '</strong><select data-suggestion-id="' + id + '" aria-label="Decision for ' + escapeHtml(item.requirement) + ' evidence">' +
        '<option value="pending" ' + (choice === "pending" ? "selected" : "") + '>Review later</option>' +
        '<option value="prioritise" ' + (choice === "prioritise" ? "selected" : "") + '>Prioritise in CV</option>' +
        '<option value="ignore" ' + (choice === "ignore" ? "selected" : "") + '>Do not use</option></select></div>' +
        '<blockquote>' + escapeHtml(item.evidence_quote) + '</blockquote><p>' + escapeHtml(item.action) + '</p></article>';
    }).join("");
    status.textContent = suggestions.length + " evidence excerpt(s) found in your existing resume.";
  }
  $("prepMissingSkills").innerHTML = missingSkills.length
    ? '<div class="prep-gap-note"><strong>Not found in this CV (not proof you lack the skill)</strong><p>' + missingSkills.map(escapeHtml).join(" · ") + '</p></div>'
    : "";
}

function renderPrepAnswers(answers) {
  const root = $("prepAnswers");
  if (!answers.length) {
    root.innerHTML = '<div class="prep-placeholder">Generate draft materials to create editable answers for common application questions.</div>';
    return;
  }
  root.innerHTML = answers.map(item => {
    const id = escapeHtml(item.id);
    return '<article class="prep-answer-item"><label for="prep-answer-' + id + '">' + escapeHtml(item.question) + '</label>' +
      '<textarea id="prep-answer-' + id + '" data-answer-id="' + id + '" rows="5">' + escapeHtml(item.answer) + '</textarea>' +
      '<button class="answer-copy-button" onclick="copyText(&#39;prep-answer-' + id + '&#39;)">Copy answer</button>' +
      (item.evidence?.length ? '<p class="prep-answer-evidence">Based on: ' + item.evidence.map(escapeHtml).join(" · ") + '</p>' : '') +
      '</article>';
  }).join("");
}

function renderPreparationReadiness(readiness) {
  const items = readiness.items || [];
  $("prepReadinessPercent").textContent = (readiness.percentage || 0) + "%";
  $("prepReadinessBar").style.width = (readiness.percentage || 0) + "%";
  $("prepChecklist").innerHTML = items.map(item => {
    const control = item.manual
      ? '<input type="checkbox" ' + (item.done ? "checked" : "") + ' onchange="markPrepFlag(&#39;' + escapeHtml(item.flag) + '&#39;,this.checked)" aria-label="' + escapeHtml(item.label) + '">'
      : '<span class="prep-auto-state ' + (item.done ? "done" : "") + '">' + (item.done ? "✓" : "–") + '</span>';
    return '<label class="prep-check-item ' + (item.done ? "complete" : "") + '">' + control +
      '<span><strong>' + escapeHtml(item.label) + '</strong><small>' + escapeHtml(item.detail) + '</small></span></label>';
  }).join("");
}

let localWriterAvailable = false;

async function loadLocalWriterStatus() {
  const statusEl = $("localWriterStatus");
  const consent = $("prepLocalConsent");
  const button = $("humanizeButton");
  if (!statusEl || !button) return;
  try {
    const status = await api("/api/ai/local-status");
    localWriterAvailable = Boolean(status.available);
    statusEl.textContent = status.available
      ? "Ready · " + status.provider + " · " + status.model + ". Drafts stay on this computer."
      : status.detail || "Local model is not ready. Your existing drafts remain available.";
    statusEl.className = "local-writer-status " + (status.available ? "ready" : "unavailable");
  } catch (error) {
    localWriterAvailable = false;
    statusEl.textContent = "Could not check the local model: " + error.message;
    statusEl.className = "local-writer-status unavailable";
  }
  updateHumanizeButtonState();
}

function updateHumanizeButtonState() {
  const button = $("humanizeButton");
  if (!button) return;
  button.disabled = !localWriterAvailable || !$("prepLocalConsent")?.checked;
}

async function humanizePreparation() {
  if (!preparationApplicationId) return;
  if (!$("prepLocalConsent")?.checked) {
    toast("Confirm local processing first.", "error");
    return;
  }
  const saved = await savePreparation(true);
  if (saved === false) return;
  const button = $("humanizeButton");
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Rewriting on this PC…";
  setFeedback("prepSaveFeedback", "Sending only this application's current drafts and selected story details to local Ollama…");
  try {
    const data = await api("/api/applications/" + preparationApplicationId + "/preparation/humanize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm_local_processing: true })
    });
    preparationData = data;
    await loadPreparation(preparationApplicationId);
    $("prepNotice").textContent = data.notice || "Rewritten locally. Read every sentence before using it.";
    toast("Drafts rewritten by your local model. Review them carefully.");
  } catch (error) {
    const message = error.status === 503
      ? error.message + " Start Ollama, confirm `ollama list` shows the configured model, and retry. Your saved fact-based drafts are unchanged."
      : error.message;
    setFeedback("prepSaveFeedback", message, "error");
    toast(message, "error");
    await loadLocalWriterStatus();
  } finally {
    button.textContent = original;
    updateHumanizeButtonState();
  }
}

async function generatePreparation(regenerate = false) {
  if (!preparationApplicationId) return;
  if (regenerate && !window.confirm("Regenerate drafts from your current profile and resume? This replaces the saved cover letter and answer drafts for this opportunity.")) return;
  const button = regenerate ? $("prepRegenerateButton") : $("prepGenerateButton");
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Preparing…";
  setFeedback("prepSaveFeedback", "Building evidence-backed drafts…");
  try {
    const data = await api("/api/applications/" + preparationApplicationId + "/preparation/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ regenerate })
    });
    preparationData = data;
    await loadPreparation(preparationApplicationId);
    $("prepNotice").textContent = data.notice || "Drafts generated. Review and personalise every statement.";
    toast("Draft materials are ready for your review.");
  } catch (error) {
    setFeedback("prepSaveFeedback", error.message, "error");
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

async function savePreparation(quiet = false, requestedFlags = null) {
  if (!preparationApplicationId || !preparationData) return;
  const answers = [...document.querySelectorAll("[data-answer-id]")].map(input => ({
    id: input.dataset.answerId,
    answer: input.value
  }));
  const decisions = {};
  document.querySelectorAll("[data-suggestion-id]").forEach(select => {
    decisions[select.dataset.suggestionId] = select.value;
  });
  const coverLetter = $("prepCoverLetter").value;
  const flags = { ...(preparationData.review_flags || {}) };
  if (coverLetter !== (preparationData.cover_letter_draft || "")) flags.cover_letter_reviewed = false;
  const previousAnswers = new Map((preparationData.application_answers || []).map(item => [item.id, item.answer]));
  if (answers.some(item => previousAnswers.has(item.id) && previousAnswers.get(item.id) !== item.answer)) flags.answers_reviewed = false;
  const previousDecisions = new Map((preparationData.resume_suggestions || []).map(item => [item.id, item.decision || "pending"]));
  if (Object.entries(decisions).some(([id, decision]) => previousDecisions.has(id) && previousDecisions.get(id) !== decision)) flags.resume_suggestions_reviewed = false;
  const effectiveFlags = requestedFlags || flags;
  try {
    const updated = await api("/api/applications/" + preparationApplicationId + "/preparation", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        cover_letter_draft: coverLetter,
        answer_updates: answers,
        resume_suggestion_decisions: decisions,
        review_flags: effectiveFlags
      })
    });
    preparationData = updated;
    renderPreparationReadiness(updated.readiness || {});
    setFeedback("prepSaveFeedback", "Saved locally for this opportunity.", "success");
    if (!quiet) toast("Preparation drafts saved.");
    return true;
  } catch (error) {
    setFeedback("prepSaveFeedback", error.message, "error");
    if (!quiet) toast(error.message, "error");
    return false;
  }
}

async function markPrepFlag(flag, checked) {
  if (!preparationApplicationId || !preparationData) return;
  const draftsSaved = await savePreparation(true);
  if (!draftsSaved) return;
  const flags = { ...(preparationData.review_flags || {}), [flag]: Boolean(checked) };
  try {
    const updated = await api("/api/applications/" + preparationApplicationId + "/preparation", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_flags: flags })
    });
    preparationData = updated;
    renderPreparationReadiness(updated.readiness || {});
    if (flag === "source_opened") toast("Source review marked.");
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
    ["Google search · Foundit", scoped("foundit.in")],
    ["Google search · Internshala", scoped("internshala.com")],
    ["Google search · Instahyre", scoped("instahyre.com")],
    ["Google search · Cutshort", scoped("cutshort.io")],
    ["Google search · Wellfound", scoped("wellfound.com")],
    ["Google search · Freshersworld", scoped("freshersworld.com")],
    ["Google search · Apna", scoped("apna.co")]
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
    const sources = status.india_search?.sources || {};
    const sourceNames = {
      himalayas: "Himalayas",
      adzuna: "Adzuna",
      freehire: "Freehire",
      google_jobs: "Google Jobs"
    };
    const ready = Object.entries(sourceNames)
      .filter(([key]) => Boolean(sources[key]?.enabled))
      .map(([, name]) => name);
    const unavailable = Object.entries(sourceNames)
      .filter(([key]) => !sources[key]?.enabled)
      .map(([, name]) => name);
    const badge = $("indiaSourceBadge");
    if (badge) {
      if (badge.lastChild) {
        badge.lastChild.textContent = ready.length
          ? " India job sources · " + ready.length + " ready"
          : " No catalogues configured";
      }
      badge.title = ready.length
        ? "Available: " + ready.join(", ") + (unavailable.length ? ". Not configured: " + unavailable.join(", ") : "")
        : "Configure at least one supported catalogue in Sources & tools.";
    }
    $("sourceStatus").textContent =
      (ready.length ? "Ready: " + ready.join(", ") + ". " : "No catalogue is currently configured. ") +
      (unavailable.length ? "Not configured: " + unavailable.join(", ") + ". " : "") +
      "LinkedIn, Naukri and Indeed open as native searches; automated access is not enabled.";
  } catch (error) {
    $("sourceStatus").textContent = "Could not read source status: " + error.message;
    const badge = $("indiaSourceBadge");
    if (badge?.lastChild) badge.lastChild.textContent = " Source status unavailable";
    if (badge) badge.title = error.message;
  }
  try {
    const local = await api("/api/ai/local-status");
    const target = $("ollamaSourceStatus");
    if (target) target.textContent = local.available
      ? "Ready · " + local.model + " · local processing only."
      : (local.detail || "Not configured. Install Ollama and pull a small local model.");
  } catch (error) {
    const target = $("ollamaSourceStatus");
    if (target) target.textContent = "Could not check local model: " + error.message;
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
    root.innerHTML = '<div class="pipeline-empty"><strong>No applications in this view.</strong><p>Save a role from Discover to start tracking it, or change the status filter.</p><button class="secondary-button" onclick="showView(\'discover\')">Find opportunities</button></div>';
    return;
  }
  root.innerHTML = items.map(item => {
    const url = safeHttpUrl(item.job_url);
    const notesId = "application-notes-" + item.id;
    const noteText = String(item.notes || "");
    const currentStatus = String(item.status || "Saved");
    return '<article class="pipeline-item" data-application-id="' + item.id + '">' +
      '<div class="pipeline-role"><strong>' + escapeHtml(item.job_title) + ' · ' + escapeHtml(item.company) +
      '</strong><small>' + escapeHtml(item.location || "Location not specified") + ' · ' + escapeHtml(item.source || "Saved listing") + '</small></div>' +
      '<div class="pipeline-source">' + (item.applied_at ? "Added " + escapeHtml(new Date(item.applied_at).toLocaleDateString()) : "Date not recorded") + '</div>' +
      '<label class="pipeline-status-label"><span class="sr-only">Application status</span><select aria-label="Update status for ' + escapeHtml(item.job_title) +
      '" data-current-status="' + escapeHtml(currentStatus) + '" onchange="updateApplication(' + item.id + ',this.value,this)">' +
      APPLICATION_STATUSES.map(status => '<option value="' + status + '" ' + (currentStatus === status ? "selected" : "") + '>' + status + '</option>').join("") +
      '</select></label>' +
      '<button class="soft-mini" onclick="prepareExistingApplication(' + item.id + ')">Open preparation</button>' +
      (url ? '<a class="pipeline-source-link" href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">Open employer listing ↗</a>' : '<span class="pipeline-source-link muted-copy">No employer URL</span>') +
      '<span class="pipeline-row-feedback" id="application-feedback-' + item.id + '" role="status" aria-live="polite"></span>' +
      '<details class="pipeline-notes"><summary>' + (noteText.trim() ? "View / edit notes" : "Add a note") + '</summary>' +
      '<label class="sr-only" for="' + notesId + '">Notes for ' + escapeHtml(item.job_title) + '</label>' +
      '<textarea id="' + notesId + '" maxlength="4000" rows="2" placeholder="Recruiter contact, follow-up date, interview notes…">' + escapeHtml(noteText) + '</textarea>' +
      '<div class="pipeline-note-actions"><span class="pipeline-note-status" id="application-note-status-' + item.id + '" role="status"></span>' +
      '<button class="secondary-button" onclick="saveApplicationNotes(' + item.id + ')">Save note</button></div></details>' +
      '</article>';
  }).join("");
}

async function loadApplications() {
  const root = $("apps");
  if (!root) return;
  root.setAttribute("aria-busy", "true");
  try {
    const items = await api("/api/applications");
    const filter = val("pipelineFilter");
    const filtered = filter ? items.filter(item => item.status === filter) : items;
    trackedJobIds = new Set(items.map(item => item.job_id));
    renderPipeline(filtered);
    renderAppsCounts(items);
    await refreshStats();
  } catch (error) {
    root.innerHTML = '<div class="pipeline-empty" role="alert"><strong>Could not load your pipeline.</strong><p>' + escapeHtml(error.message) + '</p><button class="secondary-button" onclick="loadApplications()">Try again</button></div>';
  } finally {
    root.setAttribute("aria-busy", "false");
  }
}

async function updateApplication(id, status, select = null) {
  const previousStatus = select?.dataset.currentStatus || "";
  if (status === "Applied" && previousStatus !== "Applied" &&
      !window.confirm("Have you submitted this application on the employer's website? Choose OK only after you have submitted it.")) {
    if (select) select.value = previousStatus;
    return;
  }
  if (select) select.disabled = true;
  try {
    await api("/api/applications/" + id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status })
    });
    if (select) select.dataset.currentStatus = status;
    await loadApplications();
    const feedback = $("application-feedback-" + id);
    if (feedback) feedback.textContent = status === "Applied"
      ? "Application marked as submitted."
      : "Status updated to " + status + ".";
  } catch (error) {
    if (select) select.value = previousStatus;
    toast(error.message, "error");
  } finally {
    if (select) select.disabled = false;
  }
}

async function saveApplicationNotes(id) {
  const input = $("application-notes-" + id);
  const status = $("application-note-status-" + id);
  if (!input) return;
  const button = status?.parentElement?.querySelector("button");
  if (button) button.disabled = true;
  if (status) status.textContent = "Saving…";
  try {
    await api("/api/applications/" + id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes: input.value })
    });
    if (status) status.textContent = "Saved";
  } catch (error) {
    if (status) status.textContent = error.message;
    toast(error.message, "error");
  } finally {
    if (button) button.disabled = false;
  }
}

async function refreshStats() {
  try {
    const summary = await api("/api/dashboard/summary");
    $("statJobs").textContent = Number(summary.jobs_in_workspace || 0).toLocaleString();
    $("statSaved").textContent = Number(summary.saved_opportunities || 0).toLocaleString();
    $("statApplied").textContent = Number(summary.active_applications || 0).toLocaleString();
    const completeness = summary.profile_completeness || {};
    $("profileCompletion").textContent = Number.isFinite(Number(completeness.percentage))
      ? Number(completeness.percentage) + "%"
      : "—";
    trackedJobIds = new Set(summary.tracked_job_ids || []);
    return summary;
  } catch (error) {
    console.warn("Could not refresh dashboard metrics:", error.message);
    ["statJobs", "statSaved", "statApplied", "profileCompletion"].forEach(id => {
      const element = $(id);
      if (element) element.textContent = "—";
    });
    return null;
  }
}

async function loadEverything() {
  await loadProfile();
  await Promise.all([loadCandidateSkills(), loadCandidateStories(), loadJobs(), refreshStats(), loadSourceStatus()]);
}

$("prepLocalConsent")?.addEventListener("change", updateHumanizeButtonState);

loadEverything();


function setIntegrationRow(key, label, state, stateClass, purpose) {
  const row = document.querySelector('[data-integration-key="' + key + '"]');
  if (!row) return;
  const badge = row.querySelector(".integration-state");
  if (badge) {
    badge.textContent = label;
    badge.className = "integration-state " + stateClass;
  }
  const cells = row.querySelectorAll("td");
  if (cells[2] && purpose) cells[2].textContent = purpose;
}

async function loadAutomationIntegrationStatus() {
  const status = $("batchIntegrationStatus");
  if (!status) return;
  status.textContent = "Checking optional integrations…";
  try {
    automationIntegrationStatus = await api("/api/integrations/status");
    const openai = automationIntegrationStatus.openai || {};
    const google = automationIntegrationStatus.google_workspace || {};
    const ollama = automationIntegrationStatus.local_ollama || {};
    const docsEnabled = Boolean(google.enabled);
    const localExports = Boolean(
      automationIntegrationStatus.local_resume_export?.enabled &&
      automationIntegrationStatus.local_tracker_csv?.enabled
    );
    status.textContent =
      "Free local workflow: ready · Local exports: ready · Ollama: " +
      (ollama.available ? "ready" : "optional / not installed") +
      " · OpenAI: " + (openai.enabled ? "configured (paid API)" : "disabled") +
      " · Google Workspace: " + (google.enabled ? "configured" : "disabled") +
      ". Optional credentials remain server-side.";
    status.className = "automation-status";

    setIntegrationRow(
      "local_batch_review", "Enabled", "Enabled", "ready",
      "Free local review of saved jobs. No API key or cloud service."
    );
    setIntegrationRow(
      "local_exports", localExports ? "Enabled" : "Unavailable",
      localExports ? "Enabled" : "Unavailable",
      localExports ? "ready" : "off",
      "DOCX, PDF and CSV exports run locally. No paid API required."
    );
    setIntegrationRow(
      "local_ollama", ollama.available ? "Ready" : "Optional",
      ollama.available ? "Ready" : "Not installed",
      ollama.available ? "ready" : "optional",
      ollama.available
        ? "Local model is available. Free local rewriting; data stays on this PC."
        : "Free local rewriting option. Install Ollama and pull the model shown in Sources."
    );
    setIntegrationRow(
      "openai", openai.enabled ? "Configured · paid" : "Disabled · paid",
      openai.enabled ? "Configured · paid" : "Disabled · paid",
      openai.enabled ? "optional" : "off",
      "Metered external API. Not required for any core workflow; Ollama is the free alternative."
    );
    setIntegrationRow(
      "google_docs", docsEnabled ? "Configured" : "Disabled",
      docsEnabled ? "Configured" : "Disabled",
      docsEnabled ? "optional" : "off",
      docsEnabled
        ? "User-managed Google token configured. Optional import/export."
        : "Optional Google account/OAuth token. Local DOCX/PDF export works without it."
    );
    setIntegrationRow(
      "google_sheets", docsEnabled ? "Configured" : "Disabled",
      docsEnabled ? "Configured" : "Disabled",
      docsEnabled ? "optional" : "off",
      docsEnabled
        ? "User-managed Google token configured. Optional tracker append."
        : "Optional Google account/OAuth token. Local CSV tracker works without it."
    );
    setIntegrationRow(
      "linkedin_scraping", "Excluded", "Excluded", "excluded",
      "No unauthorised automated scraping. Open LinkedIn's native job search instead."
    );

    const aiControls = ["batchUseAiRelevance", "batchUseAiTailoring"];
    aiControls.forEach(id => {
      const control = $(id);
      if (control) {
        control.disabled = !openai.enabled;
        control.title = openai.enabled
          ? "Paid OpenAI API. Enabling this sends resume and selected job descriptions externally."
          : "Paid optional API. Keep disabled to use the free local workflow.";
      }
    });
    ["batchExportDocs", "batchImportDocBtn", "batchSyncSheetBtn"].forEach(id => {
      const control = $(id);
      if (control) {
        const ready = Boolean(google.enabled);
        control.disabled = !ready || control.dataset.batchBusy === "true";
        control.title = ready
          ? "Google Workspace is configured."
          : "Optional: configure GOOGLE_WORKSPACE_ENABLED and GOOGLE_ACCESS_TOKEN in backend/.env. Local exports do not need this.";
      }
    });
  } catch (error) {
    automationIntegrationStatus = null;
    status.textContent = "Could not check optional integrations: " + error.message + ". Local batch and file exports remain available if the backend is running.";
    status.className = "automation-status error";
  }
  updateAutomationBatchButtons();
}

function updateAutomationBatchButtons() {
  const hasRun = Boolean(lastAutomationBatchRun?.run_id);
  const selected = [...document.querySelectorAll("#batchAutomationResults [data-batch-select]:checked")];
  const hasSelection = selected.length > 0;
  const allSelectedAlreadySaved = hasSelection && selected.every(input => input.dataset.batchSaved === "true");
  const save = $("batchSaveBtn");
  const sync = $("batchSyncSheetBtn");
  if (save) save.disabled = !hasRun || !hasSelection || allSelectedAlreadySaved;
  if (sync) {
    const googleReady = Boolean(automationIntegrationStatus?.google_workspace?.enabled);
    sync.disabled = !hasRun || !hasSelection || !googleReady;
  }
}

function selectedAutomationJobIds() {
  return [...document.querySelectorAll("#batchAutomationResults [data-batch-select]:checked")]
    .map(input => Number(input.dataset.batchSelect))
    .filter(id => Number.isInteger(id) && id > 0);
}

function renderAutomationBatchResults(record) {
  const root = $("batchAutomationResults");
  const summary = $("batchAutomationSummary");
  if (!root || !summary) return;
  const results = Array.isArray(record.results) ? record.results : [];
  summary.textContent =
    record.processed + " / " + record.total + " reviewed · " +
    (record.prioritise || 0) + " prioritise · " +
    (record.consider || 0) + " consider · " +
    (record.review || 0) + " manual review · " +
    (record.skip || 0) + " skip · " +
    (record.errors || 0) + " errors.";
  const external = record.external_ai_notice || "";
  const rows = results.map(item => {
    const decision = String(item.decision || "review");
    const canSave = ["prioritise", "consider", "review"].includes(decision);
    const checked = decision === "prioritise";
    const ai = item.ai_relevance
      ? '<p class="batch-ai-note">OpenAI: ' + escapeHtml(item.ai_relevance.verdict ? "aligned" : "review signal") +
        ' · ' + escapeHtml(item.ai_relevance.reason || "") + '</p>'
      : "";
    const tailored = item.ai_tailoring
      ? '<span class="batch-ai-tag">AI resume draft available</span>'
      : "";
    const score = item.score !== null && item.score !== undefined && Number.isFinite(Number(item.score))
      ? Math.round(Number(item.score)) + "/100" : "N/A · insufficient data";
    const matched = Array.isArray(item.matched_skills) ? item.matched_skills.join(", ") : "";
    const missing = Array.isArray(item.missing_skills) ? item.missing_skills.join(", ") : "";
    const developing = Array.isArray(item.developing_skills) ? item.developing_skills.join(", ") : "";
    return '<article class="batch-result-row">' +
      '<label class="batch-result-select" title="' + (canSave ? "Select this job to save it" : "This job has a known eligibility mismatch or cannot be saved") + '">' +
      '<input type="checkbox" data-batch-select="' + Number(item.job_id) + '" ' +
      (canSave ? "" : "disabled ") + (checked ? "checked " : "") + '>' +
      '<span class="sr-only">Select ' + escapeHtml(item.title) + '</span></label>' +
      '<div class="batch-result-main"><div class="batch-result-title"><strong>' +
      escapeHtml(item.title) + '</strong><span>' + escapeHtml(item.company) + '</span></div>' +
      '<div class="batch-result-meta">' + escapeHtml(item.location || "Location not specified") +
      ' · ' + escapeHtml(item.source || "Saved job") + ' · Batch ' + Number(item.batch || 1) + '</div>' +
      '<p class="batch-result-reason">' + escapeHtml(item.decision_reason || "") + '</p>' +
      '<div class="batch-result-skills">' +
      (matched ? '<span><b>Matched:</b> ' + escapeHtml(matched) + '</span>' : '') +
      (developing ? '<span><b>Learning:</b> ' + escapeHtml(developing) + '</span>' : '') +
      (missing ? '<span><b>Not in profile:</b> ' + escapeHtml(missing) + '</span>' : '') +
      '</div>' + ai + (item.error ? '<p class="batch-error">' + escapeHtml(item.error) + '</p>' : '') +
      tailored + '</div>' +
      '<div class="batch-result-side"><span class="batch-decision ' + escapeHtml(decision) + '">' + escapeHtml(decision) + '</span>' +
      '<strong>' + escapeHtml(score) + '</strong>' +
      (item.job_url ? '<a href="' + escapeHtml(safeHttpUrl(item.job_url) || "#") + '" target="_blank" rel="noopener noreferrer">Original listing ↗</a>' : '') +
      '</div></article>';
  }).join("");
  root.innerHTML = external ? '<p class="automation-external-notice">' + escapeHtml(external) + '</p>' : "";
  root.innerHTML += rows || '<div class="pipeline-empty">No batch results were returned.</div>';
  root.querySelectorAll("[data-batch-select]").forEach(input => {
    input.addEventListener("change", updateAutomationBatchButtons);
  });
  updateAutomationBatchButtons();
}

async function runAutomationBatch() {
  const button = $("batchRunBtn");
  const feedback = $("batchAutomationFeedback");
  if (!button || !feedback) return;
  const useAiRelevance = $("batchUseAiRelevance")?.checked === true;
  const useAiTailoring = $("batchUseAiTailoring")?.checked === true;
  const consent = $("batchExternalAiConsent")?.checked === true;
  if ((useAiRelevance || useAiTailoring) && !consent) {
    feedback.textContent = "Tick the external-processing consent box before enabling OpenAI for this run.";
    feedback.className = "inline-feedback error";
    return;
  }
  const payload = {
    max_items: Math.max(1, Math.min(50, Number(val("batchMaxJobs") || 20))),
    batch_size: Math.max(1, Math.min(5, Number(val("batchSize") || 5))),
    only_untracked: $("batchOnlyUntracked")?.checked !== false,
    use_ai_relevance: useAiRelevance,
    use_ai_tailoring: useAiTailoring,
    confirm_external_ai_processing: consent
  };
  button.disabled = true;
  button.textContent = "Reviewing saved jobs…";
  feedback.textContent = "Scoring saved jobs in local batches. Nothing is being submitted.";
  feedback.className = "inline-feedback";
  $("batchAutomationSummary").textContent = "";
  $("batchAutomationResults").innerHTML = "";
  lastAutomationBatchRun = null;
  updateAutomationBatchButtons();
  try {
    const result = await api("/api/pipeline/batch-review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    lastAutomationBatchRun = result;
    renderAutomationBatchResults(result);
    feedback.textContent = "Batch review complete. Select the roles you want to add to your pipeline.";
    feedback.className = "inline-feedback success";
  } catch (error) {
    feedback.textContent = error.message;
    feedback.className = "inline-feedback error";
  } finally {
    button.disabled = false;
    button.textContent = "Run local batch review";
    updateAutomationBatchButtons();
  }
}

async function saveAutomationSelection() {
  const ids = selectedAutomationJobIds();
  const feedback = $("batchAutomationFeedback");
  if (!lastAutomationBatchRun || !ids.length) {
    if (feedback) {
      feedback.textContent = "Select at least one prioritised, considered or manual-review job.";
      feedback.className = "inline-feedback error";
    }
    return;
  }
  const button = $("batchSaveBtn");
  if (button) {
    button.disabled = true;
    button.textContent = "Saving selected jobs…";
  }
  try {
    const result = await api("/api/pipeline/batch-commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        run_id: lastAutomationBatchRun.run_id,
        job_ids: ids,
        create_preparation_drafts: $("batchCreatePreparation")?.checked !== false,
        create_resume_versions: $("batchCreateResume")?.checked !== false,
        export_google_docs: $("batchExportDocs")?.checked === true
      })
    });
    if (feedback) {
      feedback.textContent = result.committed + " selected job(s) saved or reused in your pipeline. Existing statuses were preserved; no applications were submitted.";
      feedback.className = "inline-feedback success";
    }
    const savedIds = new Set(result.results.map(item => item.job_id));
    document.querySelectorAll("#batchAutomationResults [data-batch-select]").forEach(input => {
      if (savedIds.has(Number(input.dataset.batchSelect))) {
        input.dataset.batchSaved = "true";
        input.closest(".batch-result-row")?.classList.add("batch-result-saved");
      }
    });
    await refreshStats();
    updateAutomationBatchButtons();
  } catch (error) {
    if (feedback) {
      feedback.textContent = error.message;
      feedback.className = "inline-feedback error";
    }
  } finally {
    if (button) {
      button.textContent = "Save selected jobs to pipeline";
      updateAutomationBatchButtons();
    }
  }
}

async function syncAutomationSelection() {
  const ids = selectedAutomationJobIds();
  const feedback = $("batchAutomationFeedback");
  if (!lastAutomationBatchRun || !ids.length) {
    if (feedback) {
      feedback.textContent = "Select one or more jobs before syncing to Google Sheets.";
      feedback.className = "inline-feedback error";
    }
    return;
  }
  const button = $("batchSyncSheetBtn");
  if (button) {
    button.disabled = true;
    button.textContent = "Syncing selected rows…";
  }
  try {
    const result = await api("/api/integrations/google-sheets/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_ids: ids,
        spreadsheet_id_or_url: val("batchGoogleSheetId"),
        sheet_range: val("batchGoogleSheetRange") || "Sheet1!A:M",
        run_id: lastAutomationBatchRun.run_id
      })
    });
    if (feedback) {
      feedback.textContent = result.synced + " row(s) appended to Google Sheets using RAW values.";
      feedback.className = "inline-feedback success";
    }
  } catch (error) {
    if (feedback) {
      feedback.textContent = error.message;
      feedback.className = "inline-feedback error";
    }
  } finally {
    if (button) {
      button.textContent = "Sync selected jobs to Sheets";
      updateAutomationBatchButtons();
    }
  }
}

async function importResumeFromGoogleDocs() {
  const feedback = $("batchAutomationFeedback");
  const doc = val("batchGoogleResumeDoc");
  if (doc.length < 15) {
    if (feedback) {
      feedback.textContent = "Paste a Google Docs URL or document ID first.";
      feedback.className = "inline-feedback error";
    }
    return;
  }
  if ($("batchConfirmReplaceResume")?.checked &&
      !window.confirm("Replace the resume text currently saved in AutoApply with the text from this Google Doc? The original Google Doc will not be changed.")) {
    return;
  }
  const button = $("batchImportDocBtn");
  if (button) button.disabled = true;
  try {
    const result = await api("/api/integrations/google-docs/import-resume", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_id_or_url: doc,
        confirm_replace_existing_resume: $("batchConfirmReplaceResume")?.checked === true
      })
    });
    if (feedback) {
      feedback.textContent = "Imported " + result.characters.toLocaleString() + " characters from “" + result.document_title + "” into your local profile.";
      feedback.className = "inline-feedback success";
    }
  } catch (error) {
    if (feedback) {
      feedback.textContent = error.message;
      feedback.className = "inline-feedback error";
    }
  } finally {
    if (button) button.disabled = !automationIntegrationStatus?.google_workspace?.enabled;
  }
}

