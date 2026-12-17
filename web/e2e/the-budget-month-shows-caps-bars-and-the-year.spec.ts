import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

async function openBudget(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Presupuesto" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Presupuesto" })).toBeVisible();
}

test("the Budget shows the demo's caps and an opened category tells its description and its year", async ({
  page,
}, testInfo) => {
  await openBudget(page);

  const personal = page.getByRole("region", { name: "Personal" });
  await expect(personal).toContainText("Presupuesto");
  await expect(personal).toContainText("Neto por revisar");
  // The demo's Ocio cap changed a year ago: this month shows the new one.
  const ocio = page.getByRole("listitem").filter({ hasText: "Ocio" });
  await expect(ocio).toContainText("241,75");
  await ocio.getByText("Ocio").click();
  await expect(ocio).toContainText("Restaurantes, bares, cine, viajes y deporte.");
  await expect(ocio).toContainText(/En el año: .* de .*/);
  await page.screenshot({ path: screenshot(testInfo, "budget-opened"), fullPage: true });
});

test("a bar reads normal, warning or over, and a month not squared says why", async ({
  page,
}, testInfo) => {
  // A made-up month: Ocio at 79 % of its cap, Ropa at 80 % and Hogar at 101 %.
  const category = (name: string, spent: number) => ({
    category: name,
    spent_cents: spent,
    description: "Una categoría de ejemplo.",
    cap_cents: 10_000,
    net_to_review_cents: 0,
    pending_count: 0,
    year_to_date_spent_cents: spent,
    year_to_date_cap_cents: 10_000,
  });
  await page.route("/api/budget", (route) =>
    route.fulfill({
      json: {
        month: "2026-03",
        categories: [category("Ocio", 7_900), category("Ropa", 8_000), category("Hogar", 10_100)],
        personal: {
          spent_cents: 26_000,
          budget_cents: 30_000,
          net_to_review_cents: 4_783,
          squared: false,
        },
      },
    }),
  );
  await openBudget(page);

  await expect(page.getByRole("region", { name: "Personal" })).toContainText(
    "Sin cuadrar: faltan extractos",
  );
  await expect(page.getByLabel("Ocio: Dentro del tope")).toBeVisible();
  await expect(page.getByLabel("Ropa: Cerca del tope")).toBeVisible();
  await expect(page.getByLabel("Hogar: Por encima del tope")).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "budget-bars"), fullPage: true });
});

test("a slow answer for an older month does not replace the month chosen last", async ({
  page,
}) => {
  const answer = (month: string) => ({
    month,
    categories: [],
    personal: { spent_cents: 0, budget_cents: 0, net_to_review_cents: 0, squared: true },
  });
  await page.route("**/api/budget?month=2026-03", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 800));
    await route.fulfill({ json: answer("2026-03") });
  });
  await page.route("**/api/budget?month=2026-04", (route) =>
    route.fulfill({ json: answer("2026-04") }),
  );
  await openBudget(page);

  await page.getByLabel("Mes").fill("2026-03");
  await page.getByLabel("Mes").fill("2026-04");

  await expect(page.getByText("Gastado en abril de 2026")).toBeVisible();
  await page.waitForTimeout(1200);
  await expect(page.getByText("Gastado en abril de 2026")).toBeVisible();
  await expect(page.getByLabel("Mes")).toHaveValue("2026-04");
});
