import { writeFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { screenshot } from "../e2e/screenshot.ts";
import { layoutProblems } from "./layout.ts";

// Eyes rather than a test of features: each screen as the owner opens it, anything the browser
// reported on the way, what its layout breaks of DESIGN.md's limits, and the screen's roles and
// names as text beside its screenshot, to write flows from. Each button is named like its
// screen's heading.
const screens = [
  "Resumen",
  "Resumen anual",
  "Bandeja",
  "Movimientos",
  "Presupuesto",
  "Piso",
  "Cuadre",
  "Subir extracto",
  "Apuntar un movimiento",
  // Ajustes opens on its tab Categorías; the rest are its other tabs.
  "Ajustes",
  "Recurrentes",
  "Reglas",
  "Cuentas y tarjetas",
  "Recordatorios",
];
const settingsTabs = ["Recurrentes", "Reglas", "Cuentas y tarjetas", "Recordatorios"];

test("every screen shows without a browser error, a failed request or a broken layout", async ({
  page,
}, testInfo) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => problems.push(`page: ${error.message}`));
  page.on("requestfailed", (request) =>
    problems.push(`failed: ${request.method()} ${request.url()} ${request.failure()?.errorText}`),
  );
  page.on("response", (response) => {
    if (response.status() >= 400)
      problems.push(`${response.status()}: ${response.request().method()} ${response.url()}`);
  });

  await page.goto("/");
  for (const name of screens) {
    const tab = settingsTabs.includes(name);
    // As a wide window goes there, where every screen is in the side navigation, whatever the
    // phone's holds.
    const own = page.viewportSize();
    await page.setViewportSize({ width: 1440, height: 900 });
    await (tab
      ? page.getByRole("group", { name: "Ajustes" })
      : page.getByRole("navigation", { name: "Pantallas" })
    )
      // Not by substring, which would take «Resumen anual» for «Resumen»; «Bandeja» may carry its count.
      .getByRole("button", { name: new RegExp(`^${name}( \\d+)?$`) })
      .click();
    if (own) await page.setViewportSize(own);
    await expect(
      page.getByRole("heading", { level: 1, name: name === "Ajustes" ? "Categorías" : name }),
    ).toBeVisible();
    await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
    // A block that reads on its own, such as the net worth, arrives after its screen.
    await page.waitForLoadState("networkidle");
    const slug = name.toLowerCase().replaceAll(" ", "-");
    const path = screenshot(testInfo, `verify-${slug}`);
    await page.screenshot({ path, fullPage: true });
    await writeFile(
      path.replace(/\.png$/, ".aria.yml"),
      await page.getByRole("main").ariaSnapshot(),
    );
    // After the screenshot, as it opens the folds.
    for (const problem of await layoutProblems(page)) problems.push(`${name}: ${problem}`);
  }

  expect(problems).toEqual([]);
});
