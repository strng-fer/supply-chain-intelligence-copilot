import { expect, type APIRequestContext, type Page } from "@playwright/test";

export const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8000/api/v1";

export async function login(page: Page, username: string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(`${username}-demo`);
  await page.getByRole("button", { name: "Masuk" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

export async function apiToken(request: APIRequestContext, username: string): Promise<string> {
  const r = await request.post(`${API}/auth/login`, { data: { username, password: `${username}-demo` } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).access_token as string;
}

export async function apiGet<T>(request: APIRequestContext, token: string, path: string): Promise<T> {
  const r = await request.get(`${API}${path}`, { headers: { Authorization: `Bearer ${token}` } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()) as T;
}
