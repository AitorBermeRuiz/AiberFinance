import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test.use({ serviceWorkers: "allow" });

/** Stands in for the browser's push service, which no test reaches: the browser subscribes at
 * once, and keeps its subscription across reloads. `permission`: what the owner answers. */
async function fakePush(page: Page, device: string, permission: NotificationPermission) {
  await page.addInitScript(
    ({ device, permission }) => {
      const kept = () => localStorage.getItem("subscribed");
      // Each subscription after an unsubscribe has an address of its own, as in a browser.
      const endpoint = () =>
        `https://web.push.apple.com/${device}/${localStorage.getItem("unsubscribed") ?? 0}`;
      const subscription = () => ({
        endpoint: endpoint(),
        options: { applicationServerKey: Uint8Array.from(JSON.parse(kept() ?? "[]")).buffer },
        toJSON: () => ({
          endpoint: endpoint(),
          keys: { p256dh: `B${"A".repeat(86)}`, auth: "A".repeat(22) },
        }),
        unsubscribe: async () => {
          localStorage.removeItem("subscribed");
          const times = Number(localStorage.getItem("unsubscribed") ?? 0) + 1;
          localStorage.setItem("unsubscribed", String(times));
          return true;
        },
      });
      Object.assign(PushManager.prototype, {
        getSubscription: async () => (kept() === null ? null : subscription()),
        subscribe: async ({ applicationServerKey }: { applicationServerKey: Uint8Array }) => {
          localStorage.setItem("subscribed", JSON.stringify([...applicationServerKey]));
          return subscription();
        },
      });
      const asked = () => localStorage.getItem("asked") !== null;
      Object.defineProperty(Notification, "permission", {
        get: () => (asked() ? permission : "default"),
      });
      Notification.requestPermission = async () => {
        localStorage.setItem("asked", "yes");
        return permission;
      };
    },
    { device, permission },
  );
}

/** Opens the switch once the service worker, which receives the reminders, is installed. */
async function openReminders(page: Page) {
  await page.goto("/");
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => {}));
  await openSettings(page, "Recordatorios");
  return page.getByRole("switch", { name: "Recibirlos en este dispositivo" });
}

test("a device turns its reminders on and off, and another keeps its own", async ({
  page,
  request,
}, testInfo) => {
  // Another device of the owner's, already registered.
  const other = await request.post("/api/reminders/devices", {
    data: {
      endpoint: "https://web.push.apple.com/another",
      p256dh: `B${"A".repeat(86)}`,
      auth: "A".repeat(22),
    },
  });
  const [another] = (await other.json()).devices;
  const registered = async () => (await (await request.get("/api/reminders")).json()).devices;
  await fakePush(page, "this-one", "granted");
  const toggle = await openReminders(page);
  await expect(toggle).not.toBeChecked();

  await toggle.click();
  await expect(page.getByText("Recordatorios activados en este dispositivo.")).toBeVisible();
  await expect(toggle).toBeChecked();
  expect(await registered()).toHaveLength(2);
  await page.screenshot({ path: screenshot(testInfo, "reminders-on") });

  // Opened again it is still on.
  await openReminders(page);
  await expect(toggle).toBeChecked();

  await toggle.click();
  await expect(page.getByText("Recordatorios desactivados en este dispositivo.")).toBeVisible();
  await expect(toggle).not.toBeChecked();
  expect(await registered()).toEqual([another]);
});

test("a device the service removed shows its reminders off", async ({ page, request }) => {
  await fakePush(page, "removed", "granted");
  const toggle = await openReminders(page);
  await toggle.click();
  await expect(toggle).toBeChecked();
  const [id] = (await (await request.get("/api/reminders")).json()).devices;
  await request.delete(`/api/reminders/devices/${id}`);

  await openReminders(page);
  await expect(toggle).not.toBeChecked();
  await toggle.click();
  await expect(toggle).toBeChecked();
  // With a new address: the one that expired would never get a reminder.
  const now = (await (await request.get("/api/reminders")).json()).devices;
  expect(now).toHaveLength(1);
  expect(now).not.toContain(id);
});

test("with a new key in the service, the device registers again and its old self goes", async ({
  page,
  request,
}) => {
  await fakePush(page, "old-key", "granted");
  const toggle = await openReminders(page);
  await toggle.click();
  await expect(toggle).toBeChecked();
  const devices = async () => (await (await request.get("/api/reminders")).json()).devices;
  const [old] = await devices();
  // As the browser holds it when the service's key was another; the new one gets a new address.
  await page.evaluate(() => localStorage.setItem("subscribed", JSON.stringify([4, 1, 2])));

  await openReminders(page);
  await expect(toggle).not.toBeChecked();
  await toggle.click();
  await expect(toggle).toBeChecked();
  const now = await devices();
  expect(now).toHaveLength(1);
  expect(now).not.toContain(old);
});

test("without the owner's permission the switch stays off and says how to give it", async ({
  page,
  request,
}) => {
  await fakePush(page, "blocked", "denied");
  const toggle = await openReminders(page);
  await toggle.click();
  await expect(page.getByText("Sin tu permiso, este dispositivo no puede")).toBeVisible();
  await expect(toggle).toBeDisabled();
  await expect(toggle).toHaveAccessibleDescription(/permítelas en los ajustes del dispositivo/);
  expect((await (await request.get("/api/reminders")).json()).devices).toEqual([]);
});

test.describe("without Web Push keys in the service", () => {
  // The test answers for the service, which page.route cannot do behind a service worker.
  test.use({ serviceWorkers: "block" });

  test("the switch is dimmed and says why", async ({ page }, testInfo) => {
    await page.route("**/api/reminders", (route) =>
      route.fulfill({ json: { public_key: null, devices: [] } }),
    );
    await page.goto("/");
    await openSettings(page, "Recordatorios");
    const toggle = page.getByRole("switch", { name: "Recibirlos en este dispositivo" });
    await expect(toggle).toBeDisabled();
    await expect(toggle).toHaveCSS("opacity", "0.45");
    await expect(
      page.getByText("El servidor no tiene la clave de los recordatorios."),
    ).toBeVisible();
    await page.screenshot({ path: screenshot(testInfo, "reminders-no-key") });
  });
});
