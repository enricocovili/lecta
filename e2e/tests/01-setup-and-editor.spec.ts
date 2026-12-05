import { expect, test } from "@playwright/test";
import { login, openCourse, PASSWORD, USER, watchConsole } from "./helpers";

// 404s for probing private URLs anonymously are expected in the console.
const EXPECTED = [/status of 404/];

test.describe.serial("workspace", () => {
  test("setup wizard creates the admin account", async ({ page }) => {
    const con = watchConsole(page);
    await page.goto("/");
    await page.waitForURL("**/setup");
    await page.getByLabel("Codice di configurazione").fill(process.env.SETUP_CODE!);
    await page.getByRole("button", { name: "Continua" }).click();
    await page.getByLabel("Nome utente amministratore").fill(USER);
    await page.getByLabel(/^Password/).fill(PASSWORD);
    await page.getByLabel("Ripeti la password").fill(PASSWORD);
    await page.getByRole("button", { name: "Crea account amministratore" }).click();
    await page.waitForURL("**/admin");
    await expect(page.getByRole("heading", { name: "Materie" })).toBeVisible();
    con.assertClean(EXPECTED);
  });

  test("anonymous visitors get 404 on private pages", async ({ browser }) => {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    for (const url of ["/admin", "/admin/courses", "/admin/courses/1", "/admin/settings", "/admin/courses/1/lessons/1"]) {
      const r = await page.goto(url);
      expect(r?.status(), url).toBe(404);
    }
    await ctx.close();
  });

  test("create a course: its page has the lessons and the labs, both still empty", async ({ page }) => {
    const con = watchConsole(page);
    await login(page);
    await page.goto("/admin/courses?new=1");
    await page.getByLabel("Nome").fill("Algebra Lineare");
    await page.getByRole("button", { name: "Crea materia" }).click();
    await page.waitForURL(/\/admin\/courses\/\d+$/);
    await expect(page.getByRole("heading", { name: "Algebra Lineare" })).toBeVisible();
    await expect(page.getByTestId("course-overview")).toBeVisible();
    await expect(page.getByText("Ancora nessuna lezione")).toBeVisible();
    await expect(page.getByText(/Ancora nessun laboratorio/)).toBeVisible();
    await expect(page.getByTestId("new-lesson")).toBeVisible();
    con.assertClean(EXPECTED);
  });

  test("the course opens from the home page", async ({ page }) => {
    const con = watchConsole(page);
    await login(page);
    await openCourse(page, /Algebra Lineare/);
    await expect(page.getByRole("heading", { name: "Algebra Lineare" })).toBeVisible();
    con.assertClean(EXPECTED);
  });

  test("there is no public site: «/» leads to the sign-in and the old public pages are 404", async ({ browser }) => {
    const anon = await browser.newContext();
    const pub = await anon.newPage();
    await pub.goto("/");
    await pub.waitForURL("**/login");
    for (const url of ["/search", "/courses/algebra-lineare"]) {
      const r = await pub.goto(url);
      expect(r?.status(), url).toBe(404);
    }
    await anon.close();
  });

  test("settings and jobs pages work", async ({ page }) => {
    const con = watchConsole(page);
    await login(page);
    await page.goto("/admin/settings#models");
    await expect(page.getByText("Assistente AI (chat con strumenti)").first()).toBeVisible();
    await expect(page.getByText(/serve un modello che li supporti/)).toBeVisible();
    await page.goto("/admin/settings#ai");
    await expect(page.getByLabel(/Passi massimi dell'assistente/)).toBeVisible();
    await page.goto("/admin/jobs");
    await expect(page.getByRole("heading", { name: "Attività" })).toBeVisible();
    con.assertClean(EXPECTED);
  });
});
