# Ajustes

Code: `web/src/screens/settings/`, which shows `categories/`, `recurring/`, `rules/`, `accounts/` and `reminders/` unchanged, one per tab; the tab is kept in `web/src/app/App.tsx`.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open a tab | «Ajustes» at the foot of the navigation shows the five tabs, the chosen one pressed and its screen below; back from another screen, it opens on the last tab | `ajustes-holds-the-screens-used-now-and-then` |
| Recurrentes, a payment the statement lacks | the demo's «Academia» says «No llegó en <mes>» with `Ya no lo pago` standing out | `a-recurring-payment-that-did-not-arrive-is-declared-by-the-statement-and-stopped` |
| Recordatorios, the switch | on the development server it is dimmed and says why (no key, or no service worker); on the built app it turns this device's reminders on and off | `each-device-turns-its-reminders-on-and-off` |
| A reminder arrives and is tapped | on the built app only: the number, the badge and the Bandeja open | `a-reminder-shows-the-number-and-opens-the-inbox` |
| The surplus reminder arrives and is tapped | on the built app only: the month, the amount, the payments it counted, and the Presupuesto open at that month | `a-reminder-shows-the-number-and-opens-the-inbox` |
