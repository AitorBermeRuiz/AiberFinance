---
name: verifier-app
description: Run AiberFinance in the background and drive it in a browser to see a change working, with screenshots and the service's log as evidence. Use before reporting a change done, and when asked to run, verify, look at or screenshot the app.
---

# Verify AiberFinance in the running app

Run every command from the repo root.

## Steps

1. **Start** with `make verify-up`. It is up when it prints the web and API addresses; the app runs on in the background on its own ports, so the owner's `make dev` and the end-to-end run are untouched. A taken port means another checkout's app is up: run it again with `VERIFY_SERVICE_PORT` and `VERIFY_WEB_PORT` set to free ports, and pass the same two to `make verify-down`.
2. **Drive** the screens the change reaches, through the browser tools of the Playwright MCP server: `browser_navigate` to the web address, `browser_snapshot` to read the page, `browser_click` and `browser_type` to act as the owner would. The screens are the tabs Bandeja (the inbox), Presupuesto, Reglas and + (a new movement).
3. **Capture** the evidence: a `browser_take_screenshot` of each frame that shows the change, at iPhone size (`browser_resize` 393×852) and Mac size (1440×900), named `web/screenshots/verify-<screen>-<size>.png` (git-ignored); then `browser_console_messages`, and the logs in `.verify/service.log` and `.verify/web.log`. Look at each screenshot before reporting it.
4. **Stop** with `make verify-down`, also when the check failed. It frees both ports and deletes `.verify/`, so read the logs first.

## The app it starts

- **Store**: the demo store, generated anew on every start: three years of made-up purchases that end yesterday, the latest still pending in the inbox. A change made in it lasts until the next start.
- **Live code**: the service reloads on a Python edit and the web on a TypeScript one, so a fix shows without a restart.
- **AI**: the real one that `.env` configures, as in `make dev`. Every capture costs a call and can wait up to 5 s for its answer. Without a key in `.env`, the service logs a warning and memory or Otros propose instead: the AI is off, the app is fine.
- **Notices**: capture one with the README's `curl` on port 8020 and token `dev-token`. Write it with made-up data in the real shape (card `**0000`, a merchant like `RESTAURANTE EJEMPLO ES`, invented amounts and times): it reaches Anthropic. The samples in `.scratch/` stay on this machine.

## Without the browser tools

When the Playwright MCP tools are missing from the session, script the same steps with the library the end-to-end suite already installs, run from `web/`:

```sh
node --input-type=module -e "import {chromium} from '@playwright/test'; const b = await chromium.launch(); const p = await b.newPage({viewport: {width: 393, height: 852}}); await p.goto('http://127.0.0.1:5190'); await p.screenshot({path: 'screenshots/verify-inbox-iphone.png'}); await b.close();"
```
