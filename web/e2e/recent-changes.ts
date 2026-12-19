import type { Locator, Page } from "@playwright/test";

/** The recent changes, opened first: the fold starts closed, and the choice outlives a visit. */
export async function recentChanges(page: Page): Promise<Locator> {
  const fold = page.locator("details.changes");
  if (!(await fold.evaluate((el: HTMLDetailsElement) => el.open))) {
    await fold.getByText("Cambios recientes").first().click();
  }
  return page.getByRole("list", { name: "Cambios recientes" }).getByRole("listitem");
}
