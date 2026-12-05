import { expect, test } from "@playwright/test";
import { login, watchConsole } from "./helpers";

test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

test("pages fit a phone screen and never load anything from another origin", async ({ page, baseURL }) => {
  const con = watchConsole(page);
  const foreign: string[] = [];
  page.on("request", (req) => {
    const u = new URL(req.url());
    if (!["http:", "https:", "ws:", "wss:"].includes(u.protocol)) return; // data:, blob:
    if (u.origin !== new URL(baseURL!).origin) foreign.push(req.url());
  });
  await login(page);
  await page.goto("/admin");
  const courseHref = await page.locator("a.card-link").first().getAttribute("href");
  const pages = ["/admin", "/admin/jobs", "/admin/search?q=sistema", "/admin/settings", "/admin/settings#ai"];
  for (const p of pages) {
    await page.goto(p);
    await page.waitForLoadState("networkidle");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow, `horizontal overflow on ${p}`).toBeLessThanOrEqual(2);
  }

  // The course page fits too.
  await page.goto(courseHref!);
  await expect(page.getByTestId("course-overview")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, "horizontal overflow on the course page").toBeLessThanOrEqual(2);
  expect(foreign, foreign.join("\n")).toEqual([]);
  con.assertClean([/status of 404/]);
});
