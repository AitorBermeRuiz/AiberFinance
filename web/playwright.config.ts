import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import { sizes } from "./e2e/sizes.ts";

// A fresh demo store for every run, so the suite never sees another run's data. Set once in
// the main process; the workers inherit it. Absolute, because uv runs the service from service/.
process.env.AIBERFINANCE_E2E_STORE ??= join(
  mkdtempSync(join(tmpdir(), "aiberfinance-e2e-")),
  "store.db",
);
// A made-up token: the service refuses notices without it.
process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ??= "test-capture-token";

// Ports of their own, so a dev server on its dev store is never reused by mistake.
const service = "http://127.0.0.1:8010";
const web = "http://127.0.0.1:4180";
const uv = "uv run --locked --directory ../service";

export default defineConfig({
  testDir: "e2e",
  // Always, not only in CI: a stray test.only would let a local `make check` pass on one test.
  forbidOnly: true,
  // One worker: every spec reads and changes the one demo store (Inbox counts, "the first card",
  // the Budget), so two specs at once saw each other's movements. Serial order is fixed, so a
  // run is the same every time.
  workers: 1,
  // The owner's zone, as the service's clock: a runner in UTC would date entries in another month.
  use: { baseURL: web, timezoneId: "Europe/Madrid" },
  projects: sizes,
  webServer: [
    {
      // The demo store is generated first: the service then starts on three years of purchases,
      // with the demo's made-up AI, which answers the same every run and needs no key.
      command: `${uv} python demo/generate.py "$AIBERFINANCE_STORE" && ${uv} uvicorn --factory --app-dir demo serve:app --port 8010`,
      env: {
        AIBERFINANCE_STORE: process.env.AIBERFINANCE_E2E_STORE,
        AIBERFINANCE_CAPTURE_TOKEN: process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN,
        // The shell's own AI settings must not reach a real, paid AI from the suite.
        AIBERFINANCE_AI_PROVIDER: "",
      },
      url: `${service}/api/inbox`,
      reuseExistingServer: false,
    },
    {
      command: "npm run build && npm run preview -- --host 127.0.0.1 --port 4180 --strictPort",
      env: { AIBERFINANCE_API: service },
      url: web,
      reuseExistingServer: false,
    },
  ],
});
