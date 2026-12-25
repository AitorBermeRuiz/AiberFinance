import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { ask, isOffline, NOT_SAVED, setBehind, useChange, useReturn } from "./connection.ts";
import type { paths } from "./schema.ts";

// Everything the web asks the service goes through this module: `useRead` to read and `write`
// to change. Addresses, bodies and answers are typed from the service's own description.

/** A path of the service as an address to ask: each {..._id} is a number, any other
 * {parameter} (a day) is text. */
type Address<Path> = Path extends `${infer Before}{${infer Name}}${infer After}`
  ? `${Before}${Name extends `${string}_id` ? number : string}${Address<After>}`
  : Path;
/** An address to read may carry a query, like ?category=Ocio. The query is not checked against
 * the parameters the service declares: a misspelt name compiles and is ignored. */
type Asked<Path extends string> = Address<Path> | `${Address<Path>}?${string}`;
type Method = "get" | "post" | "put" | "patch" | "delete";
type AddressOf<M extends Method> = {
  [Path in keyof paths]: paths[Path] extends Record<M, object>
    ? M extends "get"
      ? Asked<Path>
      : Address<Path>
    : never;
}[keyof paths];
type Operation<M extends Method, A> = {
  [Path in keyof paths]: A extends Asked<Path>
    ? paths[Path] extends Record<M, infer O>
      ? O
      : never
    : never;
}[keyof paths];
type Json<Content> = Content extends { content: { "application/json": infer T } } ? T : never;
type Answer<O> = O extends { responses: { 200: infer Content } } ? Json<Content> : never;
type Body<O> = O extends { requestBody: infer Content } ? [body: Json<Content>] : [];

// How long an answer is waited for. An answer that never came would otherwise leave a read
// reading and every change held, with nothing said.
const PATIENCE_MS = 15_000;
// The same for an upload of statements, which the service answers only once the AI has said what
// each new line is, up to 5 s a line. deploy/nginx.conf waits longer: raise both together.
const UPLOAD_PATIENCE_MS = 10 * 60_000;
// How long until what could not be read again is tried once more.
const BEHIND_MS = 5_000;

/** What a screen has of something it reads. The data exists only once it has arrived, and a
 * failed read carries the Spanish sentence to show. */
export type Read<T> =
  | { state: "reading" }
  | { state: "failed"; why: string }
  | { state: "read"; data: T };

/** Reads an address every time the returned function is called and shows the answer of the
 * newest call only: an older answer arriving late would bring back the past. `failed` is the
 * sentence to show when the service cannot be reached, refuses, does not answer JSON, or
 * takes too long. Asked to keep what is shown, a failure after a read leaves it, notes that it
 * is behind and tries again for as long as `isShown`. */
export function reader<A extends AddressOf<"get">>(
  address: A,
  failed: string,
  show: (read: Read<Answer<Operation<"get", A>>>) => void,
  isShown: () => boolean = () => true,
): (options?: { keepShown: boolean }) => Promise<void> {
  let newest = 0;
  let hasData = false;
  const read = async ({ keepShown } = { keepShown: false }): Promise<void> => {
    const mine = ++newest;
    const keeps = keepShown && hasData;
    const response = await ask(address, {
      signal: AbortSignal.timeout(PATIENCE_MS),
      // Only the service will do, however long it takes: the worker's copy is no newer.
      ...(keeps && { cache: "no-store" }),
    });
    const data = response?.ok ? await response.json().catch(() => null) : null;
    if (mine !== newest || !isShown()) return;
    setBehind(read, data === null && keeps);
    if (data === null && keeps) {
      setTimeout(() => {
        // Offline, it is read again when the connection returns.
        if (mine === newest && isShown() && !isOffline()) void read({ keepShown });
      }, BEHIND_MS);
      return;
    }
    hasData = data !== null;
    show(data === null ? { state: "failed", why: failed } : { state: "read", data });
  };
  return read;
}

/** What an address answers, read when the screen appears, when the connection comes back and when
 * an upload of statements ends,
 * and the function that reads it again. While it is read again the screen keeps what it had. */
export function useRead<A extends AddressOf<"get">>(
  address: A,
  failed: string,
): [read: Read<Answer<Operation<"get", A>>>, readAgain: () => Promise<void>] {
  const [read, setRead] = useState<Read<Answer<Operation<"get", A>>>>({ state: "reading" });
  // A late answer of an address the screen has moved off is dropped, as a late call's is.
  const current = useRef<A | null>(address);
  const readAgain = useMemo(
    () => reader(address, failed, setRead, () => current.current === address),
    [address, failed],
  );
  useEffect(() => {
    current.current = address;
    void readAgain();
    return () => {
      current.current = null;
      setBehind(readAgain, false);
    };
  }, [address, readAgain]);
  // Nobody asked for this one: its failure must not take away a form with what was typed in it.
  useReturn(() => void readAgain({ keepShown: true }));
  // Nor for this one: an upload lasts long enough to be waited for on any screen.
  useChange(
    useSyncExternalStore(watch, () => uploadsEnded),
    () => void readAgain({ keepShown: true }),
  );
  return [read, readAgain];
}

/** What the service made of a change, or the Spanish sentence that says why not. */
export type Written<T> = { made: T } | { refused: string };

/** An upload's sentences: for when the service refuses it without one of its own, and for when
 * it is not known how it ended, as the service may still have saved it. */
export type UploadFallback = { refused: string; unanswered: string };

// One change at a time across the whole web, whatever a button forgets to disable.
let writing = false;
// Whether that change is an upload, which may take minutes.
let uploading = false;
// How many uploads have ended, well or not.
let uploadsEnded = 0;
const watchers = new Set<() => void>();
function setWriting(now: boolean) {
  writing = now;
  for (const tell of watchers) tell();
}

/** Sends a change. Null when nothing was sent because another change is on its way: there is
 * then nothing to show. `fallback` is the sentence for when the service cannot be reached,
 * does not answer JSON, takes too long, or refuses without a sentence of its own; an upload
 * gives two, and is waited for much longer. With no connection it is refused here, whatever a
 * control forgets to disable: nothing waits to be sent. */
export async function write<
  M extends "POST" | "PUT" | "PATCH" | "DELETE",
  A extends AddressOf<Lowercase<M>>,
>(
  method: M,
  address: A,
  fallback: string | UploadFallback,
  ...body: Body<Operation<Lowercase<M>, A>>
): Promise<Written<Answer<Operation<Lowercase<M>, A>>> | null> {
  if (writing) return null;
  if (isOffline()) return { refused: NOT_SAVED };
  const isUpload = typeof fallback !== "string";
  const request = {
    method,
    signal: AbortSignal.timeout(isUpload ? UPLOAD_PATIENCE_MS : PATIENCE_MS),
    ...(body.length > 0 && {
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body[0]),
    }),
  };
  uploading = isUpload;
  setWriting(true);
  try {
    const response = await ask(address, request);
    const answer = await response?.json().catch(() => null);
    if (response?.ok && answer != null) return { made: answer };
    // The service refuses in a sentence; its framework's own validation, in a technical list.
    if (typeof answer?.detail === "string") return { refused: answer.detail };
    if (!isUpload) return { refused: fallback };
    // Only a 4xx says that nothing was saved: a proxy's 5xx may come while the service goes on.
    const isRefused = response !== null && response.status >= 400 && response.status < 500;
    return { refused: isRefused ? fallback.refused : fallback.unanswered };
  } finally {
    uploading = false;
    if (isUpload) uploadsEnded += 1;
    setWriting(false);
  }
}

/** Holds every change until the reads a change asked for have been shown: until then the
 * screen still offers what was there before it. To call as soon as `write` has answered. */
export async function whileReadAgain(...reads: Promise<void>[]): Promise<void> {
  setWriting(true);
  try {
    await Promise.all(reads);
  } finally {
    setWriting(false);
  }
}

const watch = (tell: () => void) => {
  watchers.add(tell);
  return () => watchers.delete(tell);
};

/** Whether a change is on its way, for a screen to say so by disabling its buttons. */
export function useWriting(): boolean {
  return useSyncExternalStore(watch, () => writing);
}

/** Whether that change is an upload, for the screens to say why their buttons stay disabled. */
export function useUploading(): boolean {
  return useSyncExternalStore(watch, () => uploading);
}
