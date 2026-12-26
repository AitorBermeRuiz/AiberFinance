import type { components, paths } from "../api/schema.ts";
import {
  APP_HEADER,
  COPY_HEADER,
  isUnreachable,
  KEEP_AGAIN,
  NO_COPY_HEADER,
  WANTS_COPY_HEADER,
} from "./copy.ts";
import { followReminders } from "./reminders.ts";

// The service worker: it opens the app with no connection, on the last data the service gave.
// With a connection the network always goes first, so a deploy shows on the next load. Changes
// are never touched here: they reach the service or fail, and nothing is queued.

/** The app's files and a name of their contents, written in by build/offline-worker.ts. */
declare const SHELL_FILES: string[];
declare const SHELL_VERSION: string;

const worker = self as unknown as ServiceWorkerGlobalScope;

// Both of one version: a new app may not understand the data an older one kept.
const SHELL = `shell-${SHELL_VERSION}`;
const dataOf = (shell: string) => shell.replace("shell-", "data-");
const DATA = dataOf(SHELL);
/** The cache that holds only the name of the version in use. */
const IN_USE = "in-use";

/** How long the page is waited for before the kept one opens: they are the same app. */
const PAGE_PATIENCE_MS = 3_000;
/** How long an answer is waited for before the service counts as out of reach, less than the page
 * waits (src/api/service.ts). Far more than a busy service takes: calling it out of reach shows
 * old data and stops every change. */
const PATIENCE_MS = 10_000;
/** The same once it is out of reach, so each screen does not wait as long again. */
const NO_PATIENCE_MS = 2_000;
/** When a request is given up, copy or not: with a network that drops it, it would wait for good
 * and hold the ones after it. */
const GIVE_UP_MS = 15_000;
/** The answers kept besides the ones the screens open on; the ones kept longest ago go first. */
const MOST_OTHERS = 100;

// What each screen reads as it opens. A screen that reads something new adds it here, or it
// opens empty offline: the end-to-end test of the offline opening goes through every screen.
const SCREENS_READ = [
  "/api/inbox",
  "/api/categories",
  "/api/budget/year",
  "/api/net-worth",
  "/api/accounts",
  "/api/changes",
  "/api/reconciliation",
  "/api/statements",
  "/api/recurring",
  "/api/rules",
  "/api/reminders",
] as const satisfies (keyof paths)[];

followReminders(worker);

worker.addEventListener("install", (event) => {
  event.waitUntil(install());
});

async function install() {
  const shell = await caches.open(SHELL);
  // Past the browser's own cache, which may still hold the version before.
  await shell.addAll(
    SHELL_FILES.map(
      (file) => new Request(file, { cache: "reload", signal: AbortSignal.timeout(PATIENCE_MS) }),
    ),
  );
  await keepEveryScreen();
  await worker.skipWaiting();
}

worker.addEventListener("activate", (event) => {
  event.waitUntil(activate());
});

async function activate() {
  const inUse = await caches.open(IN_USE);
  const before = await (await inUse.match("/"))?.text();
  // The same when only the worker changed: what the version before it left still stays.
  if (before !== SHELL) {
    // The version before stays too: a page of it may still be open.
    const wanted = [IN_USE, SHELL, DATA, ...(before ? [before, dataOf(before)] : [])];
    for (const name of await caches.keys()) {
      if (!wanted.includes(name)) await caches.delete(name);
    }
    await inUse.put("/", new Response(SHELL));
  }
  await worker.clients.claim();
}

worker.addEventListener("message", (event) => {
  if (event.data === KEEP_AGAIN) event.waitUntil(keepAgain());
});

// One round at a time; asked for during one, another follows, as that one may have read before
// the change.
let round: Promise<void> | null = null;
let askedAgain = false;
function keepAgain(): Promise<void> {
  askedAgain = true;
  round ??= (async () => {
    while (askedAgain) {
      askedAgain = false;
      // Out of reach: what was kept stays.
      await keepEveryScreen().catch(() => {});
    }
    round = null;
  })();
  return round;
}

// How many addresses in a row could not be asked.
let missed = 0;

/** Keeps what every screen reads as it opens. An address that is refused or fails is left as it
 * was; two in a row that fail mean that the service is not there, and it throws. One after
 * another, to leave room for the page's own. */
async function keepEveryScreen() {
  missed = 0;
  for (const address of SCREENS_READ) await keepFresh(address);
  // Movimientos opens on this month, which may be the next one by the time it opens offline.
  const budget = await keepFresh<components["schemas"]["Budget"]>("/api/budget");
  if (budget) {
    await keepFresh(`/api/movements?month=${budget.month}`);
    await keepFresh(`/api/movements?month=${nextMonth(budget.month)}`);
  }
  // The Summary leads to the Cuadre of the month it shows.
  const summary = await keepFresh<components["schemas"]["Summary"]>("/api/summary");
  if (summary) await keepFresh(`/api/reconciliation?month=${summary.reconciliation.month}`);
  const assets = await keepFresh<components["schemas"]["Assets"]>("/api/assets");
  // The flat, as the Piso screen finds it.
  const flat = assets?.assets.find((asset) => asset.fixed);
  if (!flat) return;
  for (const view of ["month", "year", "return"]) {
    await keepFresh(`/api/assets/${flat.id}/${view}`);
  }
}

/** "2026-12" → "2027-01". */
function nextMonth(month: string): string {
  const [year = 0, number = 0] = month.split("-").map(Number);
  return new Date(Date.UTC(year, number)).toISOString().slice(0, 7);
}

async function keepFresh<T>(address: string): Promise<T | null> {
  try {
    const answer = await keepAnswer<T>(address);
    missed = 0;
    return answer;
  } catch (error) {
    missed += 1;
    if (missed > 1) throw error;
    return null;
  }
}

async function keepAnswer<T>(address: string): Promise<T | null> {
  const turn = nextTurn();
  const response = await fetch(address, { signal: AbortSignal.timeout(PATIENCE_MS) });
  if (isUnreachable(response)) throw new Error("The service is out of reach.");
  if (!response.ok) return null;
  if (!isData(response)) throw new Error("Something else answered for the service.");
  await keep(DATA, address, response.clone(), turn);
  return response.json();
}

/** Whether it is the service's data, and not the page of a proxy that asks for a login. */
function isData(response: Response): boolean {
  const type = response.headers.get("Content-Type") ?? "";
  return response.ok && !response.redirected && type.startsWith("application/json");
}

// The order the answers were asked for in: one asked for before another and arriving after it
// would bring back the past, as in reader() of src/api/service.ts.
let turns = 0;
const nextTurn = () => ++turns;
const keptTurns = new Map<string, number>();
let keeping: Promise<void> = Promise.resolve();

/** Keeps an answer, unless one asked for later is kept already. One at a time, so the turn seen
 * is that of what is kept. */
function keep(cache: string, address: string, response: Response, turn: number): Promise<void> {
  const kept = keeping.then(async () => {
    const { href } = new URL(address, worker.location.origin);
    const place = `${cache} ${href}`;
    if ((keptTurns.get(place) ?? 0) > turn) return;
    await store(cache, href, response);
    keptTurns.set(place, turn);
  });
  keeping = kept.catch(() => {});
  return kept;
}

async function store(cache: string, address: string, response: Response) {
  const data = await caches.open(cache);
  await data.put(address, response);
  // Put again, an answer moves to the end: the first ones are the ones kept longest ago.
  const others = (await data.keys()).filter(({ url }) => !opensAScreen(new URL(url)));
  for (const old of others.slice(0, Math.max(0, others.length - MOST_OTHERS))) {
    await data.delete(old);
  }
}

/** Whether a screen opens on this address, or could: those have no query, except Movimientos and
 * the Cuadre, which open on a month. The rest are searches, months gone through and single
 * movements. */
function opensAScreen({ pathname, search }: URL): boolean {
  if (pathname === "/api/movements" || pathname === "/api/reconciliation") {
    return search === "" || /^\?month=[\d-]+$/.test(search);
  }
  return search === "" && !pathname.startsWith("/api/movements/");
}

worker.addEventListener("fetch", (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== "GET" || origin !== worker.location.origin) return;
  if (pathname.startsWith("/api/")) {
    if (request.mode !== "navigate") answerData(event);
  } else if (request.mode === "navigate") event.respondWith(openApp(request));
  else if (SHELL_FILES.includes(pathname)) event.respondWith(appFile(request));
});

/** The newest page, so a deploy shows on the next load; the kept one when it does not come. */
async function openApp(request: Request): Promise<Response> {
  // Past the browser's own cache, which may still hold the page of the version before.
  const fresh = fetch(request, { cache: "no-cache", signal: AbortSignal.timeout(GIVE_UP_MS) });
  const response = await soon(fresh, PAGE_PATIENCE_MS);
  // Also a redirect, to the login a proxy in front may ask for.
  if (response && !isUnreachable(response) && (await canOpen(response))) return response;
  return (await caches.match("/", { cacheName: SHELL })) ?? fresh;
}

/** Whether the files that a page loads arrive too: with a new version's page and not its script,
 * the app would open blank. They stay in the browser's cache for the page. */
async function canOpen(page: Response): Promise<boolean> {
  try {
    const html = await page.clone().text();
    const files = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map(
      ([, file = ""]) => file,
    );
    const signal = AbortSignal.timeout(PATIENCE_MS);
    const arrived = files
      .filter((file) => !SHELL_FILES.includes(file))
      .map(async (file) => {
        const response = await fetch(file, { signal });
        await response.arrayBuffer();
        return response.ok;
      });
    return (await Promise.all(arrived)).every(Boolean);
  } catch {
    return false;
  }
}

/** A file of this version, whose name changes with its contents. */
async function appFile(request: Request): Promise<Response> {
  return (await caches.match(request.url, { cacheName: SHELL })) ?? fetch(request);
}

/** Where the data of the version of the app that asks is kept: around a deploy, a page may run
 * under the worker of another version. Null when nothing is kept for it. */
async function dataFor(request: Request): Promise<string | null> {
  const app = request.headers.get(APP_HEADER);
  if (app === null || SHELL_FILES.includes(app)) return DATA;
  for (const name of await caches.keys()) {
    if (name.startsWith("shell-") && (await caches.match(app, { cacheName: name }))) {
      return dataOf(name);
    }
  }
  return null;
}

// Whether the last answer waited for did not come. One that comes late says it is not so.
let outOfReach = false;
// The turn of the last request known to have reached the service.
let lastReached = 0;

/** The service's answer, kept for later; the copy, marked as one, when it does not come. */
function answerData(event: FetchEvent) {
  const { url } = event.request;
  const turn = nextTurn();
  const fresh = fetch(event.request, { signal: AbortSignal.timeout(GIVE_UP_MS) }).then(
    async (response) => {
      await response.clone().arrayBuffer(); // Cut off half way, or stuck, it is no answer.
      if (!isUnreachable(response)) {
        outOfReach = false;
        lastReached = Math.max(lastReached, turn);
      }
      return response;
    },
  );
  // Copied before the page reads the answer, which can be read only once.
  const toKeep = fresh.then((response) => (isData(response) ? response.clone() : null));
  const kept = dataFor(event.request);
  event.waitUntil(
    Promise.all([toKeep, kept])
      .then(([copy, cache]) => (copy && cache ? keep(cache, url, copy, turn) : undefined))
      .catch(() => {}),
  );
  // The page asks whether the service is back: only the service can say.
  if (event.request.headers.has(NO_COPY_HEADER)) return event.respondWith(fresh);
  event.respondWith(
    (async () => {
      const wantsCopy = event.request.headers.has(WANTS_COPY_HEADER);
      const patience = wantsCopy ? 0 : outOfReach ? NO_PATIENCE_MS : PATIENCE_MS;
      let hasFailed = false;
      fresh.catch(() => {
        hasFailed = true;
      });
      const response = await soon(fresh, patience);
      // The page gave it up, as when it closes: that says nothing of the service.
      if (event.request.signal.aborted) return fresh;
      if (response && !isUnreachable(response)) return response;
      // One asked for later was answered: only this address fails or is slow, so its own answer is
      // the one to give.
      if (lastReached > turn) return fresh;
      outOfReach = true;
      const cacheName = await kept;
      const copy = cacheName && (await caches.match(url, { cacheName, ignoreVary: true }));
      if (!copy) return fresh;
      const headers = new Headers(copy.headers);
      headers.set(COPY_HEADER, hasFailed || response ? "failed" : "late");
      return new Response(copy.body, { headers });
    })(),
  );
}

/** The answer, or null when it fails or takes longer than there is patience for. */
function soon(answer: Promise<Response>, patience: number): Promise<Response | null> {
  return Promise.race([
    answer.catch(() => null),
    new Promise<null>((resolve) => setTimeout(resolve, patience, null)),
  ]);
}
