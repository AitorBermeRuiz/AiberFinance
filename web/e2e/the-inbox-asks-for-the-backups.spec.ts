import { screenshot } from "./screenshot.ts";
import { openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

// Over three months before the suite's day, with no backup taken or tested since.
test.use({ backupsSince: "2026-09-10" });

test("«Copia sin hacer» and «Toca probar una copia» count in the inbox, and the test is marked done and undone", async ({
  page,
}, testInfo) => {
  await openInbox(page);
  const questions = page.getByRole("list", { name: "Preguntas" });
  const notDone = questions.getByRole("listitem", { name: "Copia sin hacer" });
  const testDue = questions.getByRole("listitem", { name: "Toca probar una copia" });
  await expect(notDone).toContainText("Todavía no hay ninguna copia confirmada");
  await expect(testDue).toContainText("Todavía no has probado ninguna.");
  const counted = page.getByRole("status").filter({ hasText: /^\d+ por revisar$/ });
  const before = Number.parseInt(await counted.innerText(), 10);
  await page.screenshot({ path: screenshot(testInfo, "inbox-backups"), fullPage: true });

  await testDue.getByRole("button", { name: "Ya la he probado" }).click();

  await expect(page.getByRole("status").filter({ hasText: "Probada una copia." })).toBeVisible();
  await expect(testDue).toHaveCount(0);
  await expect(counted).toHaveText(`${before - 1} por revisar`);
  // Nothing but a confirmed backup takes this one away.
  await expect(notDone).toBeVisible();
  await expect(notDone.getByRole("button")).toHaveCount(0);

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(testDue).toBeVisible();
  await expect(counted).toHaveText(`${before} por revisar`);
});
