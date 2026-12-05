import { expect, type Page } from "@playwright/test";

export const USER = "e2e";
export const PASSWORD = "e2e-password-1234";

/** Fail the test on any console error (CSP violations show up here too). */
export function watchConsole(page: Page) {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
  return {
    errors,
    assertClean(ignore: RegExp[] = []) {
      const real = errors.filter((e) => !ignore.some((r) => r.test(e)));
      expect(real, real.join("\n")).toEqual([]);
    },
  };
}

export async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Nome utente").fill(USER);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Accedi", exact: true }).click();
  await page.waitForURL("**/admin");
}

/** Open a course from the home page (the subjects): its page, with its lessons and labs. */
export async function openCourse(page: Page, name: string | RegExp) {
  await page.goto("/admin");
  await page.getByRole("link", { name }).first().click();
  await page.waitForURL(/\/admin\/courses\/\d+$/);
  await expect(page.getByTestId("course-overview")).toBeVisible();
}
