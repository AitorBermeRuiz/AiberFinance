import { openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

const tabs = [
  "Categorías",
  "Recurrentes",
  "Reglas",
  "Cuentas y tarjetas",
  "Recordatorios",
] as const;

test("Ajustes opens each screen used now and then in a tab, and keeps the last one", async ({
  page,
}) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  for (const name of tabs) {
    await expect(nav.getByRole("button", { name, exact: true })).toHaveCount(0);
  }

  const group = page.getByRole("group", { name: "Ajustes" });
  for (const name of tabs) {
    await openSettings(page, name);
    await expect(nav.getByRole("button", { name: "Ajustes" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    // Every tab stays in its place; only the chosen one is pressed.
    for (const other of tabs) {
      await expect(group.getByRole("button", { name: other, exact: true })).toHaveAttribute(
        "aria-pressed",
        String(other === name),
      );
    }
  }

  await nav.getByRole("button", { name: "Movimientos" }).click();
  await nav.getByRole("button", { name: "Ajustes" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Recordatorios" })).toBeVisible();
});
