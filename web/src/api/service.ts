import { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { ask, isOffline, NOT_SAVED, setBehind, useChange, useReturn } from "./connection.ts";
import type { components, paths } from "./schema.ts";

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
export const BEHIND_MS = 5_000;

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
 * is behind and tries again for as long as `isShown`, unless the service refuses it for good, as
 * what no longer exists. Every call ends when the newest one does: whoever waits for an older one
 * neither goes on with the past still on screen nor waits for an answer nobody needs.
 * `fresh`: the worker's copy will not do, and a failure is shown. */
export function reader<A extends AddressOf<"get">>(
  address: A,
  failed: string,
  show: (read: Read<Answer<Operation<"get", A>>>) => void,
  isShown: () => boolean = () => true,
): (options?: { keepShown?: boolean; fresh?: boolean }) => Promise<void> {
  let newest = 0;
  // Ends every call still waiting.
  let waiting: (() => void)[] = [];
  let hasData = false;
  // Whether the newest read keeps what is shown. One sent before it answers keeps it too.
  let isKeeping = false;
  // The same of a fresh one: what replaces it must not bring the worker's copy instead.
  let isFresh = false;
  const readNow = async (
    keepShown: boolean,
    fresh: boolean,
    isNewest: () => boolean,
  ): Promise<void> => {
    isFresh ||= fresh;
    const keeps = hasData && (keepShown || (!isFresh && (isKeeping || isOffline())));
    isKeeping = keeps;
    const response = await ask(address, {
      signal: AbortSignal.timeout(PATIENCE_MS),
      // Only the service will do, however long it takes: the worker's copy is no newer.
      ...((keeps || isFresh) && { cache: "no-store" }),
    });
    const answer = await response?.json().catch(() => null);
    const data = response?.ok ? (answer ?? null) : null;
    if (!isNewest() || !isShown()) return;
    isKeeping = false;
    isFresh = false;
    // The service refuses in JSON; a page put in front, such as a login, does not.
    const status = response?.status ?? 0;
    const isRefused = status >= 400 && status < 500 && answer != null;
    const isBehind = data === null && keeps && !isRefused;
    setBehind(read, isBehind);
    if (isBehind) {
      setTimeout(() => {
        // Offline, it is read again when the connection returns.
        if (isNewest() && isShown() && !isOffline()) void read({ keepShown: true });
      }, BEHIND_MS);
      return;
    }
    hasData = data !== null;
    show(data === null ? { state: "failed", why: failed } : { state: "read", data });
  };
  const read = ({ keepShown = false, fresh = false } = {}): Promise<void> => {
    newest += 1;
    const mine = newest;
    const isNewest = () => newest === mine;
    return new Promise((resolve) => {
      waiting.push(resolve);
      void readNow(keepShown, fresh, isNewest).finally(() => {
        // An older one may still be on its way, for as long as it is waited for.
        if (!isNewest()) return;
        for (const end of waiting) end();
        waiting = [];
      });
    });
  };
  return read;
}

/** Reads an address when it is first given and each time the connection comes back or an upload
 * of statements ends, and gives the function that reads it again. `show` gets only answers of
 * the address given last. With null there is nothing to read yet. */
export function useReading<A extends AddressOf<"get">>(
  address: A | null,
  failed: string,
  show: (read: Read<Answer<Operation<"get", A>>>) => void,
): () => Promise<void> {
  // A late answer of an address the screen has moved off is dropped, as a late call's is, also
  // when it has come back to that address since: it has another reader.
  const current = useRef<ReturnType<typeof reader>>(undefined);
  const latest = useRef(show);
  latest.current = show;
  // Lets changes go: once the read that holds them answers, or nobody waits for it any more.
  const release = useRef(() => {});
  const readAgain = useMemo(() => {
    if (address === null) return async () => {};
    const mine: ReturnType<typeof reader> = reader(
      address,
      failed,
      (read) => latest.current(read),
      () => current.current === mine,
    );
    return mine;
  }, [address, failed]);
  useEffect(() => {
    current.current = readAgain;
    void readAgain();
    return () => {
      current.current = undefined;
      setBehind(readAgain, false);
      release.current();
    };
  }, [readAgain]);
  // Nobody asked for this one: its failure must not take away a form with what was typed in it.
  const readUnasked = () => {
    release.current();
    const mine = holdChanges();
    release.current = mine;
    void readAgain({ keepShown: true }).then(mine);
  };
  useReturn(readUnasked);
  // An upload lasts long enough to be waited for on any screen.
  useChange(
    useSyncExternalStore(watch, () => uploadsEnded),
    readUnasked,
  );
  return readAgain;
}

/** What an address answers, read as `useReading` does, and the function that reads it again.
 * While it is read again the screen keeps what it had. */
export function useRead<A extends AddressOf<"get">>(
  address: A,
  failed: string,
): [read: Read<Answer<Operation<"get", A>>>, readAgain: () => Promise<void>] {
  const [read, setRead] = useState<Read<Answer<Operation<"get", A>>>>({ state: "reading" });
  return [read, useReading(address, failed, setRead)];
}

/** As `useRead`, for an address that changes on the screen: another one, or the same one picked
 * again, starts blank. With null it stays reading. */
export function useReadAnew<A extends AddressOf<"get">>(
  address: A | null,
  failed: string,
): [read: Read<Answer<Operation<"get", A>>>, readAgain: () => Promise<void>] {
  type Shown = Read<Answer<Operation<"get", A>>>;
  const [shown, setShown] = useState<{ by: unknown; read: Shown } | null>(null);
  // By its reader and not its address, which the owner can leave and come back to.
  const by = useRef<unknown>(undefined);
  const readAgain = useReading(address, failed, (read) => setShown({ by: by.current, read }));
  by.current = readAgain;
  return [shown?.by === readAgain ? shown.read : { state: "reading" }, readAgain];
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
// When the last upload started and ended, for its seconds.
let uploadStarted = 0;
let uploadEnded = 0;
// How many uploads have ended, well or not.
let uploadsEnded = 0;
// How many reads that nobody asked for (the connection returned, an upload ended) have not answered.
let returning = 0;
const watchers = new Set<() => void>();
const watch = (tell: () => void) => {
  watchers.add(tell);
  return () => watchers.delete(tell);
};
const tellAll = () => {
  for (const tell of watchers) tell();
};
function setWriting(now: boolean) {
  writing = now;
  tellAll();
}

const READING = "No se ha guardado: la pantalla se estaba actualizando. Inténtalo otra vez.";

/** Holds every change until what it returns is called: while a read that nobody asked for has not
 * answered, what is on screen may have changed meanwhile. */
function holdChanges(): () => void {
  let held = true;
  returning += 1;
  tellAll();
  return () => {
    if (!held) return;
    held = false;
    returning -= 1;
    tellAll();
  };
}

/** Sends a change. Null when nothing was sent because another change is on its way: there is
 * then nothing to show. `fallback` is the sentence for when the service cannot be reached,
 * does not answer JSON, takes too long, or refuses without a sentence of its own; an upload
 * gives two, and is waited for much longer. With no connection, or until the screen is read again
 * as it returns or as an upload ends, it is refused here, whatever a control forgets to disable:
 * nothing waits to be sent. */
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
  if (returning > 0) return { refused: READING };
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
  if (isUpload) uploadStarted = Date.now();
  setWriting(true);
  try {
    const response = await ask(address, request);
    const answer = await response?.json().catch(() => null);
    if (response?.ok && answer != null) return { made: answer };
    if (answer == null && body[0]) noteUnanswered(body[0]);
    // The service refuses in a sentence; its framework's own validation, in a technical list.
    if (typeof answer?.detail === "string") return { refused: answer.detail };
    if (!isUpload) return { refused: fallback };
    // Only a 4xx says that nothing was saved: a proxy's 5xx may come while the service goes on.
    const isRefused = response !== null && response.status >= 400 && response.status < 500;
    return { refused: isRefused ? fallback.refused : fallback.unanswered };
  } finally {
    uploading = false;
    if (isUpload) {
      uploadEnded = Date.now();
      uploadsEnded += 1;
    }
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

// What each form's patch starts from, and the fields sent from there that no answer came for.
const patchedFrom = new WeakMap<object, object>();
const unanswered = new WeakMap<object, Set<string>>();

/** The fields of a form to send: those that differ from what it opened with, so the others keep
 * what was changed on another device since, and those that may have been saved before although
 * no answer came. */
export function changedFrom<T extends object>(before: { [K in keyof T]?: unknown }, now: T) {
  const fields = Object.entries(now).filter(
    ([key, value]) => value !== before[key as keyof T] || unanswered.get(before)?.has(key),
  );
  const patch = Object.fromEntries(fields) as Partial<T>;
  patchedFrom.set(patch, before);
  return patch;
}

function noteUnanswered(patch: object) {
  const before = patchedFrom.get(patch);
  if (before === undefined) return;
  const fields = unanswered.get(before) ?? new Set();
  unanswered.set(before, new Set([...fields, ...Object.keys(patch)]));
}

/** Whether changes are held, for a screen to say so by disabling its buttons. */
export function useWriting(): boolean {
  return useSyncExternalStore(watch, () => writing || returning > 0);
}

/** Whether a change is on its way, for what is read again after each one. */
export function useSending(): boolean {
  return useSyncExternalStore(watch, () => writing);
}

/** Whether the change on its way is an upload, for the screens to say why their buttons stay
 * disabled. */
export function useUploading(): boolean {
  return useSyncExternalStore(watch, () => uploading);
}

/** The seconds the upload on its way has taken so far, or the last one took. */
export function uploadSeconds(): number {
  return Math.round(((uploading ? Date.now() : uploadEnded) - uploadStarted) / 1000);
}

// How often the steps of an upload are asked for: often enough to look alive.
const STEPS_MS = 400;

/** The steps of the upload on its way, asked for again and again while there is one; none until
 * the service has it. When they cannot be read the last ones stay: they only inform, and the
 * upload's own answer says how it ends. */
export function useUploadSteps(): components["schemas"]["FileSteps"][] {
  const uploading = useUploading();
  const [files, setFiles] = useState<components["schemas"]["FileSteps"][]>([]);
  // Before the screen is painted, so the steps of the upload before are never shown as this one's.
  useLayoutEffect(() => {
    if (!uploading) return;
    setFiles([]);
    let next: ReturnType<typeof setTimeout>;
    let ended = false;
    const read = reader(
      "/api/statements/under-way",
      "",
      // Empty once it ends, a moment before its answer arrives.
      (now) => now.state === "read" && now.data.files.length > 0 && setFiles(now.data.files),
      () => !ended,
    );
    const follow = async () => {
      // Offline, what brings the connection back is asked elsewhere.
      if (!isOffline()) await read({ fresh: true });
      if (!ended) next = setTimeout(follow, STEPS_MS);
    };
    void follow();
    return () => {
      ended = true;
      clearTimeout(next);
    };
  }, [uploading]);
  return files;
}
