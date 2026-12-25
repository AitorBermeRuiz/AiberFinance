import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

test("the capital, the deposit and the loan balance are written by hand and undone", async ({
  page,
}, testInfo) => {
  const [capital, deposit] = ["23.418,00", "1.270,00"];
  const [firstDay, secondDay] = ["2026-03-01", "2026-09-01"];
  const since = "01/03/2026";

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Piso" })).toBeVisible();
  const figures = page.getByRole("region", { name: "Lo que escribes tú" });
  const undo = page.getByRole("button", { name: "Deshacer el último cambio" });

  // The capital and the deposit: written, shown, and put back by undo.
  for (const [button, form, label, amount] of [
    [/^(Apuntar|Cambiar) lo puesto$/, "Lo puesto", "Lo puesto", capital],
    [/^(Apuntar|Cambiar) la fianza$/, "Fianza guardada", "Fianza guardada", deposit],
  ] as const) {
    const row = figures.getByRole("listitem").filter({ hasText: label });
    const before = await row.textContent();
    await figures.getByRole("button", { name: button }).click();
    const entry = page.getByRole("form", { name: form });
    await entry.getByLabel(label).fill(amount);
    await entry.getByRole("button", { name: "Guardar" }).click();
    await expect(row).toContainText(amount);
    await page.screenshot({
      path: screenshot(testInfo, `piso-${label === "Lo puesto" ? "capital" : "deposit"}`),
      fullPage: true,
    });
    await undo.click();
    await expect(row).toHaveText(before ?? "");
  }

  // The loan balance: two dated entries say how much was paid back between them.
  async function writeBalance(day: string, amount: string) {
    await figures
      .getByRole("button", { name: /^(Apuntar|Cambiar) la deuda del préstamo$/ })
      .click();
    const entry = page.getByRole("form", { name: "Deuda del préstamo" });
    await entry.getByLabel("Fecha del apunte").fill(day);
    await entry.getByLabel("Deuda del préstamo").fill(amount);
    const written = page.waitForResponse(
      (answer) => answer.url().includes("/loan-balances/") && answer.request().method() === "PUT",
    );
    await entry.getByRole("button", { name: "Guardar" }).click();
    return ((await (await written).json()) as { change_id: number }).change_id;
  }
  const first = await writeBalance(firstDay, "61.204,33");
  await writeBalance(secondDay, "59.877,91");
  await expect(figures).toContainText(`Has devuelto 1.326,42 € desde ${since}`);
  await page.screenshot({ path: screenshot(testInfo, "piso-loan-balance"), fullPage: true });
  await undo.click();
  await expect(figures).not.toContainText("Has devuelto");
  // The first entry has no undo button now: it is undone through the service.
  const undone = await page.request.post(`/api/changes/${first}/undo`);
  expect(undone.ok()).toBe(true);
});

test("Guardar is dimmed while a figure is the one already written", async ({ page }, testInfo) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  const figures = page.getByRole("region", { name: "Lo que escribes tú" });
  const save = page.getByRole("button", { name: "Guardar" });

  // The capital: once written, it opens dimmed and wakes with another amount only.
  await figures.getByRole("button", { name: "Apuntar lo puesto" }).click();
  const capital = page.getByRole("form", { name: "Lo puesto" }).getByLabel("Lo puesto");
  await capital.fill("23.418,00");
  await save.click();
  await figures.getByRole("button", { name: "Cambiar lo puesto" }).click();
  await expect(save).toBeDisabled();
  await expect(save).toHaveCSS("opacity", "0.45");
  await expect(save).toHaveAttribute("title", "Ya está apuntado así.");
  await page.screenshot({ path: screenshot(testInfo, "piso-capital-unchanged"), fullPage: true });
  await capital.fill("23.418,01");
  await expect(save).toBeEnabled();
  await capital.fill("23418");
  await expect(save).toBeDisabled();

  // The loan balance: the same amount is a new entry on any other day.
  const openLoan = figures.getByRole("button", { name: "Apuntar la deuda del préstamo" });
  await openLoan.click();
  const loan = page.getByRole("form", { name: "Deuda del préstamo" });
  await loan.getByLabel("Fecha del apunte").fill("2026-03-01");
  await loan.getByLabel("Deuda del préstamo").fill("61.204,33");
  await save.click();
  await expect(loan).toHaveCount(0);
  await openLoan.click();
  await loan.getByLabel("Fecha del apunte").fill("2026-03-01");
  await expect(save).toBeDisabled();
  await loan.getByLabel("Fecha del apunte").fill("2026-03-02");
  await expect(save).toBeEnabled();
});
