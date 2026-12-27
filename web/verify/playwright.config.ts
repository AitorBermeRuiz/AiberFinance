import { defineConfig, devices } from "@playwright/test";
import { sizes } from "../e2e/sizes.ts";

// Looks at the app `make verify-up` runs, so it starts no server of its own. The e2e helpers
// capture notices with the token verify-up starts the service with.
process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ??= "dev-token";

export default defineConfig({
  testDir: ".",
  outputDir: "../test-results/verify",
  forbidOnly: true,
  use: {
    baseURL: `http://127.0.0.1:${process.env.VERIFY_WEB_PORT ?? "5190"}`,
    timezoneId: "Europe/Madrid",
    // A failed flow leaves its last frame and a trace of its steps in web/test-results/verify/.
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  // The tablet falls between the two breakpoints of DESIGN.md: one column beside the side navigation.
  projects: [
    ...sizes,
    { name: "ipad", use: { ...devices["iPad Pro 11"], defaultBrowserType: "chromium" } },
  ],
});
