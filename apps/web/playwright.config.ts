import { defineConfig, devices } from "@playwright/test";

/**
 * E2E runs against an already running stack:
 *   API  http://127.0.0.1:8000  (backend: uvicorn app.main:app)
 *   Web  http://127.0.0.1:3000  (npm run build && npm run start)
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
});
