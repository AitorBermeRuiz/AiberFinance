import type { Page } from "@playwright/test";
import { COPY_HEADER, NO_COPY_HEADER } from "../src/offline/copy.ts";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test.use({ serviceWorkers: "allow" });

const notice = (page: Page) => page.getByRole("status").filter({ hasText: "Sin conexión" });

/** Cuts the connection and waits until the app shows it. Playwright cuts the page first and its
 * worker a moment later: an answer in between makes the app see the connection come back. To call
 * before any `context.route`: with one, Playwright does not cut the worker. */
async function loseConnection(page: Page) {
  await page.context().setOffline(true);
  await expect
    .poll(() =>
      page.evaluate(
        (header) =>
          window.fetch("/api/accounts", { headers: { [header]: "1" } }).then(
            () => "reached",
            () => "cut",
          ),
        NO_COPY_HEADER,
      ),
    )
    .toBe("cut");
  await expect(notice(page)).toBeVisible();
}

/** Opens the app once with a connection and waits until its service worker is installed. */
async function install(page: Page) {
  await page.goto("/");
  await page.evaluate(async () => {
    const { active } = await navigator.serviceWorker.ready;
    if (active?.state === "activated") return;
    await new Promise<void>((resolve) =>
      active?.addEventListener("statechange", () => active.state === "activated" && resolve()),
    );
  });
}

test("the app can be installed, with its name and icon", async ({ page }) => {
  await install(page);
  const browser = await page.context().newCDPSession(page);
  // Playwright's private contexts cannot install anything: the one reason that is not the app's.
  const { installabilityErrors } = await browser.send("Page.getInstallabilityErrors");
  expect(installabilityErrors.map((e) => e.errorId).filter((e) => e !== "in-incognito")).toEqual(
    [],
  );
  const { data } = await browser.send("Page.getAppManifest");
  expect(JSON.parse(data ?? "")).toMatchObject({ name: "AiberFinance", display: "standalone" });
  // The iPhone takes its icon from the page.
  const icon = await page.locator('link[rel="apple-touch-icon"]').getAttribute("href");
  const answer = await page.request.get(icon ?? "");
  expect(answer.headers()["content-type"]).toBe("image/png");
});

test("opened once, every screen opens offline with its data and says so", async ({
  page,
  context,
}, testInfo) => {
  test.slow(); // Thirteen screens in one go.
  await install(page);
  await context.setOffline(true);
  await page.reload();

  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const tabs = page.getByRole("group", { name: "Ajustes" });
  const shows = async (name: string) => {
    await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
    await expect(page.getByText("Leyendo")).toHaveCount(0);
    await expect(notice(page)).toBeVisible();
    // The sentence of every read that fails.
    await expect(page.getByText(/^No se (ha|han) podido/), name).toHaveCount(0);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const slug = name.toLowerCase().replace(/\d+$/, "").replaceAll(" ", "-");
    await page.screenshot({ path: screenshot(testInfo, `offline-${slug}`) });
  };
  // Whatever screens there are, so a new one is held to this too.
  await expect(nav.getByRole("button")).not.toHaveCount(0);
  for (const button of await nav.getByRole("button").all()) {
    await button.click();
    await shows(
      (await button.getAttribute("aria-label")) ?? ((await button.textContent()) ?? "").trim(),
    );
  }
  for (const tab of await tabs.getByRole("button").all()) {
    await tab.click();
    await shows((await tab.textContent()) ?? "");
  }
  // The flat's other view is one tap away.
  await nav.getByRole("button", { name: "Piso" }).click();
  await page.getByRole("button", { name: "Año" }).click();
  await shows("Piso año");
  // So is the Cuadre of the month the Summary shows.
  await nav.getByRole("button", { name: "Resumen", exact: true }).click();
  await page
    .getByRole("region", { name: "En el banco" })
    .getByRole("button", { name: /^(Sin cuadrar|Cuadrado)/ })
    .click();
  await shows("Cuadre del mes");

  // And in the next month, Movimientos opens on it.
  await page.clock.setSystemTime(new Date("2027-01-02T10:00:00+01:00"));
  await nav.getByRole("button", { name: "Movimientos" }).click();
  await expect(page.getByLabel("Mes")).toHaveValue("2027-01");
  await shows("Movimientos en enero");
});

test("offline, what writes is dimmed in its place, says why and sends nothing", async ({
  page,
  context,
  request,
}, testInfo) => {
  const merchant = "SIN RED";
  await capturePurchase(request, merchant, "6,15");
  await install(page);
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  const confirm = row.getByRole("button", { name: "Confirmar" });
  await expect(confirm).toBeEnabled();
  const place = await confirm.boundingBox();
  const changes: string[] = [];
  context.on("request", (sent) => {
    if (sent.method() !== "GET") changes.push(sent.url());
  });

  await loseConnection(page);
  await expect(confirm).toBeDisabled();
  await expect(confirm).toHaveCSS("opacity", "0.45");
  await expect(confirm).toHaveAccessibleDescription(/Para cambiar algo hace falta conexión/);
  expect(await confirm.boundingBox()).toEqual(place);
  await confirm.scrollIntoViewIfNeeded();
  await page.screenshot({ path: screenshot(testInfo, "offline-dimmed") });

  await openSettings(page, "Recurrentes");
  for (const stop of await page.getByRole("button", { name: /^Ya no lo pago/ }).all()) {
    await expect(stop).toBeDisabled();
    await expect(stop).toHaveAccessibleDescription(/hace falta conexión/);
  }

  // Sent as Enter does, which no disabled button stops.
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await page.getByLabel("Importe").fill("6,20");
  await page.getByLabel("Concepto").fill("Sin red");
  await page.getByLabel("Categoría").selectOption("Otros");
  await page.locator("form").evaluate((form: HTMLFormElement) => form.requestSubmit());
  await expect(page.getByText("No se ha guardado: no había conexión.")).toBeVisible();
  await expect(page.getByLabel("Importe")).toHaveValue("6,20");

  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Apuntar", exact: true })).toBeEnabled();
  expect(changes).toEqual([]);
});

test("back online the notice goes away and the screen shows what arrived meanwhile", async ({
  page,
  context,
  request,
}) => {
  await install(page);
  await openInbox(page);
  await loseConnection(page);
  const merchant = "LLEGA MIENTRAS";
  await capturePurchase(request, merchant, "7,45");
  await expect(page.getByText(merchant)).toHaveCount(0);

  await context.setOffline(false);

  await expect(notice(page)).toHaveCount(0);
  await expect(page.getByRole("list", { name: "Por revisar" }).getByText(merchant)).toBeVisible();
});

test("an answer that arrives late does not replace a newer one in the offline copy", async ({
  page,
  context,
  request,
}) => {
  await install(page);
  // The first inbox asked for from here on is answered at once and arrives when released.
  let release = () => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  let answered = () => {};
  const late = new Promise<void>((resolve) => {
    answered = resolve;
  });
  await context.route(
    "**/api/inbox",
    async (route) => {
      const response = await route.fetch();
      answered();
      await released;
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  const slow = page.evaluate(() => window.fetch("/api/inbox").then((response) => response.text()));
  await late;
  const merchant = "LLEGA DESPUES";
  await capturePurchase(request, merchant, "8,15");
  const newer = await page.evaluate(() => window.fetch("/api/inbox").then((r) => r.text()));
  expect(newer).toContain(merchant);
  release();
  expect(await slow).not.toContain(merchant);

  await context.setOffline(true);
  await page.reload();
  await page.getByRole("navigation").getByRole("button", { name: "Bandeja" }).click();

  await expect(page.getByRole("list", { name: "Por revisar" }).getByText(merchant)).toBeVisible();
});

test("a slow answer is waited for and is not taken for a lost connection", async ({
  page,
  context,
}) => {
  await install(page);
  await context.route("**/api/rules", async (route) => {
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 4_000));
    await route.fulfill({ response });
  });
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible({
    timeout: 9_000,
  });
  await expect(notice(page)).toHaveCount(0);
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("many searches do not push what the screens open on out of the offline copy", async ({
  page,
  context,
}) => {
  await install(page);
  await context.route("**/api/movements?text=*", (route) => route.fulfill({ json: {} }));
  await page.evaluate(async () => {
    for (let n = 0; n < 160; n += 1) await window.fetch(`/api/movements?text=${n}`);
  });
  const searches = () =>
    page.evaluate(async () => {
      const name = (await caches.keys()).find((cache) => cache.startsWith("data-")) ?? "";
      const kept = await (await caches.open(name)).keys();
      return kept.filter(({ url }) => url.includes("text=")).length;
    });
  await expect.poll(searches).toBe(100);

  await context.setOffline(true);
  await page.reload();
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  await expect(page.getByText(/^No se (ha|han) podido/)).toHaveCount(0);
});

test("what was typed stays when the screen cannot be read again as the connection returns", async ({
  page,
  context,
}) => {
  await install(page);
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await page.getByLabel("Concepto").fill("A medias");
  await loseConnection(page);
  await context.route("**/api/assets", (route) => route.fulfill({ status: 500 }));
  const refused = page.waitForResponse(
    (response) => response.url().endsWith("/api/assets") && response.status() === 500,
  );

  await context.setOffline(false);
  await refused;
  await expect(notice(page)).toHaveCount(0);

  await expect(page.getByLabel("Concepto")).toHaveValue("A medias");
});

test("another version of the app is not given this one's copy", async ({ page, context }) => {
  await install(page);
  await context.setOffline(true);
  const ask = (script: string) =>
    page.evaluate(
      (app) =>
        window.fetch("/api/summary", { headers: { "X-App-Script": app } }).then(
          (response) => response.status,
          () => "no answer",
        ),
      script,
    );
  const mine = await page.locator("script[type=module]").getAttribute("src");
  expect(await ask(mine ?? "")).toBe(200);
  expect(await ask("/assets/index-other.js")).toBe("no answer");
});

test("a connection that comes back slow is still a connection", async ({ page, context }) => {
  test.slow(); // Its answers take 3 s each.
  await install(page);
  await context.setOffline(true);
  // A read that fails, so the worker also knows that the service is out of reach.
  await page.getByRole("button", { name: "Piso" }).click();
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
  await expect(notice(page)).toBeVisible();
  // Every address: a quick answer to another would say that it is back in the slow one's place.
  await context.route("**/api/**", async (route) => {
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 3_000));
    await route.fulfill({ response });
  });

  // What asks whether the service is back waits for the service, and never takes the kept copy.
  const copies: string[] = [];
  page.on("response", (response) => {
    if (response.headers()[COPY_HEADER.toLowerCase()]) copies.push(response.url());
  });
  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0, { timeout: 20_000 });
  expect(copies).toEqual([]);
  // The slow reads that follow do not bring it back.
  await page.getByRole("button", { name: /^Bandeja/ }).click();
  await page.waitForResponse("**/api/inbox");
  await expect(notice(page)).toHaveCount(0);
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("the Cuadre stays when it cannot be read again as the connection returns", async ({
  page,
  context,
}) => {
  await install(page);
  await page.getByRole("button", { name: "Cuadre" }).click();
  const account = page.getByRole("heading", { name: "Openbank" }).first();
  await expect(account).toBeVisible();
  await loseConnection(page);
  await context.route("**/api/reconciliation", (route) => route.fulfill({ status: 500 }));
  const refused = page.waitForResponse(
    (response) => response.url().endsWith("/api/reconciliation") && response.status() === 500,
  );

  await context.setOffline(false);
  await refused;
  await expect(notice(page)).toHaveCount(0);
  await expect(account).toBeVisible();
  // It says that not all of it is up to date, until it can be read.
  const behind = page.getByRole("status").filter({ hasText: "Sin actualizar" });
  await expect(behind).toBeVisible();
  await context.unroute("**/api/reconciliation");
  await expect(behind).toHaveCount(0, { timeout: 10_000 });
});

test("a notice of old data leaves with the screen that showed it", async ({ page, context }) => {
  await install(page);
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  await loseConnection(page);
  await context.route("**/api/rules", (route) => route.fulfill({ status: 500 }));
  await context.setOffline(false);
  const behind = page.getByRole("status").filter({ hasText: "Sin actualizar" });
  await expect(behind).toBeVisible({ timeout: 10_000 });

  await openSettings(page, "Recurrentes");
  await expect(behind).toHaveCount(0);
});

test("a login page answered in place of the data does not replace the copy", async ({
  page,
  context,
}) => {
  await install(page);
  await context.route("**/api/rules", (route) =>
    route.fulfill({ contentType: "text/html", body: "<title>Entrar</title>" }),
  );
  await openSettings(page, "Reglas");
  await expect(page.getByText(/^No se han podido leer las reglas/)).toBeVisible();
  await context.unroute("**/api/rules");

  await context.setOffline(true);
  await page.reload();
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
});

test("a request that fails after a newer one was answered does not say there is no connection", async ({
  page,
  context,
}) => {
  await install(page);
  let fail = () => {};
  const failed = new Promise<void>((resolve) => {
    fail = resolve;
  });
  await context.route("**/api/rules", async (route) => {
    await failed;
    await route.abort();
  });
  // From the start: on a busy machine the request may give up by itself before fail().
  const answered = page.waitForEvent("requestfailed", (r) => r.url().endsWith("/api/rules"));
  await openSettings(page, "Reglas");
  await page.getByRole("button", { name: /^Bandeja/ }).click();
  // The rows already read show at once; they can be answered when the newer request was.
  await expect(page.getByRole("button", { name: "Confirmar" }).first()).toBeEnabled();

  fail();
  await answered;
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 300)));
  expect(await notice(page).count()).toBe(0);
});

test("an answer slower than the worker's patience is shown when others are answered", async ({
  page,
  context,
}) => {
  test.slow(); // It waits longer than the worker does.
  await install(page);
  await context.route("**/api/rules", async (route) => {
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 12_000));
    await route.fulfill({ response });
  });
  await openSettings(page, "Reglas");
  await page.evaluate(() => window.fetch("/api/inbox").then((response) => response.text()));
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible({
    timeout: 14_000,
  });
  await expect(notice(page)).toHaveCount(0);
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("back online nothing can be changed until the screen is read again", async ({
  page,
  context,
}) => {
  await install(page);
  await openSettings(page, "Reglas");
  const remove = page.getByRole("button", { name: "Borrar" }).first();
  await expect(remove).toBeEnabled();
  await loseConnection(page);
  let release = () => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  await context.route("**/api/rules", async (route) => {
    await released;
    await route.continue();
  });

  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0);
  await expect(remove).toBeDisabled();
  release();
  await expect(remove).toBeEnabled();
});

// Gone, or no longer possible, as a refund of an expense deleted on another device.
for (const status of [404, 422]) {
  test(`what the service refuses with ${status} is not shown as only out of date`, async ({
    page,
    context,
  }) => {
    await install(page);
    await page
      .getByRole("navigation", { name: "Pantallas" })
      .getByRole("button", { name: "Movimientos" })
      .click();
    await page.getByRole("button", { name: "Ver detalle" }).first().click();
    const detail = page.getByRole("region", { name: "Detalle" });
    await expect(detail.getByRole("button", { name: "Se repite" })).toBeVisible();
    await loseConnection(page);
    await context.route(/\/api\/movements\/\d+$/, (route) =>
      route.fulfill({ status, json: { detail: "No existe." } }),
    );

    await context.setOffline(false);
    await expect(page.getByText("No se ha podido leer el movimiento.")).toBeVisible();
    await expect(detail.getByRole("button", { name: "Se repite" })).toHaveCount(0);
    await expect(page.getByText("Sin actualizar")).toHaveCount(0);
  });
}

test("a form opened on old data sends only what was changed in it", async ({
  page,
  context,
  request,
}) => {
  await install(page);
  await openSettings(page, "Cuentas y tarjetas");
  await expect(page.getByRole("button", { name: /^Editar/ }).first()).toBeEnabled();
  await loseConnection(page);
  await page
    .getByRole("button", { name: /^Editar/ })
    .first()
    .click();
  const form = page.getByRole("form", { name: "Editar cuenta" });
  const was = await form.getByLabel("Nombre de la cuenta").inputValue();
  await form.getByLabel("Nombre de la cuenta").fill("Cuenta Ejemplo");

  // Meanwhile, on another device.
  const accounts = async () => (await (await request.get("/api/accounts")).json()).accounts;
  const { id } = (await accounts()).find((account: { name: string }) => account.name === was);
  const other = await request.patch(`/api/accounts/${id}`, {
    data: { opening_balance_cents: 12345 },
  });
  expect(other.ok()).toBe(true);

  await context.setOffline(false);
  await form.getByRole("button", { name: "Guardar cuenta" }).click();
  await expect(page.getByText("ahora se llama «Cuenta Ejemplo»")).toBeVisible();
  const saved = (await accounts()).find((account: { id: number }) => account.id === id);
  expect(saved).toMatchObject({ name: "Cuenta Ejemplo", opening_balance_cents: 12345 });
});

test("an answer asked for before the connection was lost does not bring it back", async ({
  page,
  context,
}) => {
  await install(page);
  let answer = () => {};
  const held = new Promise<void>((resolve) => {
    answer = resolve;
  });
  const asked = context.waitForEvent("request", (request) => request.url().endsWith("/api/assets"));
  await context.route("**/api/assets", async (route) => {
    const response = await route.fetch();
    await held;
    await route.fulfill({ response });
  });
  await page.getByRole("button", { name: "Piso" }).click();
  await asked;
  // Playwright's own cut would drop the answer that is on its way.
  await context.route("**/api/**", (route) => route.abort());
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await expect(notice(page)).toBeVisible();
  const gone = page.evaluate(
    () =>
      new Promise<boolean>((resolve) => {
        new MutationObserver(() => {
          if (!document.querySelector("#offline-notice")) resolve(true);
        }).observe(document.body, { childList: true, subtree: true });
        setTimeout(() => resolve(false), 3_000);
      }),
  );

  answer();
  expect(await gone).toBe(false);
});

test("a change sent while the screen is read again says that it was not saved", async ({
  page,
  context,
}) => {
  await install(page);
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await page.getByLabel("Importe").fill("6,20");
  await page.getByLabel("Concepto").fill("Al volver");
  await page.getByLabel("Categoría").selectOption("Otros");
  await loseConnection(page);
  await context.route("**/api/assets", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 3_000));
    await route.continue();
  });

  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0);
  await page.locator("form").evaluate((form: HTMLFormElement) => form.requestSubmit());
  await expect(page.getByText(/^No se ha guardado: la pantalla se estaba/)).toBeVisible();
  await expect(page.getByLabel("Importe")).toHaveValue("6,20");
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("a screen that was left does not hold the changes of the next one", async ({
  page,
  context,
  request,
}) => {
  const merchant = "OTRA PANTALLA";
  await capturePurchase(request, merchant, "6,15");
  await install(page);
  await openSettings(page, "Reglas");
  const remove = page.getByRole("button", { name: "Borrar" }).first();
  await expect(remove).toBeEnabled();
  await loseConnection(page);
  await context.route("**/api/rules", () => {}); // Never answered.

  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0);
  await expect(remove).toBeDisabled();
  await page.getByRole("button", { name: /^Bandeja/ }).click();
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await expect(row.getByRole("button", { name: "Confirmar" })).toBeEnabled();
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("one address that fails does not make the next ones be given up sooner", async ({
  page,
  context,
}) => {
  await install(page);
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  let fail = () => {};
  const failed = new Promise<void>((resolve) => {
    fail = resolve;
  });
  await context.route("**/api/statements", async (route) => {
    await failed;
    await route.fulfill({ status: 502 });
  });
  await context.route("**/api/changes", async (route) => {
    const response = await route.fetch();
    await new Promise((resolve) => setTimeout(resolve, 3_000));
    await route.fulfill({ response });
  });
  const asked = context.waitForEvent("request", (r) => r.url().endsWith("/api/statements"));
  const failing = page.evaluate(() => window.fetch("/api/statements").then((r) => r.status));
  await asked;
  await page.evaluate(() => window.fetch("/api/inbox").then((response) => response.text()));
  fail();
  expect(await failing).toBe(502);

  const isCopy = await page.evaluate(() =>
    window.fetch("/api/changes").then((response) => response.headers.has("X-Offline-Copy")),
  );
  expect(isCopy).toBe(false);
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("a read cut off by the lost connection shows the copy, also when a later one was answered", async ({
  page,
  context,
}) => {
  await install(page);
  let fail = () => {};
  const failed = new Promise<void>((resolve) => {
    fail = resolve;
  });
  await context.route("**/api/rules", async (route) => {
    await failed;
    await route.abort();
  });
  await openSettings(page, "Reglas");
  await page.evaluate(() => window.fetch("/api/inbox").then((response) => response.text()));
  // The page itself has had a later answer too.
  await expect(page.getByLabel("Categoría").getByRole("option", { name: "Ocio" })).toHaveCount(1);

  await context.route("**/api/accounts", (route) => route.abort());
  fail();
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  await expect(notice(page)).toBeVisible();
});

test("a network that drops what is sent ends in the copy, also when a later read was answered", async ({
  page,
  context,
}) => {
  test.slow(); // It waits as long as the page does.
  await install(page);
  await context.route("**/api/rules", () => {}); // Never answered.
  await openSettings(page, "Reglas");
  await expect(page.getByLabel("Categoría").getByRole("option", { name: "Ocio" })).toHaveCount(1);
  await page.evaluate(() => window.fetch("/api/inbox").then((response) => response.text()));
  await context.route("**/api/accounts", () => {});

  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible({
    timeout: 30_000,
  });
  await expect(notice(page)).toBeVisible();
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("a form stays when what it sent is refused and the screen cannot be read again", async ({
  page,
  context,
}) => {
  await install(page);
  await openSettings(page, "Cuentas y tarjetas");
  await page
    .getByRole("button", { name: /^Editar/ })
    .first()
    .click();
  const form = page.getByRole("form", { name: "Editar cuenta" });
  await form.getByLabel("Nombre de la cuenta").fill("A medias");
  await loseConnection(page);
  let answers = 0;
  await context.route("**/api/accounts", async (route) => {
    answers += 1;
    if (answers === 1) return route.continue(); // Says that the connection is back.
    await new Promise((resolve) => setTimeout(resolve, 1_000));
    await route.fulfill({ status: 500 });
  });

  await context.setOffline(false);
  await expect(notice(page)).toHaveCount(0);
  await form.evaluate((element: HTMLFormElement) => element.requestSubmit());
  await expect(page.getByText(/^No se ha guardado: la pantalla se estaba/)).toBeVisible();
  await expect(page.getByText("Sin actualizar")).toBeVisible();
  await expect(form.getByLabel("Nombre de la cuenta")).toHaveValue("A medias");
  await context.unrouteAll({ behavior: "ignoreErrors" }); // The worker may still be reading.
});

test("one address that always fails is not taken for a lost connection", async ({
  page,
  context,
}) => {
  await install(page);
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeEnabled();
  await loseConnection(page);
  let asked = 0;
  await context.route("**/api/rules", (route) => {
    asked += 1;
    return route.fulfill({ status: 502 });
  });
  await context.setOffline(false);
  await expect(page.getByText("Sin actualizar")).toBeVisible();

  // Longer than it waits to ask again.
  const lost = await page.evaluate(async () => {
    let times = 0;
    for (let n = 0; n < 70; n += 1) {
      if (document.querySelector("#offline-notice")) times += 1;
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    return times;
  });
  expect(lost).toBe(0);
  expect(asked).toBeLessThan(8);
});

test("a first read that fails once is asked again", async ({ page, context }) => {
  await install(page);
  let asked = 0;
  await context.route("**/api/rules", (route) => {
    asked += 1;
    return asked === 1 ? route.abort() : route.continue();
  });
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
  await expect(notice(page)).toHaveCount(0);
});

test("one address that fails does not keep the other screens out of the offline copy", async ({
  page,
  context,
}) => {
  await context.route("**/api/budget/year", (route) => route.fulfill({ status: 502 }));
  await install(page);
  await context.setOffline(true);
  await page.reload();
  await openSettings(page, "Reglas");
  await expect(page.getByRole("button", { name: "Borrar" }).first()).toBeVisible();
});
