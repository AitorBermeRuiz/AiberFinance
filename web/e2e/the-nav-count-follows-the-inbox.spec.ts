import { capturePurchase, hold, openInbox, openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("the count beside Bandeja is read again on the way back, after a notice arrived on another screen", async ({
  page,
  request,
}) => {
  await openInbox(page);
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const pending = page.getByRole("status").first();
  // The demo store's eight pending purchases.
  await expect(pending).toHaveText("8 por revisar");
  await expect(nav.getByRole("button", { name: "Bandeja" })).toHaveText("Bandeja8");
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await capturePurchase(request, "KIOSCO CONTADOR", "4,29");

  await nav.getByRole("button", { name: "Bandeja" }).click();

  await expect(pending).toHaveText("9 por revisar");
  await expect(nav.getByRole("button", { name: "Bandeja" })).toHaveText("Bandeja9");
});

test("the count beside Bandeja and the one in it are one read, so they never disagree, and the Resumen's follows", async ({
  page,
  request,
}) => {
  await openInbox(page);
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const beside = nav.getByRole("button", { name: "Bandeja" });
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await capturePurchase(request, "KIOSCO UNICO", "3,17");
  const inbox = await hold(page, "**/api/inbox");

  await beside.click();

  // The answer with the new notice has not arrived: neither place knows of it yet.
  await expect(pending).toHaveText("8 por revisar");
  await expect(beside).toHaveText("Bandeja8");
  expect(inbox.asked).toBe(1);
  // Nor is anything sent from rows that may be out of date.
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await expect(confirm).toBeDisabled();
  inbox.release();
  await expect(pending).toHaveText("9 por revisar");
  await expect(confirm).toBeEnabled();
  await expect(beside).toHaveText("Bandeja9");

  await nav.getByRole("button", { name: "Resumen", exact: true }).click();
  await expect(page.getByRole("button", { name: "Revisar 9 gastos pendientes" })).toBeVisible();
  await expect(beside).toHaveText("Bandeja9");
});

test("a read that fails is said in the Bandeja, and leaves its rows and what was typed", async ({
  page,
}) => {
  await openInbox(page);
  await page.getByRole("button", { name: "Cambiar categoría" }).first().click();
  await page.getByLabel("Nota").fill("Regalo de Ana");
  await page.route("**/api/inbox", (route) => route.fulfill({ status: 500, body: "{}" }));

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();

  await expect(page.getByRole("status").first()).toHaveText("No se ha podido leer la Bandeja.");
  await expect(page.getByLabel("Nota")).toHaveValue("Regalo de Ana");
  // What is shown may be out of date: nothing is sent from it, and its number is not repeated.
  const save = page.getByRole("button", { name: "Guardar y confirmar" });
  await expect(save).toBeDisabled();
  const beside = page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" });
  await expect(beside).toHaveText("Bandeja");

  await page.unroute("**/api/inbox");
  await beside.click();

  await expect(beside).toHaveText("Bandeja8");
  await expect(save).toBeEnabled();
  await expect(page.getByLabel("Nota")).toHaveValue("Regalo de Ana");
});

test("the Bandeja reads again when the connection comes back while a change ends", async ({
  page,
}) => {
  await openInbox(page);
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  let down = true;
  // Every read, as one that answers says that the connection is there.
  await page.route("**/api/**", (route) =>
    down && route.request().method() === "GET" ? route.abort() : route.continue(),
  );
  // Out of reach until the inbox has said so; only then do the changes answer.
  await page.route("**/api/changes", async (route) => {
    await expect(pending).toHaveText("No se ha podido leer la Bandeja.");
    down = false;
    await route.continue();
  });

  await page.getByRole("button", { name: "Confirmar" }).first().click();

  await expect(pending).toHaveText("7 por revisar");
});

test("the Bandeja reads its own change once, so no later read can fail and hold its buttons", async ({
  page,
}) => {
  await openInbox(page);
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  // Every read asked after the first one that knows of the change fails.
  let known = false;
  await page.route("**/api/inbox", async (route) => {
    if (known) return route.fulfill({ status: 500, body: "{}" });
    const response = await route.fetch();
    if ((await response.json()).count === 7) known = true;
    await route.fulfill({ response });
  });
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  // What the app reads as the change ends goes with this other read.
  const ended = page.waitForResponse("**/api/categories");
  await confirm.click();

  await expect(pending).toHaveText("7 por revisar");
  await ended;
  await page.waitForLoadState("networkidle");
  await expect(pending).toHaveText("7 por revisar");
  await expect(confirm).toBeEnabled();
});

test("when the connection comes back, the Bandeja sends nothing until it is read again", async ({
  page,
}) => {
  await openInbox(page);
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await expect(confirm).toBeEnabled();
  await page.route("**/api/**", (route) => route.abort());
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();
  await expect(page.getByText("Sin conexión")).toBeVisible();

  const inbox = await hold(page, "**/api/inbox");
  const others = page.waitForResponse("**/api/changes");
  await page.unroute("**/api/**");
  await others;
  await expect(page.getByText("Sin conexión")).toHaveCount(0);
  await expect.poll(() => inbox.asked).toBeGreaterThan(0);
  await expect(confirm).toBeDisabled();

  inbox.release();
  await expect(confirm).toBeEnabled();
});

test("a Bandeja that could not be read is tried again by itself", async ({ page }) => {
  await openInbox(page);
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  await page.route("**/api/inbox", (route) => route.fulfill({ status: 500, body: "{}" }));
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();
  await expect(pending).toHaveText("No se ha podido leer la Bandeja.");

  // The first retry fails too.
  const retried = page.waitForResponse("**/api/inbox");
  await page.clock.fastForward("00:06");
  await retried;
  await page.unroute("**/api/inbox");

  await expect(async () => {
    await page.clock.fastForward("00:06");
    await expect(pending).toHaveText("8 por revisar", { timeout: 1000 });
  }).toPass();
  await expect(page.getByRole("button", { name: "Confirmar" }).first()).toBeEnabled();
});

test("when the connection comes back and the Bandeja fails, its rows stay but send nothing", async ({
  page,
}) => {
  await openInbox(page);
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await expect(confirm).toBeEnabled();
  await page.route("**/api/**", (route) => route.abort());
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Presupuesto" })
    .click();
  await expect(page.getByText("Sin conexión")).toBeVisible();
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();

  await page.route("**/api/inbox", (route) => route.fulfill({ status: 500, body: "{}" }));
  await page.unroute("**/api/**");

  await expect(page.getByText("Sin conexión")).toHaveCount(0);
  await expect(page.getByRole("status").first()).toHaveText("No se ha podido leer la Bandeja.");
  await expect(confirm).toBeDisabled();
});

test("when the connection comes back, a slow Bandeja holds only its own rows", async ({ page }) => {
  await openInbox(page);
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await expect(confirm).toBeEnabled();
  await page.route("**/api/**", (route) => route.abort());
  await openSettings(page, "Reglas");
  await expect(page.getByText("Sin conexión")).toBeVisible();

  const inbox = await hold(page, "**/api/inbox");
  await page.unroute("**/api/**");
  await expect(page.getByText("Sin conexión")).toHaveCount(0);
  await expect.poll(() => inbox.asked).toBeGreaterThan(0);
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeEnabled();
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();
  await expect(confirm).toBeDisabled();
  await expect(confirm).toHaveCSS("opacity", "0.45");

  inbox.release();
  await expect(confirm).toBeEnabled();
  await expect(confirm).toHaveCSS("opacity", "1");
});

test("moving between screens does not make a change of the Bandeja end later", async ({ page }) => {
  await openInbox(page);
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await expect(confirm).toBeEnabled();
  await page.route("**/api/movements/*/confirm", (route) =>
    route.fulfill({ status: 409, json: { detail: "Ya estaba confirmado." } }),
  );
  const inbox = await hold(page, "**/api/inbox");
  await confirm.click();
  await expect(page.getByText("Ya estaba confirmado.")).toBeVisible();
  await expect.poll(() => inbox.asked).toBeGreaterThan(0);
  const asked = inbox.asked;
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  expect(inbox.asked).toBe(asked);

  inbox.release();
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeEnabled();
});
