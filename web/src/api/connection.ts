import { useEffect, useRef, useSyncExternalStore } from "react";
import {
  APP_HEADER,
  COPY_HEADER,
  isUnreachable,
  NO_COPY_HEADER,
  WANTS_COPY_HEADER,
} from "../offline/copy.ts";

// Whether the service can be reached. The answers say it, not only the browser: the phone can be
// on a network while the private one the service lives in is down.

/** What a control that writes says while it cannot. */
export const NEEDS_CONNECTION = "Sin conexión: para cambiar algo hace falta conexión.";
/** Why a change was refused with no connection. Still true once it is back, as it stays on screen. */
export const NOT_SAVED = "No se ha guardado: no había conexión.";

// How long until the service is tried again: soon at first, as a phone that wakes up or finds a
// network often fails its first request, then twice as long each time, up to the longest.
const FIRST_TRY_MS = 1_000;
const LONGEST_TRY_MS = 8_000;

let watching = false;
let offline = false;
// How many times the connection has come back.
let returns = 0;
let nextTry: ReturnType<typeof setTimeout> | undefined;
let wait = FIRST_TRY_MS;
const watchers = new Set<() => void>();
const tellAll = () => {
  for (const tell of watchers) tell();
};

function lost() {
  // Unwatched, nothing would find out that it is back, and every change would stay refused.
  if (offline || !watching) return;
  offline = true;
  wait = FIRST_TRY_MS;
  nextTry = setTimeout(tryAgain, wait);
  tellAll();
}

function back() {
  if (!offline) return;
  offline = false;
  returns += 1;
  clearTimeout(nextTry);
  tellAll();
}

// The request that finds out whether the service is there.
let probe: object | null = null;
let asking: Promise<void> | null = null;

/** Finds out whether the service is there, and notes it. One at a time, for all who ask. */
function askWhetherItIsThere(): Promise<void> {
  asking ??= (async () => {
    const before = lastReached;
    // no-store: only the service may answer, however long it takes, as ask() tells the worker.
    const signal = AbortSignal.timeout(LONGEST_TRY_MS);
    const request = { cache: "no-store" as const, signal };
    probe = request;
    const answer = await ask("/api/accounts", request);
    // Also when it only takes too long, as with a network that drops what is sent.
    if (answer === null && lastReached === before) lost();
    asking = null;
  })();
  return asking;
}

async function tryAgain() {
  if (!offline) return;
  clearTimeout(nextTry);
  await askWhetherItIsThere();
  if (!offline) return;
  clearTimeout(nextTry);
  nextTry = setTimeout(tryAgain, wait);
  wait = Math.min(2 * wait, LONGEST_TRY_MS);
}

/** Something changed that may bring it back: tries now, and soon after. */
function hope() {
  wait = FIRST_TRY_MS;
  void tryAgain();
}

/** Starts following the connection. To call once, as the app starts. */
export function watchConnection() {
  watching = true;
  if (!navigator.onLine) lost();
  window.addEventListener("offline", () => {
    lostAfter = sent;
    lost();
  });
  window.addEventListener("online", hope);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) hope();
  });
}

// This version of the app, as its service worker lists it.
const APP = new URL(import.meta.url).pathname;

// Requests in the order they were sent, and the last of them known to have reached the service.
let sent = 0;
let lastReached = 0;
// The last one sent before the browser lost its network: its answer does not say that it is back.
let lostAfter = 0;

/** Asks the service and notes whether it was reached. Null when no answer came. */
export async function ask(
  address: string,
  request: RequestInit & { headers?: Record<string, string> },
  isSecondTry = false,
): Promise<Response | null> {
  const mine = ++sent;
  const asked = {
    ...request,
    headers: {
      ...request.headers,
      [APP_HEADER]: APP,
      ...(request.cache === "no-store" && { [NO_COPY_HEADER]: "1" }),
    },
  };
  let response: Response | null = null;
  let isLate = false;
  try {
    const answer = await fetch(address, asked);
    await answer.clone().arrayBuffer(); // Cut off half way, it is no answer.
    response = answer;
  } catch (error) {
    isLate = error instanceof DOMException && error.name === "TimeoutError";
  }
  if (response && !response.headers.has(COPY_HEADER) && !isUnreachable(response)) {
    lastReached = Math.max(lastReached, mine);
    if (mine > lostAfter) back();
    return response;
  }
  // Unwatched, there is nobody to tell and no copy to ask for.
  if (!watching) return response;
  const isNewest = mine > lastReached;
  const isRead = request.method === undefined && request !== probe;
  // Late, and with no copy to show instead: the service may only be slow, so changes stay open.
  if (isNewest && isLate) return null;
  // The worker has already waited long enough for this copy to show at once.
  if (isNewest && (!isRead || response?.headers.get(COPY_HEADER) === "late")) {
    lost();
    return response;
  }
  // A change is never sent twice.
  if (!isRead) return null;
  // Only this address may fail, or the connection may be gone. A copy shown with no notice would
  // pass for what there is now.
  if (!offline || !isNewest) await askWhetherItIsThere();
  if (offline && response?.headers.has(COPY_HEADER)) return response;
  // What wants no copy is asked again by whoever sent it.
  if (request.cache === "no-store") return null;
  const signal = AbortSignal.timeout(LONGEST_TRY_MS);
  // A phone that wakes up often fails its first request and not the next.
  if (!offline) return isSecondTry ? null : ask(address, { ...request, signal }, true);
  const headers = { ...asked.headers, [WANTS_COPY_HEADER]: "1" };
  return fetch(address, { headers, signal }).catch(() => null);
}

export const isOffline = () => offline;

const watch = (tell: () => void) => {
  watchers.add(tell);
  return () => watchers.delete(tell);
};

/** Whether the service is out of reach, and what is on screen is the last that was kept. */
export function useOffline(): boolean {
  return useSyncExternalStore(watch, isOffline);
}

// The readers whose data on screen could not be read again when the connection returned.
const behind = new Set<object>();

/** Notes whether what a reader shows is from before the connection returned. */
export function setBehind(reader: object, isBehind: boolean) {
  if (behind.has(reader) === isBehind) return;
  if (isBehind) behind.add(reader);
  else behind.delete(reader);
  tellAll();
}

/** Whether anything on screen is from before the connection returned. */
export function useBehind(): boolean {
  return useSyncExternalStore(watch, () => behind.size > 0);
}

/** Calls back each time the connection returns, for what is shown to be read again. */
export function useReturn(callback: () => void) {
  useChange(
    useSyncExternalStore(watch, () => returns),
    callback,
  );
}

/** Calls back each time `now` is another one than before, never as the screen appears. */
export function useChange(now: number, callback: () => void) {
  const seen = useRef(now);
  const latest = useRef(callback);
  latest.current = callback;
  useEffect(() => {
    if (seen.current === now) return;
    seen.current = now;
    latest.current();
  }, [now]);
}
