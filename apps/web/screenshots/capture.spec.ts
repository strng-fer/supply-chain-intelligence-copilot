import { expect, test } from "@playwright/test";
import path from "node:path";

// Captures README screenshots from the running local stack (scripts/start_all.ps1).
// Run: npx playwright test --config playwright.screens.config.ts
const OUT = path.resolve(__dirname, "../../../docs/images");

async function login(page: import("@playwright/test").Page, username: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(`${username}-demo`);
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

test.describe.configure({ mode: "serial", timeout: 300_000 });

test("dashboards", async ({ page }) => {
  await login(page, "manager");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${OUT}/overview.png`, fullPage: true });

  await page.goto("/inventory");
  await expect(page.getByRole("table", { name: "Tabel risiko inventory" })).toBeVisible();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${OUT}/inventory.png` });

  await page.goto("/logistics?late_only=true");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${OUT}/logistics.png`, fullPage: true });

  await page.goto("/procurement?tab=scorecard");
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${OUT}/supplier-scorecard.png` });
});

test("copilot RCA with evidence", async ({ page }) => {
  await login(page, "analyst");
  await page.goto("/copilot");
  await page.getByLabel("Pertanyaan").fill("Mengapa shipment terlambat meningkat? Bandingkan carrier, warehouse asal, dan wilayah tujuan.");
  await page.getByRole("button", { name: "Kirim" }).click();
  await expect(page.getByRole("heading", { name: "Ringkasan" })).toBeVisible({ timeout: 280_000 });
  await page.getByText("Lihat SQL").first().click();
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}/copilot-rca.png`, fullPage: true });
});

test("weekly report and approvals", async ({ page }) => {
  await login(page, "analyst");
  await page.goto("/reports");
  await page.getByRole("button", { name: "Buat weekly report" }).click();
  await expect(page.getByRole("heading", { name: "Ringkasan eksekutif" })).toBeVisible();
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}/weekly-report.png`, fullPage: true });

  await login(page, "manager");
  await page.goto(process.env.SCREEN_REC_ID ? `/approvals?id=${process.env.SCREEN_REC_ID}` : "/approvals");
  await page.waitForTimeout(1000);
  if (!process.env.SCREEN_REC_ID) {
    const first = page.getByRole("table", { name: "Daftar rekomendasi" }).getByRole("button").first();
    if (await first.count()) {
      await first.click();
      await page.waitForTimeout(1000);
    }
  }
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${OUT}/approvals.png` });
});
