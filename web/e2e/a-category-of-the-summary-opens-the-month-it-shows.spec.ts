import { expect, test } from "./test.ts";

test("a Resumen left open past the end of its month leads to that month's movements", async ({
  page,
}) => {
  await page.goto("/");
  const leisure = page
    .getByRole("region", { name: "Gasto por categoría" })
    .getByRole("group")
    .filter({ hasText: "Ocio" });
  await leisure.getByText("Ocio", { exact: true }).click();

  await page.clock.setSystemTime(new Date("2027-01-01T00:05:00+01:00"));
  await leisure.getByRole("button", { name: "Ver sus movimientos" }).click();
  await expect(page.getByLabel("Categoría")).toHaveValue("Ocio");
  await expect(page.getByLabel("Mes")).toHaveValue("2026-12");
});
