import assert from "node:assert/strict";
import { chromium } from "playwright";
import { mkdir } from "node:fs/promises";

const baseUrl = process.env.AUTOAPPLY_BASE_URL || "http://127.0.0.1:8000";
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const pageErrors = [];
page.on("pageerror", error => pageErrors.push(error.message));

try {
  const health = await page.request.get(baseUrl + "/api/health");
  assert.equal(health.status(), 200, "API health route should respond");

  const profile = await page.request.put(baseUrl + "/api/candidate", {
    data: {
      full_name: "AutoApply UI Test",
      email: "ui-test@example.com",
      location: "Ahmedabad",
      target_roles: "Business Analyst",
      education: "BSc Data Science",
      graduation_year: "2027",
      skills: "SQL, Excel",
    },
  });
  assert.equal(profile.status(), 200, "Candidate profile should save");

  const job = await page.request.post(baseUrl + "/api/jobs", {
    data: {
      title: "Graduate Business Analyst — UI test",
      company: "Example India",
      location: "Ahmedabad",
      description: "Entry-level role involving SQL, Excel and business reporting.",
      url: "https://careers.example.com/graduate-business-analyst",
      source: "UI smoke test",
      skills: ["SQL", "Excel"],
    },
  });
  assert.equal(job.status(), 200, "A test opportunity should be created");

  const response = await page.goto(baseUrl, { waitUntil: "networkidle" });
  assert.equal(response?.status(), 200, "Dashboard should load");
  await page.locator("#indiaSearchQuery").waitFor();
  const artifactDir = process.env.UI_ARTIFACT_DIR || "/tmp/autoapply-ui";
  await mkdir(artifactDir, { recursive: true });
  await page.screenshot({ path: artifactDir + "/discover-desktop.png", fullPage: true });

  // Navigation must work from every visible destination.
  for (const view of ["pipeline", "preparation", "profile", "sources", "discover"]) {
    await page.locator(".nav-link[data-view='" + view + "']").click();
    await page.locator("#view-" + view + ".active").waitFor();
  }

  // Candidate-owned skill aliases, proficiency and evidence notes should be editable.
  await page.locator(".nav-link[data-view='profile']").click();
  await page.locator("#candidateSkillName").fill("Dataiku");
  await page.locator("#candidateSkillAliases").fill("Dataiku DSS");
  await page.locator("#candidateSkillCategory").selectOption("analytics");
  await page.locator("#candidateSkillProficiency").selectOption("intermediate");
  await page.locator("#candidateSkillEvidenceType").selectOption("project");
  await page.locator("#candidateSkillEvidenceNote").fill("Used in a university analytics project.");
  await page.locator("#candidateSkillSaveButton").click();
  await page.locator("#candidateSkillsList .candidate-skill-item").waitFor();
  assert.match(await page.locator("#candidateSkillsList").innerText(), /Dataiku/);
  await page.locator("#candidateSkillsList .candidate-skill-item").getByRole("button", { name: "Edit" }).click();
  await page.locator("#candidateSkillProficiency").selectOption("learning");
  await page.locator("#candidateSkillSaveButton").click();
  await page.locator("#candidateSkillsList .skill-level.learning").waitFor();
  page.once("dialog", dialog => dialog.accept());
  await page.locator("#candidateSkillsList .candidate-skill-item").getByRole("button", { name: /Remove Dataiku/ }).click();
  await page.locator("#candidateSkillsList").getByText(/No custom skills yet/).waitFor();

  // Return to Discover after testing Profile interactions.
  await page.locator(".nav-link[data-view='discover']").click();
  await page.locator("#view-discover.active").waitFor();

  // A saved workspace listing should render with the expected primary action.
  await page.locator("#jobs .job-card").first().waitFor();
  await page.waitForTimeout(300);
  assert.match(await page.locator("#jobs").innerText(), /Graduate Business Analyst/);

  // Trust & freshness should distinguish an employer posting date from local observation dates.
  const trustPanel = page.locator("#jobs .job-card").first().locator("details.job-trust-panel");
  await trustPanel.waitFor();
  await trustPanel.locator("summary").click();
  const trustText = await trustPanel.innerText();
  assert.match(trustText, /Employer posting date not supplied/);
  assert.match(trustText, /First added to AutoApply/i);
  assert.match(trustText, /Last seen in a provider search/i);
  assert.match(trustText, /not a scam verdict/);

  // Reviewing should produce a readable decision card even without an uploaded CV.
  await page.locator("#jobs .job-card").first().getByRole("button", { name: /Review role/ }).click();
  await page.locator("#jobs .job-card .review-card").waitFor();

  // One-click Quick Prep should save the job, create local drafts and open Preparation Studio.
  await page.locator("#jobs .job-card").first().getByRole("button", { name: /Quick Prep/ }).click();
  await page.locator("#view-preparation.active").waitFor();
  await page.locator("#prepApplicationSelect").waitFor();
  await page.locator("#prepWorkspace").waitFor({ state: "visible" });
  assert.equal(await page.locator("#prepEmpty").isHidden(), true, "Preparation empty state should hide once an opportunity is selected");
  await page.waitForTimeout(400);
  await page.screenshot({ path: artifactDir + "/preparation-desktop.png", fullPage: true });

  // Pipeline notes must persist and status changes must go through the confirmation dialog.
  await page.locator(".nav-link[data-view='pipeline']").click();
  const row = page.locator("#apps .pipeline-item").first();
  await row.waitFor();
  const note = "UI smoke test — follow up with recruiter next Tuesday.";
  await row.locator("details.pipeline-notes summary").click();
  await row.locator("textarea[id^='application-notes-']").fill(note);
  await row.getByRole("button", { name: "Save note" }).click();
  await page.waitForFunction(() => {
    const status = document.querySelector("#apps .pipeline-note-status");
    return status && status.textContent === "Saved";
  }, null, { timeout: 10000 });

  page.once("dialog", dialog => dialog.accept());
  await row.locator("select").selectOption("Applied");
  await row.locator(".pipeline-row-feedback").waitFor();
  assert.equal(await row.locator(".pipeline-row-feedback").textContent(), "Application marked as submitted.");

  const summary = await page.request.get(baseUrl + "/api/dashboard/summary");
  assert.equal(summary.status(), 200);
  const summaryData = await summary.json();
  assert.equal(summaryData.saved_opportunities, 0);
  assert.equal(summaryData.active_applications, 1);
  const pipelineReload = await page.request.get(baseUrl + "/api/applications");
  const pipelineRows = await pipelineReload.json();
  assert.equal(pipelineRows[0].notes, note, "Pipeline note should survive a status change");

  // Run the new local-first batch workflow from the Sources screen.
  await page.locator(".nav-link[data-view='sources']").click();
  await page.locator("#batchIntegrationStatus").waitFor();
  await page.locator("#batchOnlyUntracked").uncheck();
  await page.locator("#batchRunBtn").click();
  await page.locator("#batchAutomationResults .batch-result-row").first().waitFor();
  const batchSelect = page.locator("#batchAutomationResults [data-batch-select]").first();
  assert.equal(await batchSelect.isChecked(), true, "A high-fit job should be preselected for review");
  assert.equal(await page.locator("#batchUseAiRelevance").isChecked(), false, "External AI must remain off by default");
  assert.equal(await page.locator("#batchUseAiTailoring").isChecked(), false, "External AI tailoring must remain off by default");
  await page.locator("#batchSaveBtn").click();
  await page.waitForFunction(() => {
    const message = document.querySelector("#batchAutomationFeedback");
    return message && message.textContent.includes("1 selected job(s) saved or reused");
  }, null, { timeout: 10000 });
  await page.locator("#batchAutomationPanel").scrollIntoViewIfNeeded();
  await page.waitForTimeout(450);
  await page.screenshot({ path: artifactDir + "/sources-batch-desktop.png" });
  const afterBatch = await page.request.get(baseUrl + "/api/applications");
  assert.equal((await afterBatch.json()).length, 1, "Batch commit should reuse an existing application, not duplicate it");
  const preparationAfterBatch = await page.request.get(baseUrl + "/api/applications/1/preparation");
  assert.equal(preparationAfterBatch.status(), 200);
  assert.match((await preparationAfterBatch.json()).cover_letter_draft, /Graduate Business Analyst/);

  // Verify visible layout at representative desktop, tablet and mobile widths.
  const viewports = [
    { width: 1920, height: 1080 },
    { width: 1366, height: 768 },
    { width: 1024, height: 768 },
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
    { width: 320, height: 700 },
  ];
  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    for (const responsiveView of ["pipeline", "sources"]) {
      await page.locator(".nav-link[data-view='" + responsiveView + "']").click();
      await page.locator("#view-" + responsiveView + ".active").waitFor();
      await page.waitForTimeout(350);
      if (viewport.width === 390 && responsiveView === "pipeline") {
        await page.locator("#apps .pipeline-item").first().scrollIntoViewIfNeeded();
        await page.waitForTimeout(350);
        await page.screenshot({ path: artifactDir + "/pipeline-mobile.png" });
      }
      if (viewport.width === 390 && responsiveView === "sources") {
        await page.locator("#batchAutomationPanel").scrollIntoViewIfNeeded();
        await page.waitForTimeout(350);
        await page.screenshot({ path: artifactDir + "/sources-batch-mobile.png" });
      }
      const dimensions = await page.evaluate(() => {
      const overflows = [...document.querySelectorAll("body *")].map(element => {
        const rect = element.getBoundingClientRect();
        return {
          tag: element.tagName,
          id: element.id || "",
          className: typeof element.className === "string" ? element.className : "",
          left: Math.round(rect.left),
          right: Math.round(rect.right),
          width: Math.round(rect.width),
          scrollWidth: element.scrollWidth,
          clientWidth: element.clientWidth,
        };
      }).filter(item =>
        item.right > window.innerWidth + 1 ||
        (item.scrollWidth > item.clientWidth + 1 && item.clientWidth > 0)
      ).slice(0, 30);
      return {
        viewport: document.documentElement.clientWidth,
        document: document.documentElement.scrollWidth,
        body: document.body.scrollWidth,
        overflows,
      };
    });
      assert.ok(
        dimensions.document <= dimensions.viewport + 1 && dimensions.body <= dimensions.viewport + 1,
        "Horizontal overflow in " + responsiveView + " at " + viewport.width + "px: " + JSON.stringify(dimensions),
      );
    }
  }

  assert.deepEqual(pageErrors, [], "Browser runtime errors: " + pageErrors.join("; "));
  console.log("PASS: dashboard navigation, review, preparation, pipeline notes/status, exact metrics and six responsive widths.");
} finally {
  await browser.close();
}
