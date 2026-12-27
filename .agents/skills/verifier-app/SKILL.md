---
name: verifier-app
description: Verify a change to AiberFinance in the running app: start it, look at every screen, drive the flows and probes the diff reaches, and report what was seen with screenshots and logs. Use before committing or reporting a change done, and when asked to run, verify, look at or screenshot the app.
---

# Verify a change in the running app

Verification is what the running app was seen doing, captured; the suites are CI's evidence, not yours. A change is verified when every flow it reaches was driven at every size and looked at, and every probe its diff triggers held.

## Steps

1. **Scope.** Read the whole change: `git diff origin/main...`, plus `git diff HEAD` for what is not committed. Write its claim in one line. List each flow in [features/](features/) whose code paths the diff touches, and each probe in [probes.md](probes.md) whose trigger it matches. Done when every changed file maps to a flow, a probe, or no surface (tests, docs). A diff that edits `web/verify/` or this skill is judged by the check it changed: say so in the report.
2. **Start**: `make verify-up`, about 3 s. A refused start names its reason (a taken port, a `.verify/` left behind: `make verify-down`); another checkout's app on the ports means setting `VERIFY_SERVICE_PORT` and `VERIFY_WEB_PORT` on every verify target. A start that fails prints the logs' tail: when the change broke the start, that is the first finding.
3. **Write the drive.** One throwaway spec per flow and probe in `web/verify/scratch/` (git-ignored), written like an e2e test: helpers from `web/e2e/service.ts`, role and name selectors from the screen's file in features/, a merchant and amounts no other spec uses, and a screenshot of the frame the owner would judge by. Take the labels from `web/screenshots/verify-<screen>-<size>.aria.yml`, which every look writes: each screen's roles and names as text. For a state no look reaches (an open form, a card), use the Playwright MCP tools where the harness has them (`browser_navigate`, then `browser_snapshot`), or a first spec that writes `ariaSnapshot()` there. A tool call per click costs a round trip; a spec runs the whole flow in one.
4. **Look**: `make verify-look`. One run takes every screen at iPhone, iPad and Mac size, failing on a console error, page error, failed request or broken layout (`web/verify/layout.ts`), then your scratch specs at every size, then the warnings and errors the logs gained since the last look, failing on a new traceback. A failed spec prints its step and leaves its last frame in `web/test-results/verify/`. Read each screenshot of a changed frame in `web/screenshots/verify-*`. Done when every planned flow and probe ran at every size and you looked at each frame.
5. **Fix and look again.** The service and the web reload on save, so a fix needs only step 4. Still failing after three rounds: stop, and bring the owner the failing check, its capture and what was tried.
6. **Stop**: `make verify-down`, after a failure too. It deletes `.verify/`, so read the logs before.
7. **Report** in the shape below.
8. **Keep what was learned.** A scratch flow proving a behaviour the e2e suite lacks becomes an e2e test named after it. A bug that reaches a review or the owner after verification passed becomes a probe, with its trigger and fix commit. Then delete the scratch specs.
## The feature map

[features/](features/) holds the flows the owner uses, one file per screen, named after its folder in `web/src/screens/` (`capture.md` for the capture, which has no screen): the code that reaches each flow, what working looks like to the owner, and the e2e spec in `web/e2e/` that pins its exact texts. Each screen opens from its button in the navigation «Pantallas» and shows a heading of the same name, except Categorías, Recurrentes, Reglas, Cuentas y tarjetas and Recordatorios: they are tabs of «Ajustes», at the foot of the navigation, and `openSettings` in `web/e2e/service.ts` opens one. The app opens on Resumen; `openInbox` in `web/e2e/service.ts` opens it and moves to Bandeja. A new screen gets a file of its own; a new flow, a row in its screen's file.

## A scratch spec

```ts
import { expect, test } from "@playwright/test";
import { screenshot } from "../../e2e/screenshot.ts";
import { capturePurchase, openInbox, today } from "../../e2e/service.ts";

test("a captured purchase is confirmed from the inbox", async ({ page, request }, testInfo) => {
  const merchant = `PAPELERIA VERIFY ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "7,35");
  await openInbox(page); // the app opens on the Resumen
  const list = page.getByRole("list", { name: "Por revisar" });
  await list.getByRole("listitem").filter({ hasText: merchant }).getByRole("button", { name: "Confirmar" }).click();
  await expect(page.getByRole("status").filter({ hasText: `Confirmado ${merchant} 7,35 € del ${today}` })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "verify-confirmed"), fullPage: true });
});
```

## The app it starts

- **Store**: the demo store, new on every start: three years of made-up purchases ending yesterday, the latest pending. Specs share it until the next start, hence a merchant and amounts of their own.
- **AI**: the real one `.env` configures, as in `make dev`; each capture costs a call and waits up to 5 s. To see it answer, capture a merchant the store never saw: its proposal reads «La IA lo pone en …» (`basis: "ai"` in `GET /api/inbox`). `ai_unavailable` means the call failed, and `.verify/service.log` says why; Otros alone tells nothing, as the AI may have had no answer.
- **Data**: made-up, in the real shape: card `**0000`, merchants like `LIBRERIA INVENTADA ES`, invented amounts and times. What is captured reaches Anthropic; the samples in `.scratch/` stay on this machine.
- **Alongside**: its own ports, store and Vite mode, so `make dev` and `make e2e` keep running beside it.

## Report

```
## Verification: <the claim>
Verdict: PASS | FAIL | BLOCKED
Scope: <flows and probes run, and the diff paths that chose them>
Steps:
1. ✅/❌/⚠️ <what was done to the running app> → <what it showed> (<screenshot or log line>)
2. 🔍 <a probe> → <what held or broke>
Findings: <whatever made you pause: friction, slowness, odd copy, a log warning>
Not covered: <what was skipped, and why>
```

PASS means everything planned ran and held; anything ambiguous is FAIL, with its capture.
