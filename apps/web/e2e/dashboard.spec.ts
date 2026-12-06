import { expect, test } from "@playwright/test";
import { apiGet, apiToken, login } from "./helpers";

type Kpi = { value: number | null; status: string };

test("Overview KPI values come from the API", async ({ page, request }) => {
  const token = await apiToken(request, "manager");
  const overview = await apiGet<{ kpis: Record<string, Kpi> }>(request, token, "/overview");
  await login(page, "manager");
  const otif = overview.kpis.otif.value;
  expect(otif).not.toBeNull();
  const expected = `${(otif as number).toFixed(1).replace(".", ",")}%`;
  await expect(page.getByText(expected).first()).toBeVisible();
  await expect(page.getByText("Data demo sintetis")).toBeVisible();
});

test("region filter persists across pages and can be reset", async ({ page }) => {
  await login(page, "manager");
  await page.getByRole("combobox", { name: "Region" }).selectOption("Jawa");
  await expect(page).toHaveURL(/region=Jawa/);
  for (const name of ["Inventory", "Logistics", "Procurement"]) {
    await page.getByRole("navigation", { name: "Navigasi utama" }).getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
    await expect(page).toHaveURL(/region=Jawa/);
    await expect(page.getByRole("combobox", { name: "Region" })).toHaveValue("Jawa");
  }
  await page.getByRole("button", { name: "Reset filter" }).click();
  await expect(page).not.toHaveURL(/region=/);
});

test("KPI drilldown keeps filter context and opens a shipment timeline", async ({ page }) => {
  await login(page, "manager");
  await page.getByRole("combobox", { name: "Region" }).selectOption("Jawa");
  await expect(page).toHaveURL(/region=Jawa/);
  await page.getByRole("link", { name: /^Delayed Shipments/ }).click();
  await expect(page).toHaveURL(/\/logistics\?.*late_only=true/);
  await expect(page).toHaveURL(/region=Jawa/);
  const firstShipment = page.getByRole("table", { name: "Tabel shipment" }).getByRole("link").first();
  await expect(firstShipment).toBeVisible();
  await firstShipment.click();
  await expect(page.getByRole("heading", { name: /Shipment SHP-/ })).toBeVisible();
  await expect(page.getByText("Timeline event")).toBeVisible();
});

test("viewer cannot see admin and cannot use Copilot", async ({ page }) => {
  await login(page, "viewer");
  const nav = page.getByRole("navigation", { name: "Navigasi utama" });
  await expect(nav.getByRole("link", { name: /Admin/ })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "AI Copilot" })).toHaveCount(0);
  await page.goto("/copilot");
  await expect(page.getByText("Copilot membutuhkan role Analyst")).toBeVisible();
});

test("mobile layout keeps critical controls reachable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "manager");
  const menu = page.getByRole("button", { name: "Buka navigasi" });
  await expect(menu).toBeVisible();
  await expect(page.getByRole("button", { name: "Reset filter" })).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await menu.click();
  await page.getByRole("dialog", { name: "Navigasi" }).getByRole("link", { name: "Inventory" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Inventory");
});
