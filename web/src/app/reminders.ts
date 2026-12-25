import { useEffect, useRef } from "react";
import { useOffline } from "../api/connection.ts";
import { screenAt } from "../offline/copy.ts";

type Reminded = NonNullable<ReturnType<typeof screenAt>>;

/** Where the reminder that opened the app leads; null when none did. */
export const openedByReminder = () => screenAt(window.location.pathname + window.location.search);

/** Goes where a reminder leads when it is tapped with the app open. */
export function useReminderTaps(goTo: (reminded: Reminded) => void) {
  const latest = useRef(goTo);
  latest.current = goTo;
  useEffect(() => {
    // Once followed, a reload opens the app as always.
    if (openedByReminder()) window.history.replaceState(null, "", "/");
    if (!("serviceWorker" in navigator)) return;
    const follow = (event: MessageEvent) => {
      const reminded = screenAt(event.data);
      if (reminded) latest.current(reminded);
    };
    navigator.serviceWorker.addEventListener("message", follow);
    return () => navigator.serviceWorker.removeEventListener("message", follow);
  }, []);
}

/** Keeps the number on the app's icon the same as the Bandeja's, given as it was last read; null
 * while it is not known. Set again on every read, whatever its number: a reminder may have left
 * another one on the icon since. */
export function useBadge(inbox: { count: number } | null) {
  // The last kept number may be older than the last reminder's.
  const offline = useOffline();
  useEffect(() => {
    if (inbox === null || offline) return;
    // Some browsers have no badge, and some refuse one to an app that is not installed.
    navigator.setAppBadge?.(inbox.count).catch(() => {});
  }, [inbox, offline]);
}

// How long a phone that wakes up is given to find its network: asked at once, the service would
// often seem out of reach, and the whole app would say so for a moment.
const WAKE_UP_MS = 1_000;

/** Calls back each time the app comes back to the front, which on a phone is how it opens. */
export function useComeBack(callback: () => void) {
  const latest = useRef(callback);
  latest.current = callback;
  useEffect(() => {
    let awake: ReturnType<typeof setTimeout> | undefined;
    const follow = () => {
      clearTimeout(awake);
      if (!document.hidden) awake = setTimeout(() => latest.current(), WAKE_UP_MS);
    };
    document.addEventListener("visibilitychange", follow);
    return () => {
      clearTimeout(awake);
      document.removeEventListener("visibilitychange", follow);
    };
  }, []);
}
