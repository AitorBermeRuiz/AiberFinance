import { INBOX_ADDRESS, OPEN_INBOX } from "./copy.ts";

// The worker's part of the reminders: it shows each one that arrives, with the app closed too.
// What arrives is the number of things in the Bandeja and nothing else, so a locked screen shows
// no amount and no name.

export function followReminders(worker: ServiceWorkerGlobalScope) {
  worker.addEventListener("push", (event) => {
    event.waitUntil(remind(worker, event.data?.json().count));
  });
  worker.addEventListener("notificationclick", (event) => {
    event.notification.close();
    event.waitUntil(openInbox(worker));
  });
}

async function remind(worker: ServiceWorkerGlobalScope, count: number) {
  await Promise.all([
    worker.registration.showNotification("AiberFinance", {
      body:
        count === 1
          ? "Te espera 1 cosa en la Bandeja."
          : `Te esperan ${count} cosas en la Bandeja.`,
      icon: "/icon-192.png",
      // The new one takes the place of the last one, whose number is no longer true, and is
      // announced as if it were the first.
      tag: "inbox",
      renotify: true,
    } as NotificationOptions),
    // Some browsers have no badge; the reminder shows all the same.
    worker.navigator.setAppBadge?.(count).catch(() => {}),
  ]);
}

async function openInbox(worker: ServiceWorkerGlobalScope) {
  const [open] = await worker.clients.matchAll({ type: "window", includeUncontrolled: true });
  if (!open) {
    await worker.clients.openWindow(INBOX_ADDRESS);
    return;
  }
  open.postMessage(OPEN_INBOX);
  await open.focus();
}
