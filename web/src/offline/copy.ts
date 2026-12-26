// What the page and its service worker agree on.

/** The header on an answer that is the kept copy, not the service's: "failed" when the service
 * could not be asked, "late" when it took too long. */
export const COPY_HEADER = "X-Offline-Copy";

/** The header that says which version of the app asks: the address of its script, whose name
 * changes with its contents. */
export const APP_HEADER = "X-App-Script";

/** The page's message asking the worker to keep every screen's data again. */
export const KEEP_AGAIN = "keep-again";

/** Whether a proxy on the way answered that it could not reach the service. */
export const isUnreachable = (response: Response) => [502, 503, 504].includes(response.status);

/** The header of a request that wants the copy at once: the service was just found missing. */
export const WANTS_COPY_HEADER = "X-Wants-Copy";

/** The header of a request that only the service can answer, however long it takes. Said here and
 * not only by `cache: "no-store"`, which the browser changes when its cache is turned off. */
export const NO_COPY_HEADER = "X-No-Copy";

/** Where a tapped reminder leads: the address that opens the app there, and the worker's message
 * to one already open. */
export const INBOX_ADDRESS = "/?abrir=bandeja";
const BUDGET_ADDRESS = "/?abrir=presupuesto&mes=";
/** The Presupuesto at a month, 'YYYY-MM'. */
export const budgetAddress = (month: string) => BUDGET_ADDRESS + month;

/** The screen that one of those addresses opens; null for any other. */
export function screenAt(address: unknown): { screen: "inbox" | "budget"; month: string } | null {
  if (address === INBOX_ADDRESS) return { screen: "inbox", month: "" };
  if (typeof address !== "string" || !address.startsWith(BUDGET_ADDRESS)) return null;
  const month = address.slice(BUDGET_ADDRESS.length);
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(month) ? { screen: "budget", month } : null;
}
