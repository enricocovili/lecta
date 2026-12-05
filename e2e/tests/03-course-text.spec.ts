import { expect, test } from "@playwright/test";
import { login, watchConsole } from "./helpers";

// The course the assistant's tests (05) work on: a chapter with a definition, written through the API.
const CHAPTER = String.raw`\section{Sistemi LTI}
Un sistema è lineare e tempo-invariante quando sovrapposizione e traslazione nel tempo valgono insieme.

\begin{definition}[Risposta all'impulso]
La risposta all'impulso $h(t)$ è l'uscita del sistema quando l'ingresso è $\delta(t)$.
\end{definition}

L'uscita è la convoluzione dell'ingresso con $h(t)$: $y(t) = (x * h)(t)$.
`;

test("a course with a chapter, typeset in the draft", async ({ page }) => {
  test.setTimeout(180_000);
  const con = watchConsole(page);
  await login(page);
  await page.goto("/admin/courses?new=1");
  await page.getByLabel("Nome").fill("Teoria dei Segnali");
  await page.getByRole("button", { name: "Crea materia" }).click();
  await page.waitForURL(/\/admin\/courses\/\d+(\/testo)?$/);
  const courseId = Number(/\/admin\/courses\/(\d+)/.exec(page.url())![1]);

  const status = await page.evaluate(
    async ({ courseId, text }) => {
      const csrf = async () => {
        const m = document.cookie.match(/(?:^|; )lecta_csrf=([^;]*)/);
        if (m) return decodeURIComponent(m[1]);
        await fetch("/api/auth/csrf");
        return decodeURIComponent(document.cookie.match(/(?:^|; )lecta_csrf=([^;]*)/)![1]);
      };
      const send = async (url: string, method: string, body: unknown) =>
        fetch(url, { method, headers: { "content-type": "application/json", "x-csrf-token": await csrf() }, body: JSON.stringify(body) });
      const ch = await (await send(`/api/courses/${courseId}/chapters`, "POST", { title: "Sistemi LTI" })).json();
      return (await send(`/api/courses/${courseId}/files/content`, "PUT", { path: ch.path, content: text })).status;
    },
    { courseId, text: CHAPTER },
  );
  expect(status).toBe(200);

  await page.goto(`/admin/courses/${courseId}/testo`);
  const doc = page.getByTestId("doc-preview");
  await expect(doc.locator(".doc-block img").first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("navigation", { name: "Struttura del documento" }).locator(".rail-ch").first()).toBeVisible();
  await expect(page.getByTestId("ai-composer")).toBeVisible();
  con.assertClean([/status of 404/]);
});
