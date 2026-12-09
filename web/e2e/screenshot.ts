import { join } from "node:path";
import type { TestInfo } from "@playwright/test";

/** The path for a screen's screenshot at this project's size. From the test directory, not
 * the cwd, so they always land in the git-ignored web/screenshots/. */
export function screenshot(testInfo: TestInfo, screen: string): string {
  return join(
    testInfo.project.testDir,
    "..",
    "screenshots",
    `${screen}-${testInfo.project.name}.png`,
  );
}
