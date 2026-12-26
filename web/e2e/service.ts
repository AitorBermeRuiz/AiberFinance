import { type APIRequestContext, expect, type Page } from "@playwright/test";
import { NOW } from "./test.ts";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
export const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(NOW);

/** A demo amount under 1.000 € as the screens write it, from its cents. The demo's
 * round caps also happen to be real amounts, which the pre-commit refuses written out. */
export const euros = (cents: number) => `${(cents / 100).toFixed(2).replace(".", ",")} €`;

/** Today in Madrid at time ("23:58"), as a notice's arrival: a notice with no date of its own,
 * like a Bizum, is dated then. A payment is proposed from the expenses before it. */
export function todayAt(time: string) {
  const day = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(NOW);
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
 * happens while the service has not answered; nothing waits on a timer. Given a method, the
 * other ones pass. asked: how many requests the page has sent there. */
export async function hold(page: Page, url: string, method?: string) {
  const held = { asked: 0, release: () => {} };
  const released = new Promise<void>((resolve) => {
    held.release = resolve;
  });
  await page.route(url, async (route) => {
    if (method && route.request().method() !== method) return route.continue();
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

/** Moves to Ajustes and opens one of its tabs, each a screen used now and then. */
export async function openSettings(
  page: Page,
  tab: "Categorías" | "Recurrentes" | "Reglas" | "Cuentas y tarjetas" | "Recordatorios",
) {
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Ajustes" })
    .click();
  await page
    .getByRole("group", { name: "Ajustes" })
    .getByRole("button", { name: tab, exact: true })
    .click();
}

/** Today in Madrid as a statement writes it ("08/12/2026"). */
export const statementDay = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(
  NOW,
);

/** A made-up Openbank account statement in the exact shape the bank exports it, abridged: an
 * HTML table with an .xls extension in ISO-8859-1, downloaded today, with one line of today per
 * [text, amount] given (none is a file without movements). */
export function openbankAccountFile(...lines: [text: string, amount: string][]): Buffer {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom" align="center"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  const rows = lines.map(
    ([text, amount]) =>
      `<tr><td id="TDSeparadorInicial" />${cell(statementDay)}${cell(statementDay)}${cell(text.padEnd(100))}${cell(amount)}${cell("1.234,56")}</tr>`,
  );
  return Buffer.from(
    `<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="es" lang="es"><head><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" /></head><body><table>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedRight"><font id="CabeceraFechaDescarga">Fecha de descarga: <b>${statementDay} 9:30h</b></font></td></tr>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft">Titular:</td><td><b>LÓPEZ GARCÍA ANA</b></td></tr>` +
      `<tr>${header}</tr>${rows.join("")}</table></body></html>`,
    "latin1",
  );
}
