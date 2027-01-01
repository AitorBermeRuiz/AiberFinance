import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import e2e from "../playwright.config.ts";

// Takes the images of the README and docs/FEATURES.md (`make readme-shots`) on the end-to-end suite's servers and
// demo store, so they hold made-up data only and read the same on any day.
export default defineConfig({
  ...e2e,
  testDir: ".",
  outputDir: "../test-results/readme",
  projects: undefined,
  use: {
    ...e2e.use,
    // The month picker is the browser's own: only the full Chromium, started in Spanish, writes
    // its months so. macOS takes the language from the argument and Linux from the variable.
    channel: "chromium",
    launchOptions: { args: ["--lang=es-ES"], env: { ...process.env, LANGUAGE: "es" } },
    locale: "es-ES",
    deviceScaleFactor: 2,
  },
  // Their commands are written from web/, not from this folder.
  webServer: [e2e.webServer ?? []].flat().map((server) => ({
    ...server,
    cwd: join(import.meta.dirname, ".."),
  })),
});
