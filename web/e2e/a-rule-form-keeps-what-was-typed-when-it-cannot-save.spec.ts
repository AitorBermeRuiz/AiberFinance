import { expect, test } from "@playwright/test";

const AMOUNT_HINT = "Escribe el importe en euros, como 12,40, o déjalo vacío.";

test("an amount that is not one, or is zero, is told and sends nothing", async ({
  page,
}, testInfo) => {
  const text = `IMPORTE ${testInfo.project.name.toUpperCase()}`;
  let sent = 0;
  page.on("request", (asked) => {
    if (asked.method() === "POST" && asked.url().endsWith("/api/rules")) sent += 1;
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Reglas" }).click();
  await page.getByLabel("Texto del comercio").fill(text);
  await page.getByLabel("Categoría").selectOption("Ocio");

  for (const typed of ["doce", "0"]) {
    await page.getByLabel("Importe exacto").fill(typed);
    await page.getByRole("button", { name: "Crear regla" }).click();

    await expect(page.getByRole("status").filter({ hasText: AMOUNT_HINT })).toBeVisible();
    await expect(page.getByLabel("Importe exacto")).toHaveValue(typed);
    await expect(page.getByLabel("Texto del comercio")).toHaveValue(text);
  }
  expect(sent).toBe(0);
  await expect(
    page.getByRole("list", { name: "Reglas" }).getByRole("listitem").filter({ hasText: text }),
  ).toHaveCount(0);
});

test("a rule the service refuses is told in its sentence and stays typed", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: a text only this project's rule has.
  const text = `REPETIDA ${testInfo.project.name.toUpperCase()}`;
  const existing = await request.post("/api/rules", {
    data: { match_text: text, category: "Ocio" },
  });
  expect(existing.ok()).toBe(true);
  const { rule } = await existing.json();

  await page.goto("/");
  await page.getByRole("button", { name: "Reglas" }).click();
  await page.getByLabel("Texto del comercio").fill(text);
  await page.getByLabel("Categoría").selectOption("Hogar");
  await page.getByRole("button", { name: "Crear regla" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Ya hay una regla para «${text}» sin importe.` }),
  ).toBeVisible();
  await expect(page.getByLabel("Texto del comercio")).toHaveValue(text);
  await expect(page.getByLabel("Categoría")).toHaveValue("Hogar");

  expect((await request.delete(`/api/rules/${rule.id}`)).ok()).toBe(true);
});
