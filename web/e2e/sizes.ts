import { devices, type Project } from "@playwright/test";

/** The two sizes every run looks at the app in. iPhone size in Chromium: one browser to install;
 * WebKit stays out until a test needs it. */
export const sizes: Project[] = [
  { name: "iphone", use: { ...devices["iPhone 15"], defaultBrowserType: "chromium" } },
  { name: "mac", use: { viewport: { width: 1440, height: 900 } } },
];
