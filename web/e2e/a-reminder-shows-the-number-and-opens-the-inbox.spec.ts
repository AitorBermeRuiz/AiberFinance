import type { Page } from "@playwright/test";
import { capturePurchase } from "./service.ts";
import { expect, test } from "./test.ts";

// The whole browser rather than its headless shell, which shows no notification.
test.use({ channel: "chromium", serviceWorkers: "allow", permissions: ["notifications"] });

const heading = (page: Page) => page.getByRole("heading", { level: 1, name: "Bandeja" });

/** What the tests use of the worker's own scope, which this project's types do not include. */
type Scope = {
  registration: ServiceWorkerRegistration;
  navigator: Navigator;
  clients: {
    matchAll: () => Promise<unknown[]>;
    openWindow: (address: string) => Promise<null>;
  };
  dispatchEvent: (event: Event) => boolean;
  NotificationEvent: new (type: string, init: { notification: Notification }) => Event;
  shown: number;
  badges: number[];
  opened: string;
};

/** Opens the app with its service worker installed, and gives the worker and the way to have a
 * reminder arrive as the browser's push service brings it. */
async function install(page: Page) {
  const browser = await page.context().newCDPSession(page);
  const registration = new Promise<string>((resolve) => {
    browser.on("ServiceWorker.workerRegistrationUpdated", ({ registrations: [first] }) => {
      if (first) resolve(first.registrationId);
    });
  });
  await browser.send("ServiceWorker.enable");
  await page.goto("/");
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => {}));
  await expect.poll(() => page.context().serviceWorkers().length).toBe(1);
  const [worker] = page.context().serviceWorkers();
  if (!worker) throw new Error("There is no service worker.");
  await worker.evaluate(() => {
    const scope = self as unknown as Scope;
    const show = scope.registration.showNotification.bind(scope.registration);
    scope.shown = 0;
    scope.registration.showNotification = async (...reminder) => {
      await show(...reminder);
      scope.shown += 1;
    };
  });
  const shown = () => worker.evaluate(() => (self as unknown as Scope).shown);
  // Waits until it shows: Chromium loses a notification when they are read while it is on its way.
  const push = async (data: unknown) => {
    const before = await shown();
    await browser.send("ServiceWorker.deliverPushMessage", {
      origin: new URL(page.url()).origin,
      registrationId: await registration,
      data: JSON.stringify(data),
    });
    await expect.poll(shown).toBe(before + 1);
  };
  return { worker, push };
}

/** Has a reminder arrive and taps it. Now and then Chromium drops one that arrives just after
 * another of its kind was closed, which here is at once and in life is hours: it is sent again. */
async function tapOne({ worker, push }: Awaited<ReturnType<typeof install>>, data: unknown) {
  const reminders = () =>
    worker.evaluate(async () => {
      const scope = self as unknown as Scope;
      return (await scope.registration.getNotifications()).length;
    });
  await expect(async () => {
    await push(data);
    await expect.poll(reminders, { timeout: 2_000 }).toBe(1);
  }).toPass();
  await worker.evaluate(async () => {
    const scope = self as unknown as Scope;
    const [notification] = await scope.registration.getNotifications();
    if (!notification) throw new Error("There is no reminder.");
    scope.dispatchEvent(new scope.NotificationEvent("notificationclick", { notification }));
  });
  // Until it goes, its closing would take the next one, in its place, away.
  await expect.poll(reminders).toBe(0);
}

/** As with the app closed: gives the address that the browser would open. */
async function closed({ worker }: Awaited<ReturnType<typeof install>>) {
  await worker.evaluate(() => {
    const scope = self as unknown as Scope;
    scope.clients.matchAll = async () => [];
    scope.clients.openWindow = async (address) => {
      scope.opened = address;
      return null;
    };
  });
  return () => worker.evaluate(() => (self as unknown as Scope).opened);
}

test("a reminder says only how many things wait, and the badge the same", async ({ page }) => {
  const { worker, push } = await install(page);
  await worker.evaluate(() => {
    const scope = self as unknown as Scope;
    scope.badges = [];
    scope.navigator.setAppBadge = async (count) => void scope.badges.push(count ?? -1);
  });
  const shown = () =>
    page.evaluate(async () => {
      const registration = await navigator.serviceWorker.ready;
      return (await registration.getNotifications()).map(({ title, body }) => ({ title, body }));
    });

  await push({ count: 3 });
  await expect
    .poll(shown)
    .toEqual([{ title: "AiberFinance", body: "Te esperan 3 cosas en la Bandeja." }]);
  // The next one takes its place.
  await push({ count: 1 });
  await expect
    .poll(shown)
    .toEqual([{ title: "AiberFinance", body: "Te espera 1 cosa en la Bandeja." }]);
  // One without a number still shows, or the browser would take the permission away.
  await push("another thing");
  await expect.poll(shown).toEqual([{ title: "AiberFinance", body: "Hay algo en la Bandeja." }]);
  expect(await worker.evaluate(() => (self as unknown as Scope).badges)).toEqual([3, 1]);
});

test("tapping a reminder opens the inbox, with the app open or closed", async ({ page }) => {
  const app = await install(page);
  await expect(heading(page)).toHaveCount(0);
  await tapOne(app, { count: 2 });
  await expect(heading(page)).toBeVisible();

  // Closed: the browser opens the address the worker gives it.
  const address = await closed(app);
  await tapOne(app, { count: 2 });
  await expect.poll(address).toBeTruthy();
  await page.goto(await address());
  await expect(heading(page)).toBeVisible();
  // Followed once: a reload opens the app as always.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();
});

const surplus = {
  month: "2026-03",
  surplus_cents: 121430,
  expected_cents: 5247,
  expected: ["Gimnasio", "Luz"],
  expected_more: 0,
  statements_missing: true,
};

test("the surplus reminder says the month, the amount and what it counted", async ({ page }) => {
  const { push } = await install(page);
  const shown = () =>
    page.evaluate(async () => {
      const registration = await navigator.serviceWorker.ready;
      return (
        (await registration.getNotifications())
          // The amounts carry a space that does not break.
          .map(({ body }) => body.replaceAll("\u00a0", " "))
          .sort()
      );
    });

  await push({ surplus });
  const whole =
    "Excedente de marzo: 1.214,30 €. Ya descuenta 52,47 € por llegar: Gimnasio y Luz. " +
    "Puede cambiar: falta lo que solo trae el extracto.";
  await expect.poll(shown).toEqual([whole]);
  // The Bandeja's comes at the same hour, and neither takes the other's place.
  await push({ count: 1 });
  await expect.poll(shown).toEqual([whole, "Te espera 1 cosa en la Bandeja."]);
  await push({
    surplus: { ...surplus, expected_more: 3, statements_missing: false },
  });
  await expect
    .poll(shown)
    .toContain(
      "Excedente de marzo: 1.214,30 €. Ya descuenta 52,47 € por llegar: Gimnasio, Luz y 3 más.",
    );
  await push({
    surplus: { ...surplus, expected: [], expected_cents: 0, statements_missing: false },
  });
  await expect.poll(shown).toContain("Excedente de marzo: 1.214,30 €.");
});

test("tapping the surplus reminder opens the budget at its month, with the app open or closed", async ({
  page,
}) => {
  const app = await install(page);
  const atMarch = async () => {
    await expect(page.getByRole("heading", { level: 1, name: "Presupuesto" })).toBeVisible();
    await expect(page.getByLabel("Mes")).toHaveValue("2026-03");
  };
  await tapOne(app, { surplus });
  await atMarch();

  // Also with the Presupuesto already open on another month.
  await page.getByLabel("Mes").fill("2026-02");
  await tapOne(app, { surplus });
  await atMarch();

  // From the navigation it opens on this month, as always.
  await page.getByRole("button", { name: "Movimientos" }).click();
  await page.getByRole("button", { name: "Presupuesto", exact: true }).click();
  await expect(page.getByLabel("Mes")).not.toHaveValue("2026-03");

  // Closed: the browser opens the address the worker gives it.
  const address = await closed(app);
  await tapOne(app, { surplus });
  await expect.poll(address).toBe("/?abrir=presupuesto&mes=2026-03");
  await page.goto(await address());
  await atMarch();
});

test("the badge follows the inbox while the app is open, and when it comes back", async ({
  page,
  request,
}) => {
  await page.addInitScript(() => {
    navigator.setAppBadge = async (count) => {
      document.documentElement.dataset.badge = String(count);
    };
  });
  await page.goto("/");
  const { count } = await (await request.get("/api/inbox")).json();
  const badge = (number: number) =>
    expect(page.locator("html")).toHaveAttribute("data-badge", String(number));
  await badge(count);

  await capturePurchase(request, "LLEGA EN SEGUNDO PLANO", "4,35");
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await badge(count + 1);

  // A reminder left another number on the icon, and the inbox is again as it was.
  await page.evaluate(() => {
    document.documentElement.dataset.badge = "99";
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await badge(count + 1);
});
