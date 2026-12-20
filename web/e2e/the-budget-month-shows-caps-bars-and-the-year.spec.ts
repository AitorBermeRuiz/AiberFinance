import { screenshot } from "./screenshot.ts";
import { hold } from "./service.ts";
import { expect, test } from "./test.ts";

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
    expected_cents: 0,
    expected_passes_cap: false,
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
          expected_cents: 0,
          total_with_expected_cents: 26_000,
          surplus_cents: 4_000,
          expected_overage_cents: null,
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
  // The over-cap figure is drawn in --danger (#ef9a92); one inside its cap is not.
  const amount = (name: string) =>
    page.getByRole("listitem").filter({ hasText: name }).locator(".amount");
  await expect(amount("Hogar")).toHaveCSS("color", "rgb(239, 154, 146)");
  await expect(amount("Ocio")).not.toHaveCSS("color", "rgb(239, 154, 146)");
  await page.screenshot({ path: screenshot(testInfo, "budget-bars"), fullPage: true });
});

test("a slow answer for an older month does not replace the month chosen last", async ({
  page,
}) => {
  const answer = (month: string) => ({
    month,
    categories: [],
    personal: {
      spent_cents: 0,
      budget_cents: 0,
      net_to_review_cents: 0,
      expected_cents: 0,
      total_with_expected_cents: 0,
      surplus_cents: null,
      expected_overage_cents: null,
      squared: true,
    },
  });
  const march = await hold(page, "**/api/budget?month=2026-03");
  await page.route("**/api/budget?month=2026-04", (route) =>
    route.fulfill({ json: answer("2026-04") }),
  );
  await openBudget(page);

  await page.getByLabel("Mes").fill("2026-03");
  await page.getByLabel("Mes").fill("2026-04");

  await expect(page.getByText("Gastado en abril de 2026")).toBeVisible();
  // March's answer is let through only now, so it always arrives after April's.
  const marchArrived = page.waitForResponse("**/api/budget?month=2026-03");
  march.release();
  await (await marchArrived).finished();
  // Two frames: the page has handled the late answer and painted whatever it would paint.
  await page.evaluate(
    () => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))),
  );
  await expect(page.getByText("Gastado en marzo de 2026")).toHaveCount(0);
  await expect(page.getByText("Gastado en abril de 2026")).toBeVisible();
  await expect(page.getByLabel("Mes")).toHaveValue("2026-04");
});

test("what is still expected shows dotted after spent and the surplus follows it", async ({
  page,
}, testInfo) => {
  const transport = {
    category: "Transporte",
    spent_cents: 15_632,
    description: "Una categoría de ejemplo.",
    cap_cents: 41_200,
    net_to_review_cents: 0,
    expected_cents: 31_826,
    expected_passes_cap: false,
    pending_count: 0,
    year_to_date_spent_cents: 15_632,
    year_to_date_cap_cents: 41_200,
  };
  const answer = (personal: Record<string, number | boolean | null>) => ({
    month: "2026-03",
    categories: [transport],
    personal: { net_to_review_cents: 0, squared: true, ...personal },
  });
  await page.route("/api/budget", (route) =>
    route.fulfill({
      json: answer({
        spent_cents: 90_215,
        budget_cents: 114_000,
        expected_cents: 17_540,
        total_with_expected_cents: 107_755,
        surplus_cents: 6_245,
        expected_overage_cents: null,
      }),
    }),
  );
  await openBudget(page);

  const row = page.getByRole("listitem").filter({ hasText: "Transporte" });
  await expect(row).toContainText("156,32");
  await expect(row).toContainText("318,26");
  await expect(row.getByTestId("expected-stretch")).toBeVisible();
  await expect(page.getByLabel("Transporte: Dentro del tope")).toBeVisible();
  const personal = page.getByRole("region", { name: "Personal" });
  await expect(personal).toContainText("Excedente");
  await expect(personal).toContainText("62,45");
  await expect(personal).not.toContainText("te pasas");
  await page.screenshot({ path: screenshot(testInfo, "budget-expected"), fullPage: true });
});

test("when expected passes the budget there is no surplus and the block says by how much", async ({
  page,
}, testInfo) => {
  await page.route("/api/budget", (route) =>
    route.fulfill({
      json: {
        month: "2026-03",
        categories: [],
        personal: {
          spent_cents: 90_215,
          budget_cents: 100_000,
          expected_cents: 17_540,
          total_with_expected_cents: 107_755,
          surplus_cents: null,
          expected_overage_cents: 7_755,
          net_to_review_cents: 0,
          squared: true,
        },
      },
    }),
  );
  await openBudget(page);

  const personal = page.getByRole("region", { name: "Personal" });
  await expect(personal).toContainText("Si llega lo esperado, te pasas 77,55");
  await expect(personal).not.toContainText("Excedente");
  await page.screenshot({ path: screenshot(testInfo, "budget-over"), fullPage: true });
});

test("expected payments past a cap say so, a category with no cap shows them too, and spent alone over the budget is no overage", async ({
  page,
}, testInfo) => {
  const category = (name: string, fields: Record<string, number | boolean | null>) => ({
    category: name,
    spent_cents: 4_000,
    description: "Una categoría de ejemplo.",
    cap_cents: 10_000,
    net_to_review_cents: 0,
    expected_cents: 0,
    expected_passes_cap: false,
    pending_count: 0,
    year_to_date_spent_cents: 4_000,
    year_to_date_cap_cents: 10_000,
    ...fields,
  });
  await page.route("/api/budget", (route) =>
    route.fulfill({
      json: {
        month: "2026-03",
        categories: [
          category("Ocio", { expected_cents: 30_000, expected_passes_cap: true }),
          category("Ropa", { cap_cents: null, expected_cents: 2_500 }),
        ],
        personal: {
          spent_cents: 120_000,
          budget_cents: 100_000,
          net_to_review_cents: 0,
          expected_cents: 0,
          total_with_expected_cents: 120_000,
          surplus_cents: null,
          expected_overage_cents: null,
          squared: true,
        },
      },
    }),
  );
  await openBudget(page);

  await expect(
    page.getByLabel(/Ocio: Dentro del tope, con lo esperado por encima del tope/),
  ).toBeVisible();
  await expect(page.getByLabel("Ropa: sin tope, 25,00")).toBeVisible();
  await expect(page.getByRole("region", { name: "Personal" })).not.toContainText("te pasas");
  await page.screenshot({ path: screenshot(testInfo, "budget-expected-past-cap"), fullPage: true });
});
