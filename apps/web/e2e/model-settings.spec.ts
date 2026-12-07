import { expect, test } from "@playwright/test";
import { login } from "./helpers";

test("manager and admin can configure LLM models and API keys with RBAC and responsive layout", async ({ page }) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  // 1. Manager sees Audit log by default on /admin and can switch to Pengaturan Model AI.
  await login(page, "manager");
  await page.goto("/admin");
  await expect(page.getByRole("table", { name: "Audit log" })).toBeVisible();

  await page.getByRole("tab", { name: "Pengaturan Model AI" }).click();
  await expect(page).toHaveURL(/tab=model/);
  await expect(page.getByText("Model AI aktif saat ini")).toBeVisible();

  // Live Ollama discovery shows qwen2.5:3b and excludes embedding model bge-m3.
  const discoveredBtn = page.getByRole("button", { name: /qwen2\.5:3b/ }).first();
  await expect(discoveredBtn).toBeVisible();
  await expect(page.getByRole("button", { name: /bge-m3/ })).toHaveCount(0);

  // Test connection against local Ollama.
  await page.getByRole("button", { name: "Uji koneksi" }).click();
  await expect(page.getByText(/Koneksi Ollama berhasil dan model tersedia/)).toBeVisible();

  // Reload live model list explicitly.
  await page.getByRole("button", { name: "Muat daftar model" }).click();
  await expect(discoveredBtn).toBeVisible();

  // Switch across providers and check defaults.
  await page.getByRole("radio", { name: /OpenAI \(ChatGPT\)/ }).click();
  await expect(page.getByLabel("Base URL endpoint")).toHaveValue("https://api.openai.com/v1");
  await expect(page.getByLabel("ID model chat")).toHaveValue("gpt-4o-mini");

  await page.getByRole("radio", { name: /Anthropic \(Claude\)/ }).click();
  await expect(page.getByLabel("Base URL endpoint")).toHaveValue("https://api.anthropic.com");
  await expect(page.getByLabel("ID model chat")).toHaveValue("claude-sonnet-4-5");

  await page.getByRole("radio", { name: /DeepSeek/ }).click();
  await expect(page.getByLabel("Base URL endpoint")).toHaveValue("https://api.deepseek.com/v1");
  await expect(page.getByLabel("ID model chat")).toHaveValue("deepseek-chat");

  // OpenAI-Compatible presets + write-only API key toggle + save.
  await page.getByRole("radio", { name: /OpenAI-Compatible/ }).click();
  await page.getByRole("button", { name: "Google Gemini" }).click();
  await expect(page.getByLabel("Base URL endpoint")).toHaveValue(
    "https://generativelanguage.googleapis.com/v1beta/openai",
  );
  await expect(page.getByLabel("ID model chat")).toHaveValue("gemini-2.5-flash");

  await page.getByRole("button", { name: "OpenRouter" }).click();
  await expect(page.getByLabel("Base URL endpoint")).toHaveValue("https://openrouter.ai/api/v1");

  const secretKey = "sk-or-e2e-test-key-123456";
  const keyInput = page.getByLabel("API Key untuk OpenAI-Compatible (Custom / Gemini / OpenRouter / Groq)");
  await expect(keyInput).toHaveAttribute("type", "password");
  await keyInput.fill(secretKey);
  await page.getByRole("button", { name: "Tampilkan API key" }).click();
  await expect(keyInput).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Sembunyikan API key" }).click();
  await expect(keyInput).toHaveAttribute("type", "password");

  await page.getByRole("button", { name: "deepseek/deepseek-chat" }).click();
  await expect(page.getByLabel("ID model chat")).toHaveValue("deepseek/deepseek-chat");

  await page.getByRole("button", { name: "Simpan pengaturan model" }).click();
  await expect(page.getByText(/Pengaturan model disimpan/)).toBeVisible();

  // Persist across full reload without exposing the secret key.
  await page.reload();
  await expect(page.getByText("deepseek/deepseek-chat").first()).toBeVisible();
  await expect(page.getByText(/Pengaturan aplikasi/)).toBeVisible();
  await expect(page.getByText(/\*\*\*\*3456/).first()).toBeVisible();
  const bodyText = await page.locator("body").innerText();
  expect(bodyText).not.toContain(secretKey);

  // Copilot displays active model and Ganti model shortcut for Manager.
  await page.goto("/copilot");
  await expect(page.getByText(/Model aktif:/)).toBeVisible();
  await expect(page.getByText(/openai_compat · deepseek\/deepseek-chat/)).toBeVisible();
  await page.getByRole("link", { name: "Ganti model" }).click();
  await expect(page).toHaveURL(/\/admin\?tab=model/);

  // Switch back to Ollama so OpenAI-Compatible key is inactive, then test Escape + Delete key + Reset.
  await page.getByRole("radio", { name: /Ollama \(Lokal\)/ }).click();
  await page.getByRole("button", { name: "Simpan pengaturan model" }).click();
  await expect(page.getByText(/Pengaturan model disimpan: Ollama/)).toBeVisible();

  await page.getByRole("radio", { name: /OpenAI-Compatible/ }).click();
  await page.getByRole("button", { name: "Hapus API key tersimpan" }).click();
  await expect(page.getByRole("button", { name: "Ya, hapus key" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Ya, hapus key" })).toHaveCount(0);

  await page.getByRole("button", { name: "Hapus API key tersimpan" }).click();
  await page.getByRole("button", { name: "Ya, hapus key" }).click();
  await expect(page.getByText(/API key tersimpan untuk .* telah dihapus/)).toBeVisible();

  await page.getByRole("button", { name: "Reset ke default (.env)" }).click();
  await expect(page.getByRole("button", { name: "Ya, reset" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Ya, reset" })).toHaveCount(0);

  await page.getByRole("button", { name: "Reset ke default (.env)" }).click();
  await page.getByRole("button", { name: "Ya, reset" }).click();
  await expect(page.getByText(/Pengaturan dikembalikan ke default \.env/)).toBeVisible();

  // Responsive checks across mobile (390), tablet (768), and desktop (1440) + keyboard Tab.
  for (const vp of [
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(vp);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  }
  const saveBox = await page.getByRole("button", { name: "Simpan pengaturan model" }).boundingBox();
  expect(saveBox?.height ?? 0).toBeGreaterThanOrEqual(44);
  await page.getByLabel("ID model chat").focus();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Temperature (0.0 sampai 2.0)")).toBeFocused();

  // 2. Admin can access all 4 tabs including Pengaturan Model AI.
  await page.getByRole("button", { name: "Keluar" }).click();
  await login(page, "admin");
  await page.goto("/admin?tab=model");
  await expect(page.getByRole("tab", { name: "Sistem & user" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "Pengaturan Model AI" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByText("Model AI aktif saat ini")).toBeVisible();

  // 3. Analyst sees active model on /copilot without Ganti model link, and is blocked on /admin.
  await page.getByRole("button", { name: "Keluar" }).click();
  await login(page, "analyst");
  await page.goto("/copilot");
  await expect(page.getByText(/Model aktif:/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Ganti model" })).toHaveCount(0);
  await page.goto("/admin?tab=model");
  await expect(page.getByText("Halaman ini membutuhkan role Manager atau Admin.")).toBeVisible();

  expect(consoleErrors).toEqual([]);
  expect(pageErrors).toEqual([]);
});
