# Piso

Code: `web/src/screens/piso/`; the service's `assets/asset_month.py`, `assets/asset_year.py` and `store/assets.py`.

The rented flat's month (Month view), measured by the money that comes in and goes out: «Cobrado» with its rent lines, «Pagado» line by line with «Previsto» and, in a month with a yearly payment, «Incluye <nombre> anual: X», «Esperado» listed apart and never in paid, and «Resultado» (with «Con lo esperado» when something is expected). Below zero too. «Alquiler de <mes> sin cobrar» shows here and on the Resumen from the 10th when no rent is dated in the month. The demo has a normal month, a yearly one (May), a bill the tenant paid back (June) and one without rent (three months ago): `the-flat-month-shows-collected-paid-expected-and-the-result`.

The Year view («Año» beside «Mes», a year picker among the years with movements): a row per month with cobrado, pagado and resultado, each equal to that month's Month view, a yearly payment whole in its month, the month in progress starred and left out of «Media mensual», and no months after it. «Total del año» adds every row shown. Look at the current year (starred last row) and the previous one (twelve rows, May's IBI): `the-flat-year-shows-each-month-its-total-and-average`.

«Lo que escribes tú» (below both views): «Lo puesto», «Deuda del préstamo» and «Fianza guardada», each «Sin apuntar» until written, with «Apuntar» or «Cambiar» opening its form, whose «Guardar» is dimmed while the figure is the one already written. Two loan entries say «Has devuelto X € desde <fecha>»; the last change shows «Deshacer». No month figure moves when one is written: `the-flats-own-figures-are-written-and-undone`.

A month whose flat movements are totals of the old spreadsheet says so in Mes, and carries `†` in Año, out of the total and the average unless the year has nothing else.
