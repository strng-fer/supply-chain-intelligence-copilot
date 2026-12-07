import { defineConfig, devices } from "@playwright/test";

/** Screenshot capture for docs/images (not part of the E2E suite). */
export default defineConfig({
  testDir: "./screenshots",
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:3000" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 } }],
});
