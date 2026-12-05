import { expect, test } from "@playwright/test";
import { login, watchConsole } from "./helpers";

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

test("on a phone the navigation is the title and the account menu", async ({ page }) => {
  const con = watchConsole(page);
  await login(page);
  await expect(page.getByRole("heading", { name: "Materie" })).toBeVisible();
  await expect(page.locator(".bottom-nav")).toHaveCount(0);
  await page.locator("#user-menu summary").click();
  await expect(page.locator("#user-menu").getByText("Materie")).toBeVisible();
  await expect(page.locator("#user-menu").getByText("Lezioni")).toHaveCount(0);
  await expect(page.locator("#user-menu").getByText("Da smistare")).toHaveCount(0);
  con.assertClean([/status of 404/]);
});

test("the file limits settings render, and the search index has no settings any more", async ({ page }) => {
  const con = watchConsole(page);
  await login(page);
  await page.goto("/admin/settings#uploads");
  await expect(page.getByText("Limiti dei file")).toBeVisible();
  await expect(page.getByText(/Indice ed embeddings/)).toHaveCount(0);
  con.assertClean([/status of 404/]);
});
