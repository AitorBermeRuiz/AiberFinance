import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { offlineWorker } from "./build/offline-worker.ts";

// The browser sees one origin: /api goes to the service, so nothing configures CORS (ADR 0001).
// `vite preview` reuses this proxy, which is what the end-to-end run serves.
const service = process.env.AIBERFINANCE_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), offlineWorker()],
  server: { proxy: { "/api": service } },
  // css: a test reads the stylesheets, which vitest would hand it empty.
  test: { include: ["src/**/*.test.{ts,tsx}"], css: true },
});
