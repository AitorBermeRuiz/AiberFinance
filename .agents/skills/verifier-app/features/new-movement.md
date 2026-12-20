# Apuntar un movimiento (the + button)

Code: `web/src/screens/new-movement/`, `web/src/format/`; the service's `movements/movements.py` and `store/movements.py`.

A cash entry is saved and counts in Presupuesto (`a-cash-expense-entered-with-plus-counts-in-the-budget`). While an entry is on its way the form stays open: the direction chosen is kept for the next, and an amount the service refuses stays typed (`a-form-stays-open-until-the-service-answers`). Submitted twice, it is entered once (`a-second-tap-sends-no-second-change`).
