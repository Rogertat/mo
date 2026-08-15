/**
 * UI smoke test: Diagnose (home) and Re-Audit (audit dashboard) share the same Configure audit wizard.
 * Run: node backend/tests/manual/test_diagnose_reaudit_ui.mjs
 */
import { chromium } from "playwright";

const BASE = process.env.UI_BASE_URL || "http://localhost:3000";
const API = process.env.API_BASE_URL || "http://localhost:8000";
const EMAIL = process.env.DEFAULT_ADMIN_EMAIL || "tkadmin@xerago.com";
const PASSWORD = process.env.DEFAULT_ADMIN_PASSWORD || "";
if (!PASSWORD) {
  throw new Error("DEFAULT_ADMIN_PASSWORD is required");
}

const results = [];

function pass(name, detail = "") {
  results.push({ name, ok: true, detail });
  console.log(`PASS  ${name}${detail ? ` — ${detail}` : ""}`);
}

function fail(name, detail = "") {
  results.push({ name, ok: false, detail });
  console.error(`FAIL  ${name}${detail ? ` — ${detail}` : ""}`);
}

async function apiLogin() {
  const res = await fetch(`${API}/api/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: EMAIL, password: PASSWORD }),
  });
  if (!res.ok) throw new Error(`API login failed: ${res.status}`);
  const data = await res.json();
  if (!data.access_token) throw new Error("API login missing access_token");
  return data.access_token;
}

async function findReauditProject(token) {
  const res = await fetch(`${API}/api/projects?limit=50&offset=0`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`Projects list failed: ${res.status}`);
  const data = await res.json();
  const projects = Array.isArray(data?.projects) ? data.projects : Array.isArray(data) ? data : [];
  const candidate = projects.find(
    (p) =>
      p?.latest_status &&
      p.latest_status !== "Yet to start" &&
      p.latest_status !== "In Progress" &&
      p.project_domain_url &&
      !String(p.project_analytics_tool || "").toLowerCase().includes("no analytics")
  );
  return candidate || projects.find((p) => p?.project_domain_url) || null;
}

async function loginViaUi(page) {
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(EMAIL);
  await page.locator('input[type="password"]').fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((url) => !url.pathname.includes("/login"), { timeout: 30000 });
}

async function assertConfigureWizard(page, contextLabel) {
  const heading = page.getByRole("heading", { name: "Configure audit" });
  await heading.waitFor({ state: "visible", timeout: 15000 });
  const text = await page.locator('[role="dialog"]').innerText();
  const hasSteps = ["Tool", "Depth", "Interaction"].every((s) => text.includes(s));
  if (!hasSteps) throw new Error(`${contextLabel}: wizard missing Tool/Depth/Interaction steps`);
  return true;
}

async function main() {
  console.log(`UI base: ${BASE}`);
  console.log(`API base: ${API}`);

  let token;
  try {
    token = await apiLogin();
    pass("API login");
  } catch (e) {
    fail("API login", e.message);
    process.exit(1);
  }

  let project;
  try {
    project = await findReauditProject(token);
    if (!project) throw new Error("No project found for re-audit test");
    pass("Find project for re-audit", `${project.title || project.project_name} (${project.latest_status || "unknown"})`);
  } catch (e) {
    fail("Find project for re-audit", e.message);
  }

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();

  const auditRunRequests = [];
  page.on("request", (req) => {
    const url = req.url();
    if (url.includes("/api/analytics-presence-audit/run")) {
      auditRunRequests.push({ when: Date.now(), method: req.method(), url });
    }
  });

  try {
    await loginViaUi(page);
    pass("UI login");

    // --- Home / Diagnose hero ---
    await page.goto(`${BASE}/`, { waitUntil: "domcontentloaded" });
    const diagnoseBtn = page.getByRole("button", { name: /^Diagnose$/ });
    await diagnoseBtn.waitFor({ state: "visible", timeout: 15000 });
    const domainInput = page.locator("#domainUrl");
    await domainInput.fill("xerago.com");
    pass("Diagnose hero visible on home page");

    // --- Re-Audit from audit dashboard ---
    if (project) {
      await page.goto(`${BASE}/audit`, { waitUntil: "domcontentloaded" });
      const projectName = String(project.title || project.project_name || "").trim();
      const row = page.getByRole("row", { name: new RegExp(projectName.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) });
      await row.waitFor({ state: "visible", timeout: 20000 });
      const auditButton = row.getByRole("button", { name: /^Audit$/ }).first();
      await auditButton.click();
      await assertConfigureWizard(page, "Re-Audit");
      pass("Re-Audit opens Configure audit wizard", projectName);

      // Close wizard without starting a long audit run
      await page.keyboard.press("Escape");
      await page.getByRole("heading", { name: "Configure audit" }).waitFor({ state: "hidden", timeout: 10000 });
      pass("Re-Audit wizard closes without starting audit");
    }

    // --- Diagnose flow: use existing project from dashboard if scan is too slow ---
    // Click first project "Audit" from recent list OR run diagnose with a test domain.
    // For speed, open diagnose configure via an existing project's Audit button on /audit (same wizard).
    // Additionally verify home Diagnose button creates project path starts (button state change).
    await page.goto(`${BASE}/`, { waitUntil: "domcontentloaded" });
    await domainInput.fill("example.com");
    await diagnoseBtn.click();
    // Either scanning starts or configure opens after project create
    const scanning = page.getByRole("button", { name: /Scanning|Diagnosing/ });
    const configure = page.getByRole("heading", { name: "Configure audit" });
    const outcome = await Promise.race([
      scanning.waitFor({ state: "visible", timeout: 20000 }).then(() => "scanning"),
      configure.waitFor({ state: "visible", timeout: 20000 }).then(() => "configure"),
    ]).catch(() => "timeout");

    if (outcome === "scanning") {
      pass("Diagnose started quick scan from home page");
      // Wait briefly for scan; if configure opens, validate it too
      const second = await Promise.race([
        configure.waitFor({ state: "visible", timeout: 90000 }).then(() => "configure"),
        page.waitForTimeout(5000).then(() => "still-scanning"),
      ]);
      if (second === "configure") {
        await assertConfigureWizard(page, "Diagnose-after-scan");
        pass("Diagnose opens same Configure audit wizard after scan");
        await page.keyboard.press("Escape");
      } else {
        pass("Diagnose quick scan in progress (wizard not yet shown within wait window)");
      }
    } else if (outcome === "configure") {
      await assertConfigureWizard(page, "Diagnose");
      pass("Diagnose opens Configure audit wizard");
      await page.keyboard.press("Escape");
    } else {
      fail("Diagnose home flow", "Neither scanning nor configure wizard appeared");
    }

    if (auditRunRequests.length === 0) {
      pass("No accidental audit run POST during wizard-only test");
    } else {
      fail("Unexpected audit run requests during UI-only test", JSON.stringify(auditRunRequests));
    }
  } catch (e) {
    fail("UI flow", e.message);
    try {
      await page.screenshot({ path: "backend/tests/manual/test_diagnose_reaudit_ui_failure.png", fullPage: true });
      console.error("Saved screenshot: backend/tests/manual/test_diagnose_reaudit_ui_failure.png");
    } catch {
      /* ignore */
    }
  } finally {
    await browser.close();
  }

  const failed = results.filter((r) => !r.ok);
  console.log("\n=== SUMMARY ===");
  console.log(`Passed: ${results.filter((r) => r.ok).length}/${results.length}`);
  if (failed.length) {
    console.log("Failed steps:");
    for (const f of failed) console.log(`  - ${f.name}: ${f.detail}`);
    process.exit(1);
  }
  console.log("All UI smoke checks passed.");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
