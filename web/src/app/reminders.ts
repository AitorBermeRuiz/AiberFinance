import { useEffect, useRef } from "react";
import { useOffline } from "../api/connection.ts";
import { INBOX_ADDRESS, OPEN_INBOX } from "../offline/copy.ts";

/** Whether the app was opened from a reminder, which leads to the Bandeja. */
export const isOpenedByReminder = () =>
  window.location.pathname + window.location.search === INBOX_ADDRESS;

/** Goes to the Bandeja when a reminder is tapped with the app open. */
export function useReminderTaps(openInbox: () => void) {
  const latest = useRef(openInbox);
  latest.current = openInbox;
  useEffect(() => {
    // Once followed, a reload opens the app as always.
    if (isOpenedByReminder()) window.history.replaceState(null, "", "/");
    if (!("serviceWorker" in navigator)) return;
    const follow = (event: MessageEvent) => {
      if (event.data === OPEN_INBOX) latest.current();
    };
    navigator.serviceWorker.addEventListener("message", follow);
    return () => navigator.serviceWorker.removeEventListener("message", follow);
  }, []);
}

/** Keeps the number on the app's icon the same as the Bandeja's; null while it is not known. */
export function useBadge(count: number | null) {
  // The last kept number may be older than the last reminder's.
  const offline = useOffline();
  useEffect(() => {
    if (count === null || offline) return;
    // Some browsers have no badge, and some refuse one to an app that is not installed.
    navigator.setAppBadge?.(count).catch(() => {});
  }, [count, offline]);
}

/** Calls back each time the app comes back to the front, which on a phone is how it opens. */
export function useComeBack(callback: () => void) {
  const latest = useRef(callback);
  latest.current = callback;
  useEffect(() => {
    const follow = () => {
      if (!document.hidden) latest.current();
    };
    document.addEventListener("visibilitychange", follow);
    return () => document.removeEventListener("visibilitychange", follow);
  }, []);
}
