# Presupuesto

Code: `web/src/screens/budget/`; the service's `budget/budget.py` and `store/budget.py`.

What was spent this month in each category («Gastado en <mes> de <año>»). A confirmed purchase adds to its category, a confirmed refund takes from it, and a cash entry from + adds to it (the «Ver el año» button leads to the Resumen anual, see annual.md): `a-confirmed-card-purchase-counts-in-the-budget`, `a-confirmed-refund-lowers-the-budget`, `a-cash-expense-entered-with-plus-counts-in-the-budget`.

In a month of the old spreadsheet, «Personal» says «Totales de Sheets: sin tope ni cuadre» with only «Gastado».
