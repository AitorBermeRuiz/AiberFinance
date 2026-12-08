import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// A fresh store for every run, so the suite never sees another run's data. Set once in the
// main process; the workers inherit it. Absolute, because uv runs the service from service/.
process.env.AIBERFINANCE_E2E_STORE ??= join(
  mkdtempSync(join(tmpdir(), "aiberfinance-e2e-")),
  "store.db",
);
// A made-up token: the service refuses notices without it.
process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ??= "test-capture-token";

// Ports of their own, so a dev server on its dev store is never reused by mistake.
const service = "http://127.0.0.1:8010";
const web = "http://127.0.0.1:4180";

export default defineConfig({
  testDir: "e2e",
  // Always, not only in CI: a stray test.only would let a local `make check` pass on one test.
  forbidOnly: true,
  use: { baseURL: web },
  projects: [
    // iPhone size in Chromium: one browser to install; WebKit stays out until a test needs it.
    { name: "iphone", use: { ...devices["iPhone 15"], defaultBrowserType: "chromium" } },
    { name: "mac", use: { viewport: { width: 1440, height: 900 } } },
  ],
  webServer: [
    {
      command:
        "uv run --locked --directory ../service uvicorn --factory aiberfinance.api:app_from_env --port 8010",
      env: {
        AIBERFINANCE_STORE: process.env.AIBERFINANCE_E2E_STORE,
        AIBERFINANCE_CAPTURE_TOKEN: process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN,
        // Absolute, like the store: the made-up accounts, cards and categories.
        AIBERFINANCE_STARTUP_DATA: join(
          import.meta.dirname,
          "..",
          "service",
          "demo",
          "startup.sql",
        ),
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
