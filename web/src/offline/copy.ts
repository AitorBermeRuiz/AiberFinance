// What the page and its service worker agree on.

/** The header on an answer that is the kept copy, not the service's. */
export const COPY_HEADER = "X-Offline-Copy";

/** The page's message asking the worker to keep every screen's data again. */
export const KEEP_AGAIN = "keep-again";

/** Whether a proxy on the way answered that it could not reach the service. */
export const isUnreachable = (response: Response) => [502, 503, 504].includes(response.status);
