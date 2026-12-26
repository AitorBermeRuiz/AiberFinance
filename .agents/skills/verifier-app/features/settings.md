# Ajustes

Code: `web/src/screens/settings/`, which shows `categories/`, `recurring/`, `rules/` and `accounts/` unchanged, one per tab; the tab is kept in `web/src/app/App.tsx`.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open a tab | «Ajustes» at the foot of the navigation shows the four tabs, the chosen one pressed and its screen below; back from another screen, it opens on the last tab | `ajustes-holds-the-screens-used-now-and-then` |
| Recurrentes, a payment the statement lacks | the demo's «Academia» says «No llegó en <mes>» with `Ya no lo pago` standing out | `a-recurring-payment-that-did-not-arrive-is-declared-by-the-statement-and-stopped` |
