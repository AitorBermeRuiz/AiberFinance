# Resumen

Code: `web/src/screens/summary/`; the service's `GET /api/summary` (`totals/summary.py` and `store/budget.py`).

The month the service is in: «Gastos del mes», «Ingresos del mes» and «Diferencia» (never savings), the same figures as the Bandeja's «Este mes»; spending by category (Alimentación, Transporte, Ocio and Salud each in its own colour, the rest added up), «Aún no hay gastos este mes.» when nothing is spent yet, the net spending added up day by day, and each month's income and expenses of the year. Every chart's «Ver cifras» opens its table. A month in progress carries `*` and the note says it is not compared as a closed one.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open the app | Resumen is first in «Pantallas» and shown; this month's row in the year's table has the month's expenses | `the-summary-shows-the-month-in-detail` |

A month of the old spreadsheet carries `†` in the year's chart, faded, with its own note.
