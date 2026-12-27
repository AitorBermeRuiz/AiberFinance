# Resumen

Code: `web/src/screens/summary/`; the service's `GET /api/summary` (`totals/summary.py` and `store/budget.py`) and `GET /api/budget`, whose caps it needs.

The month the service is in, answer first: «Gastos del mes» with what is left of the budget («Te quedan …», «Si llega lo esperado, te pasas …» or «Te has pasado …»), its line day by day under the budget's, and «Revisar N gastos pendientes», dimmed as «Nada por revisar» when nothing waits. Then «Entra y sale» (income, the difference, never savings, and what is still to go out); «Gasto por categoría», the largest first under a bar of their shares, each with its share and its cap, and what passes the cap in red; «En el banco» (each account's balance, and whether the month is squared); and «Ingresos y gastos, mes a mes», where pressing a month shows its figures.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open the app | Resumen is first in «Pantallas» and shown, with the month's expenses and what is left of the budget | `the-summary-shows-the-month-in-detail` |
| Slide over the line, or press the arrow keys on it | The large figure is that day's, and today's again when left | `the-summary-shows-the-month-in-detail` |
| Open a category, «Ver sus movimientos» | Its description shows; Movimientos opens at its top on that category | `the-summary-compares-categories-and-months` |
| Press «Sin cuadrar» or «Cuadrado» | The Cuadre opens on the month the Resumen squared | `the-summary-answers-does-it-match-the-bank` |
| Press a month of the year | Its income, expenses and difference show over the chart; the month in progress comes first | `the-summary-compares-categories-and-months` |

A month of the old spreadsheet carries `†` in the year's bars, faded, with its own note.
