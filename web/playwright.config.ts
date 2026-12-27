import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import { sizes } from "./e2e/sizes.ts";
import { NOW, SERVICE } from "./e2e/test.ts";

// The demo store every test's run copies, generated anew for each suite on the suite's day.
// Set once in the main process; the workers inherit it. Absolute, because uv runs the service
// from service/.
process.env.AIBERFINANCE_E2E_STORE ??= join(
  mkdtempSync(join(tmpdir(), "aiberfinance-e2e-")),
  "store.db",
);
// A made-up token: the service refuses notices without it.
process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ??= "test-capture-token";

// Ports of their own, so a dev server on its dev store is never reused by mistake.
const web = "http://127.0.0.1:4180";
const madridDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(NOW);
const uv = "uv run --locked --directory ../service";

// The tests that show a notification. On macOS, browsers open at the same time lose each other's,
// so these run one by one, and the rest beside them.
const notifications = "**/a-reminder-shows-the-number-and-opens-the-inbox.spec.ts";
const oneByOne = sizes.map((size, i) => ({
  ...size,
  name: `${size.name}-notifications`,
  testMatch: notifications,
  workers: 1,
  dependencies: sizes.slice(0, i).map(({ name }) => `${name}-notifications`),
}));

export default defineConfig({
  testDir: "e2e",
  // Always, not only in CI: a stray test.only would let a local `make check` pass on one test.
  forbidOnly: true,
  // Each test has a store of its own (e2e/test.ts), so they all run in parallel.
  fullyParallel: true,
  // The service serves one request at a time (service/demo/e2e.py): more browsers only queue.
  workers: 4,
  // The owner's zone, as the service's clock: a runner in UTC would date entries in another month.
  // No service worker: page.route does not see what one asks. The specs of the offline opening
  // allow theirs.
  use: { baseURL: web, timezoneId: "Europe/Madrid", serviceWorkers: "block" },
  projects: [...sizes.map((size) => ({ ...size, testIgnore: notifications })), ...oneByOne],
  webServer: [
    {
      // The demo store is generated first: each test's run then starts on three years of
      // purchases, with the demo's made-up AI, which answers the same every run and needs no key.
      // One process whatever WEB_CONCURRENCY says: the runs live in its memory.
      command: `${uv} python demo/generate.py --today ${madridDay} "$AIBERFINANCE_STORE" && ${uv} uvicorn --factory --app-dir demo e2e:app --port 8010 --workers 1`,
      env: {
        AIBERFINANCE_STORE: process.env.AIBERFINANCE_E2E_STORE,
        AIBERFINANCE_E2E_NOW: NOW.toISOString(),
        AIBERFINANCE_CAPTURE_TOKEN: process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN,
        // The shell's own AI settings must not reach a real, paid AI from the suite.
        AIBERFINANCE_AI_PROVIDER: "",
      },
      url: `${SERVICE}/api/inbox`,
      reuseExistingServer: false,
      // Stopped, not killed, so it removes its runs' store copies on the way out.
      gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
    },
    {
      command: "npm run build && npm run preview -- --host 127.0.0.1 --port 4180 --strictPort",
      env: { AIBERFINANCE_API: SERVICE },
      url: web,
      reuseExistingServer: false,
    },
  ],
});
