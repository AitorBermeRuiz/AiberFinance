# Ajustes

Code: `web/src/screens/settings/`, which shows `categories/`, `recurring/`, `rules/` and `accounts/` unchanged, one per tab; the tab is kept in `web/src/app/App.tsx`.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open a tab | «Ajustes» at the foot of the navigation shows the four tabs, the chosen one pressed and its screen below; back from another screen, it opens on the last tab | `ajustes-holds-the-screens-used-now-and-then` |
