import { screenshot } from "./screenshot.ts";
import { hold, openbankAccountFile, statementDay } from "./service.ts";
import { expect, test } from "./test.ts";

// The demo's AI never fails: the steps are the ones the service gives when it does.
test("the bar never counts as answered what the AI did not answer", async ({ page }, testInfo) => {
  const none = { total: 0, asked: 0, failed: 0 };
  const steps = {
    file_name: "cobros.xls",
    step: "classifying",
    outcome: null,
    detail: null,
    template: "Openbank, cuenta",
    asked_columns: false,
    columns: null,
    lines_read: 20,
    lines_new: 20,
    expenses: none,
    payments: { total: 20, asked: 16, failed: 4 },
    lines_joined: null,
    movements_created: null,
  };
  await page.route("**/api/statements/under-way", (route) =>
    route.fulfill({ json: { files: [steps] } }),
  );
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  const upload = await hold(page, "**/api/statements", "POST");
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "cobros.xls",
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile([
      `COMPRA EN TIENDA COBROS, CON LA TARJETA : 0000000000000000 EL ${statementDay
        .split("/")
        .reverse()
        .join("-")}`,
      "-8,17",
    ]),
  });

  const panel = page.getByRole("list", { name: "Subiendo ahora" });
  await expect(panel).toContainText("Cobros con la IA: 12 de 20");
  await expect(panel).toContainText("4 sin respuesta: se deciden sin la IA");
  await page.screenshot({ path: screenshot(testInfo, "upload-unanswered"), fullPage: true });
  upload.release();
  await expect(page.getByRole("heading", { name: "1 extracto subido" })).toBeVisible();
});
