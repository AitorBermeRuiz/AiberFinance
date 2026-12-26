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
  const { worker, push } = await install(page);
  await push({ count: 2 });
  const tap = () =>
    worker.evaluate(async () => {
      const scope = self as unknown as Scope;
      const [notification] = await scope.registration.getNotifications();
      if (!notification) return false;
      scope.dispatchEvent(new scope.NotificationEvent("notificationclick", { notification }));
      return true;
    });
  await expect(heading(page)).toHaveCount(0);
  await expect.poll(tap).toBe(true);
  await expect(heading(page)).toBeVisible();

  // Tapped, it goes; until then its closing would take the next one, in its place, away.
  const left = () =>
    worker.evaluate(
      async () => (await (self as unknown as Scope).registration.getNotifications()).length,
    );
  await expect.poll(left).toBe(0);
  // Closed: the browser opens the address the worker gives it.
  await push({ count: 2 });
  await worker.evaluate(() => {
    const scope = self as unknown as Scope;
    scope.clients.matchAll = async () => [];
    scope.clients.openWindow = async (address) => {
      scope.opened = address;
      return null;
    };
  });
  await expect.poll(tap).toBe(true);
  const address = () => worker.evaluate(() => (self as unknown as Scope).opened);
  await expect.poll(address).toBeTruthy();
  await page.goto(await address());
  await expect(heading(page)).toBeVisible();
  // Followed once: a reload opens the app as always.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();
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
