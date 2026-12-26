import type { components } from "../../api/schema.ts";

// What this device's browser knows of the reminders. Whether they are on takes both: the browser
// holds the subscription and the service, the list of devices.

const INSTALL_PATIENCE_MS = 30_000;

type Reminders = components["schemas"]["Reminders"];

/** Whether this device gets the reminders, and as which of the service's devices; or why it
 * cannot. */
export type ThisDevice =
  | { state: "on"; id: string }
  | { state: "off" }
  | { state: "unable"; why: string };

const NO_KEY = "El servidor no tiene la clave de los recordatorios.";
const NO_SUPPORT =
  "Este navegador no puede recibirlos. En el iPhone, instala la app y ábrela desde su icono.";
const BLOCKED =
  "Las notificaciones de esta app están bloqueadas: permítelas en los ajustes del dispositivo.";

export async function readThisDevice(reminders: Reminders): Promise<ThisDevice> {
  try {
    return await lookAtBrowser(reminders);
  } catch {
    // Some private windows refuse even to be asked.
    return { state: "unable", why: NO_SUPPORT };
  }
}

async function lookAtBrowser({ public_key, devices }: Reminders): Promise<ThisDevice> {
  if (public_key === null) return { state: "unable", why: NO_KEY };
  const worker = await installedWorker();
  if (!worker) return { state: "unable", why: NO_SUPPORT };
  if (Notification.permission === "denied") return { state: "unable", why: BLOCKED };
  const subscription = await worker.pushManager.getSubscription();
  if (!subscription || !isFor(subscription, public_key)) return { state: "off" };
  const id = await idOf(subscription);
  return devices.includes(id) ? { state: "on", id } : { state: "off" };
}

/** Asks for permission and subscribes. Null when the owner does not give it. `replaced`: which of
 * the service's devices this one was, if the browser still held an old subscription. */
export async function subscribe(
  publicKey: string,
): Promise<{ subscription: PushSubscription; replaced: string | null } | null> {
  // First, and with nothing awaited before it: the iPhone takes the question only from a tap.
  if ((await Notification.requestPermission()) !== "granted") return null;
  const worker = await activeWorker();
  const old = await worker.pushManager.getSubscription();
  // The switch was off, so what the browser still holds is no use: its key was another, or the
  // service was told that it had expired. Kept, the browser would give the same one again.
  const replaced = old && (await idOf(old));
  await old?.unsubscribe();
  const subscription = await worker.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: bytesOf(publicKey),
  });
  return { subscription, replaced };
}

/** Leaves the browser without a subscription. The service sends to it no more, or finds out that
 * it expired. */
export async function unsubscribe() {
  const worker = await installedWorker();
  const subscription = await worker?.pushManager.getSubscription();
  await subscription?.unsubscribe();
}

/** What the service registers of a subscription. */
export function toRegister(
  subscription: PushSubscription,
): components["schemas"]["DeviceToRegister"] {
  const { endpoint, keys } = subscription.toJSON();
  return { endpoint: endpoint ?? "", p256dh: keys?.p256dh ?? "", auth: keys?.auth ?? "" };
}

async function installedWorker(): Promise<ServiceWorkerRegistration | undefined> {
  if (!("serviceWorker" in navigator && "PushManager" in window && "Notification" in window)) {
    return undefined;
  }
  return navigator.serviceWorker.getRegistration();
}

/** The worker once it runs: just after the first opening it is still keeping the app's files, and
 * the browser subscribes only with one that runs. Rejects when it takes too long. */
function activeWorker(): Promise<ServiceWorkerRegistration> {
  return Promise.race([
    navigator.serviceWorker.ready,
    new Promise<never>((_, reject) => setTimeout(reject, INSTALL_PATIENCE_MS)),
  ]);
}

function isFor(subscription: PushSubscription, publicKey: string): boolean {
  const used = subscription.options.applicationServerKey;
  return used !== null && String(new Uint8Array(used)) === String(bytesOf(publicKey));
}

/** As the service names its devices: the SHA-256 of the endpoint, in hexadecimal. */
async function idOf({ endpoint }: PushSubscription): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function bytesOf(base64url: string) {
  const text = atob(base64url.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(text, (letter) => letter.charCodeAt(0));
}
