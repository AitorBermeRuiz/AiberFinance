import { KEEP_AGAIN } from "./copy.ts";

/** Installs the service worker, which opens the app offline. Only in the built app: in
 * development it would keep serving files that have changed. */
export function installOffline() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  // A worker that takes over read the screens as it was installed: before whatever was changed since.
  navigator.serviceWorker.addEventListener("controllerchange", keepAgain);
  navigator.serviceWorker.register("/sw.js").catch((error) => {
    // The app works the same with a connection.
    console.warn("The offline copy could not be installed.", error);
  });
}

/** Has every screen's data kept again, also of the screens not opened. */
export function keepAgain() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.controller?.postMessage(KEEP_AGAIN);
}
