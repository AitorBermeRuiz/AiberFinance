import { randomUUID } from "node:crypto";
import { type APIRequestContext, test as base, expect } from "@playwright/test";

/** The moment every test starts at, on the service's clock and the browser's: the demo store
 * is generated on its day, so a run reads the same on any day. */
export const NOW = new Date("2026-12-16T13:00:00+01:00");
export const SERVICE = "http://127.0.0.1:8010";

export { expect };

/** Every test on a run of its own: a fresh copy of the demo store that no other test, nor the
 * other size, writes to, so tests run in parallel and check exact figures. The service picks
 * the run by the X-E2E-Run header, which the page and `request` send on every call. */
export const test = base.extend<{ run: string; backupsSince: string }, { runs: APIRequestContext }>(
  {
    // The day the backups were turned on ("2026-09-01"), with none taken since; empty, never.
    backupsSince: ["", { option: true }],
    runs: [
      async ({ playwright }, use) => {
        // A fresh connection per call: a kept-alive one the service drops after 5 s idle was
        // reset under a closing DELETE.
        const runs = await playwright.request.newContext({
          baseURL: SERVICE,
          extraHTTPHeaders: { Connection: "close" },
        });
        await use(runs);
        await runs.dispose();
      },
      { scope: "worker" },
    ],
    run: [
      async ({ runs, backupsSince }, use) => {
        const run = randomUUID();
        const headers = { "X-E2E-Backups-Since": backupsSince };
        expect((await runs.put(`/e2e/runs/${run}`, { headers })).status()).toBe(204);
        await use(run);
        await runs.delete(`/e2e/runs/${run}`);
      },
      { auto: true },
    ],
    extraHTTPHeaders: async ({ run }, use) => {
      await use({ "X-E2E-Run": run });
    },
    context: async ({ context }, use) => {
      await context.clock.install({ time: NOW });
      await use(context);
    },
  },
);
