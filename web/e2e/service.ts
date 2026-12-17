import { type APIRequestContext, expect, type Page } from "@playwright/test";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
export const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(new Date());

/** Today in Madrid at time ("23:58"), as a notice's arrival: a notice with no date of its own,
 * like a Bizum, is dated then. A payment is proposed from the expenses before it. */
export function todayAt(time: string) {
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(new Date());
  return `${day}T${time}:00`;
}

/** Captures a card purchase of today from a made-up notice in the exact shape Openbank sends;
 * card **0000 is the demo debit card. Answers the movement's id. */
export async function capturePurchase(
  request: APIRequestContext,
  merchant: string,
  paid: string,
  time = "00:00",
) {
  return captureNotice(
    request,
    `Openbank info: pago con tu tarjeta **0000 el ${today} ${time} por ${paid} EUR en ${merchant}.`,
  );
}

/** Captures a made-up notice in the exact shape Openbank sends, arrived at receivedAt (see
 * todayAt) or now. Answers the movement's id. */
export async function captureNotice(
  request: APIRequestContext,
  notice: string,
  receivedAt?: string,
) {
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: notice, received_at: receivedAt },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  const body = await answer.json();
  expect(body).toMatchObject({ status: "created" });
  return body.movement_id as number;
}

/** Holds what the page asks at `url` until the test calls release(), so the test decides what
 * happens while the service has not answered; nothing waits on a timer. asked: how many
 * requests the page has sent there. */
export async function hold(page: Page, url: string) {
  const held = { asked: 0, release: () => {} };
  const released = new Promise<void>((resolve) => {
    held.release = resolve;
  });
  await page.route(url, async (route) => {
    held.asked += 1;
    await released;
    await route.continue();
  });
  return held;
}

/** Opens the app, which starts on the Summary, and moves to the inbox. */
export async function openInbox(page: Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();
}
