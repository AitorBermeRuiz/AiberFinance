# Bandeja

Code: `web/src/screens/inbox/`; the service's `inbox/inbox.py`, `rules/proposals.py`, `capture/same_as.py`, `movements/splitting.py`, `rules/incoming_payments.py`, `changes/changes.py` and their `store/` modules.

A row per pending movement in the list «Por revisar»: merchant, amount, date, the proposed category and its reason. The heading counts them («N por revisar»).

| Flow | Works when | Spec |
| --- | --- | --- |
| `Confirmar` | the status says «Confirmado …», the row leaves, Presupuesto counts it | `a-confirmed-card-purchase-counts-in-the-budget` |
| `Deshacer el último cambio` | the movement is pending again and the budget as before | `a-confirm-can-be-undone-from-the-inbox` |
| `Cambiar categoría` | no category can be chosen until they arrive; confirmed in the chosen one, which the next purchase there is proposed | `a-category-is-corrected-from-the-inbox`, `a-category-is-offered-only-once-the-categories-arrive` |
| The AI's alternative | shown when the AI disagrees with memory; one tap confirms in the AI's category | `the-ais-alternative-is-confirmed-from-the-inbox` |
| `Es un traspaso` | a transfer to the chosen account, shown once | `a-transfer-made-is-turned-into-a-transfer-from-the-inbox` |
| `Por cobrar` | says what is owed until a payment of that amount pays it back | `an-expense-is-marked-expected-refund` |
| `Añadir regla` | the rule confirms every pending match; undo takes it back | `a-rule-is-added-from-the-inbox` |
| A received Bizum | pending with contact, memo and proposal; confirmed as a refund it lowers its category, also when the AI proposed it | `a-received-bizum-shows-in-the-inbox`, `a-confirmed-refund-lowers-the-budget`, `the-ais-refund-is-confirmed-from-the-inbox` |
| A payment whose memo misspells a shop, or dated up to 5 days before its charge | waits under that charge, whichever of the two arrives first | `service/tests/test_finding_the_expense_of_a_misspelled_or_early_payment.py` |
| `Elegir gasto`, on a payment that nothing says what it pays back | first in the list, says «No sé qué gasto devuelve» and counts in Otros ingresos; its list of expenses is the one of `Es de otro gasto`, with none dimmed on top, and pressing one confirms it there; swiping its card left opens it too. With no memo, the latest expense of the 3 days before is proposed, as «una suposición» | `a-payment-without-an-expense-is-given-one` |
| `Es de otro gasto`, on a refund, also in its detail in Movimientos and by swiping its card left | the expense of now is dimmed on top, then the nearest in date; the search reaches any date; pressing one confirms it there and undoes; one with too little left opens `Repartir en partes` with it ticked | `a-refund-is-moved-to-another-expense` |
| `Reembolsa una categoría`, on money in, also in its detail in Movimientos | the category spends less in the month of the payment and income does not move; more than it has left is refused with «En Ocio quedan … gastados en …» and nothing changes; `Elegir gasto` links it to its expense later | `a-refund-of-a-category-is-saved-without-naming-the-expense`, `service/tests/test_a_category_never_ends_a_month_below_zero.py` |
| `Repartir en partes`, also in its detail | the parts the service computes, each editable, then confirmed; «El resto es» makes what is left income or the refund of a category | `splitting-a-bizum-between-a-dinner-and-the-drinks`, `a-refund-of-a-category-is-saved-without-naming-the-expense` |
| «¿Es el que apuntaste?», in the list «Preguntas» | `Es el mismo` joins the notice with the hand entry, `Son dos` keeps both, and each undoes | `a-notice-is-joined-with-the-movement-entered-by-hand` |
| «<Banco> anuncia un cargo…, ¿se repite?», in «Preguntas» | `Sí` adds the recurring payment, `Ignorar` closes the card, each undoes; unanswered, it leaves by itself 5 days after the announced day | `an-advance-notice-asks-in-the-inbox-and-announces-a-recurring-payment`, `service/tests/test_an_advance_notice_that_matches_nothing_asks_in_the_inbox.py` |
| «Copia sin hacer» and «Toca probar una copia», in «Preguntas» | both count; `Ya la he probado` closes the second and undoes, the first leaves only when a backup is confirmed. The demo never shows them: its backups were never on | `the-inbox-asks-for-the-backups`, `service/tests/test_confirming_a_backup.py` |
| The number beside «Bandeja», in it and on the Resumen | always the same: one read in `web/src/app/App.tsx` | `the-nav-count-follows-the-inbox` |
| A second tap on `Confirmar` | sends nothing more | `a-second-tap-sends-no-second-change` |
| «Cambios recientes» | lists the changes made, each with its own `Deshacer` | none |
