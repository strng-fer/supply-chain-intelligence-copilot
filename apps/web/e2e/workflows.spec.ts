import { expect, test } from "@playwright/test";
import { API, apiToken, login } from "./helpers";

test.describe.configure({ timeout: 180_000 });

test("Copilot answers a KPI question with evidence, period and SQL preview", async ({ page }) => {
  await login(page, "analyst");
  await page.getByRole("navigation", { name: "Navigasi utama" }).getByRole("link", { name: "AI Copilot" }).click();
  await page.getByLabel("Pertanyaan").fill("Berapa OTIF dan fill rate periode ini?");
  await page.getByRole("button", { name: "Kirim" }).click();
  await expect(page.getByRole("heading", { name: "Ringkasan" })).toBeVisible({ timeout: 150_000 });
  await expect(page.getByRole("heading", { name: "Temuan dari data" })).toBeVisible();
  await expect(page.getByText(/Intent: kpi_lookup/)).toBeVisible();
  await expect(page.getByText("Bukti data (SQL)")).toBeVisible();
  await page.getByText("Lihat SQL").first().click();
  await expect(page.locator("pre").first()).toContainText("analytics.");
});

test("Copilot SOP question cites the replenishment SOP", async ({ page }) => {
  await login(page, "analyst");
  await page.goto("/copilot");
  await page.getByLabel("Pertanyaan").fill("Bagaimana aturan menghitung stock cover dan kapan SKU harus dieskalasi?");
  await page.getByRole("button", { name: "Kirim" }).click();
  await expect(page.getByText("Sitasi SOP")).toBeVisible({ timeout: 150_000 });
  await expect(page.getByText(/Inventory Monitoring and Replenishment/).first()).toBeVisible();
});

test("weekly report generates and exports Markdown with the disclaimer", async ({ page }) => {
  await login(page, "analyst");
  await page.goto("/reports");
  await page.getByRole("button", { name: "Buat weekly report" }).click();
  await expect(page.getByRole("heading", { name: "Ringkasan eksekutif" })).toBeVisible();
  await expect(page.locator("dt", { hasText: /^Pembanding$/ })).toBeVisible();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export MD" }).click()]);
  const path = await download.path();
  const fs = await import("node:fs/promises");
  const text = await fs.readFile(path, "utf8");
  expect(text.toLowerCase()).toContain("sintetis");
});

test("weekly report generates and exports directly to PDF", async ({ page }) => {
  await login(page, "analyst");
  await page.goto("/reports");
  const [directDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Buat & Export PDF" }).click(),
  ]);
  expect(directDownload.suggestedFilename()).toMatch(/\.pdf$/i);
  const fs = await import("node:fs/promises");
  const directBytes = await fs.readFile(await directDownload.path());
  expect(directBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");

  await expect(page.getByRole("heading", { name: "Ringkasan eksekutif" })).toBeVisible();
  const [previewDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Export PDF", exact: true }).click(),
  ]);
  expect(previewDownload.suggestedFilename()).toMatch(/\.pdf$/i);
  const previewBytes = await fs.readFile(await previewDownload.path());
  expect(previewBytes.subarray(0, 5).toString("ascii")).toBe("%PDF-");
});

test("draft → submit → manager approve, with simulated-only notice and audit trail", async ({ page, request }) => {
  const analyst = await apiToken(request, "analyst");
  const created = await request.post(`${API}/recommendations`, {
    headers: { Authorization: `Bearer ${analyst}` },
    data: { type: "DELIVERY_INVESTIGATION", title: `E2E investigasi ${Date.now()}`, rationale: "Dibuat oleh test E2E." },
  });
  expect(created.status()).toBe(201);
  const rec = await created.json();

  const viewer = await apiToken(request, "viewer");
  const denied = await request.post(`${API}/recommendations/${rec.id}/decision`, {
    headers: { Authorization: `Bearer ${viewer}` },
    data: { decision: "APPROVE" },
  });
  expect(denied.status()).toBe(403);

  await login(page, "analyst");
  await page.goto(`/approvals?id=${rec.id}`);
  await page.getByRole("button", { name: "Kirim untuk review" }).click();
  await expect(page.getByText(/SUBMIT: DRAFT → PENDING_REVIEW/)).toBeVisible();
  await page.getByRole("button", { name: "Keluar" }).click();

  await login(page, "manager");
  await page.goto(`/approvals?id=${rec.id}`);
  await expect(page.getByText(/Tidak ada tindakan ke sistem eksternal|tidak ada tindakan ke sistem eksternal/).first()).toBeVisible();
  await page.getByRole("button", { name: "Setujui" }).click();
  await expect(page.getByText("Disetujui dalam workflow demo — tidak ada tindakan ke sistem eksternal.").first()).toBeVisible();
  await expect(page.getByText(/APPROVE: PENDING_REVIEW → APPROVED/)).toBeVisible();

  await page.goto("/admin");
  await expect(page.getByRole("table", { name: "Audit log" })).toBeVisible();
});
