import { formatCents } from "../format/cents.ts";
import { monthName } from "../format/month.ts";
import { budgetAddress, INBOX_ADDRESS } from "./copy.ts";

// The worker's part of the reminders: it shows each one that arrives, with the app closed too.
// There are two. The one of the Bandeja brings the number of things in it and nothing else, so a
// locked screen shows no amount and no name. The one of the last day of the month brings what is
// left over and the payments it counted, which the owner asked to read there.

export function followReminders(worker: ServiceWorkerGlobalScope) {
  worker.addEventListener("push", (event) => {
    event.waitUntil(remind(worker, readPush(event.data)));
  });
  worker.addEventListener("notificationclick", (event) => {
    event.notification.close();
    event.waitUntil(open(worker, event.notification.data ?? INBOX_ADDRESS));
  });
}

/** What the service sends of the surplus: SurplusReminder in its reminders/port.py. */
type Surplus = {
  month: string;
  surplus_cents: number;
  expected_cents: number;
  expected: string[];
  expected_more: number;
  statements_missing: boolean;
};

/** What is shown: `tag` names its kind, as one takes the place of the last of its own; `address`
 * is where it leads. */
type Shown = { tag: string; body: string; address: string; badge: number | null };

function readPush(data: PushMessageData | null): Shown {
  const inbox = { tag: "inbox", address: INBOX_ADDRESS };
  try {
    const { count, surplus } = data?.json() ?? {};
    if (surplus) {
      const address = budgetAddress(surplus.month);
      return { tag: "surplus", body: surplusText(surplus), address, badge: null };
    }
    if (Number.isInteger(count)) return { ...inbox, body: inboxText(count), badge: count };
  } catch {
    // Something else: it shows all the same.
  }
  return { ...inbox, body: "Hay algo en la Bandeja.", badge: null };
}

function inboxText(count: number): string {
  return count === 1
    ? "Te espera 1 cosa en la Bandeja."
    : `Te esperan ${count} cosas en la Bandeja.`;
}

function surplusText(surplus: Surplus): string {
  const sentences = [
    `Excedente de ${monthName(surplus.month)}: ${formatCents(surplus.surplus_cents)}.`,
  ];
  if (surplus.expected.length > 0) {
    const names = [...surplus.expected];
    if (surplus.expected_more > 0) names.push(`${surplus.expected_more} más`);
    const listed = new Intl.ListFormat("es-ES").format(names);
    sentences.push(`Ya descuenta ${formatCents(surplus.expected_cents)} por llegar: ${listed}.`);
  }
  if (surplus.statements_missing) {
    sentences.push("Puede cambiar: faltan cargos que solo trae el extracto.");
  }
  return sentences.join(" ");
}

/** Always shows something: a browser takes the permission away from an app that does not. */
async function remind(worker: ServiceWorkerGlobalScope, { tag, body, address, badge }: Shown) {
  await Promise.all([
    worker.registration.showNotification("AiberFinance", {
      body,
      icon: "/icon-192.png",
      data: address,
      // The new one takes the place of the last one, whose number is no longer true, and is
      // announced as if it were the first.
      tag,
      renotify: true,
    } as NotificationOptions),
    // Some browsers have no badge; the reminder shows all the same.
    badge === null ? null : worker.navigator.setAppBadge?.(badge).catch(() => {}),
  ]);
}

async function open(worker: ServiceWorkerGlobalScope, address: string) {
  const [page] = await worker.clients.matchAll({ type: "window", includeUncontrolled: true });
  if (!page) {
    await worker.clients.openWindow(address);
    return;
  }
  page.postMessage(address);
  await page.focus();
}
