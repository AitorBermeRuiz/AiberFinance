# Offline opening

Code: `web/src/offline/` (the service worker and what installs it), `web/src/api/connection.ts` (whether the service is reached), `web/src/controls/WriteButton.tsx` (what dims), `web/src/app/OfflineNotice.tsx`, `web/build/offline-worker.ts` (the list of files the worker keeps).

`make verify-up` runs the development server, which installs no service worker. There, `context.setOffline(true)` shows the notice and dims the controls, but a reload does not open. See the opening itself on the built app: the e2e specs below run it and leave `web/screenshots/offline-*`.

| Flow | What the owner sees | Pinned by |
|---|---|---|
| Open with no connection | Every screen with the data it last saw and «Sin conexión» at the foot | `the-app-opens-offline-with-what-it-last-saw.spec.ts` |
| Try to change something offline | The controls that send dimmed where they were; a form sent with Enter says «No se ha guardado: no había conexión.» and keeps what was typed | the same |
| Connection comes back | The notice goes away and the screen reads again | the same |
| Connection comes back but a screen cannot be read | What it showed stays, with «Sin actualizar» at the foot until it is read or left | the same |
| Open after a deploy | The new version on the next load, also offline from then on | `a-deploy-shows-on-the-next-load.spec.ts` |
