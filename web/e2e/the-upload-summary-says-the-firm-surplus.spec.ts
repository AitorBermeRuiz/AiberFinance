import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

test("an upload that settles a month says its surplus beside what the reminder said", async ({
  page,
}, testInfo) => {
  // The service's own tests settle a month; here, what it then answers.
  const firm_surpluses = [
    { month: "2026-10", surplus_cents: 0, reminded_cents: 4310 },
    { month: "2026-11", surplus_cents: 119365, reminded_cents: 122100 },
  ];
  const none = { total: 0, asked: 0, failed: 0 };
  const steps = {
    file_name: "noviembre.xls",
    step: "saving",
    outcome: "imported",
    detail: null,
    template: "Openbank",
    asked_columns: false,
    columns: null,
    lines_read: 1,
    lines_new: 1,
    expenses: none,
    payments: none,
    lines_joined: 1,
    movements_created: 0,
  };
  await page.route("**/api/statements", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const imported = {
      file_name: "noviembre.xls",
      outcome: "imported",
      change_id: 1,
      summary: "Subido noviembre.xls a Openbank: 1 línea leída, 1 juntada y 0 movimientos nuevos.",
      lines_read: 1,
      lines_already_uploaded: 0,
      lines_joined: 1,
      movements_created: [],
      lines_corrected: 0,
      categories_changed: [],
      warning: null,
      recurring_missed: [],
      recurring_changed: [],
      repeat_suggestions: [],
      firm_surpluses,
      steps,
    };
    await route.fulfill({ json: { files: [imported] } });
  });
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "noviembre.xls",
    mimeType: "application/vnd.ms-excel",
    buffer: Buffer.from("made up"),
  });

  const answered = page.getByRole("list", { name: "Subidos ahora" });
  await expect(answered).toContainText(
    "Al final no hay excedente en octubre. El recordatorio dijo 43,10 €.",
  );
  await expect(answered).toContainText(
    "Excedente firme de noviembre: 1.193,65 €. El recordatorio dijo 1.221,00 €.",
  );
  await page.screenshot({ path: screenshot(testInfo, "upload-firm-surplus"), fullPage: true });
});
