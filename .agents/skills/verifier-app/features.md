# Feature map

The flows the owner uses, screen by screen: the code that reaches each, what working looks like to the owner, and the e2e spec in `web/e2e/` that pins its exact texts. Each screen opens from its button in the navigation «Pantallas» and shows a heading of the same name. The app opens on Resumen; `openInbox` in `web/e2e/service.ts` opens it and moves to Bandeja.

## Resumen

Code: `web/src/screens/summary/`; the service's `GET /api/summary` (`summary.py` and `store/budget.py`).

The month the service is in: «Gastos del mes», «Ingresos del mes» and «Diferencia» (never savings), the same figures as the Bandeja's «Este mes»; spending by category (Alimentación, Transporte, Ocio and Salud each in its own colour, the rest added up), «Aún no hay gastos este mes.» when nothing is spent yet, the net spending added up day by day, and each month's income and expenses of the year. Every chart's «Ver cifras» opens its table. A month in progress carries `*` and the note says it is not compared as a closed one.

| Flow | Works when | Spec |
| --- | --- | --- |
| Open the app | Resumen is first in «Pantallas» and shown; this month's row in the year's table has the month's expenses | `the-summary-shows-the-month-in-detail` |

## Bandeja

Code: `web/src/screens/inbox/`; the service's `inbox.py`, `proposals.py`, `same_as.py`, `splitting.py`, `incoming_payments.py`, `changes.py` and their `store/` modules.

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
| `Repartir en partes` | the parts the service computes, each editable, then confirmed | `splitting-a-bizum-between-a-dinner-and-the-drinks` |
| «¿Es el que apuntaste?», in the list «Preguntas» | `Es el mismo` joins the notice with the hand entry, `Son dos` keeps both, and each undoes | `a-notice-is-joined-with-the-movement-entered-by-hand` |
| A second tap on `Confirmar` | sends nothing more | `a-second-tap-sends-no-second-change` |
| «Cambios recientes» | lists the changes made, each with its own `Deshacer` | none |

## Presupuesto

Code: `web/src/screens/budget/`; the service's `budget.py` and `store/budget.py`.

What was spent this month in each category («Gastado en <mes> de <año>»). A confirmed purchase adds to its category, a confirmed refund takes from it, and a cash entry from + adds to it: `a-confirmed-card-purchase-counts-in-the-budget`, `a-confirmed-refund-lowers-the-budget`, `a-cash-expense-entered-with-plus-counts-in-the-budget`.

## Reglas

Code: `web/src/screens/rules/`; the service's `rules.py`, `store/rules.py`, `store/incoming_rules.py` and `store/refund_rules.py`.

| Flow | Works when | Spec |
| --- | --- | --- |
| `Nueva regla`, `Editar regla`, delete | the rule confirms the matching pending expense; edited and deleted, it stops | `a-rule-confirms-the-matching-pending-expense` |
| Income and refund rules | the income rule confirms the pending rent; a refund rule is created | `an-income-rule-confirms-the-pending-rent` |
| A rule the service refuses | told in a sentence, and the form keeps what was typed; an amount that is none, or zero, sends nothing | `a-rule-form-keeps-what-was-typed-when-it-cannot-save` |
| Without the assets | an expense rule is still created, and Origen offers none | `a-rule-is-created-without-the-assets` |

## Subir extracto

Code: `web/src/screens/upload-statement/`; the service's `statements.py`, `statement_reader.py`, `store/statements.py` and the built-in templates in `built_in.sql`.

The owner picks one or several files in «Ficheros del banco». The list «Subidos ahora» says, per file, «Subido … a Openbank: N líneas leídas, …, N juntadas y N movimientos nuevos.» or why it was refused, and under it «Falta un tramo del extracto entre el <día> y el <día>: …» when the file's balances do not chain with the lines uploaded before it, «(N con el importe corregido)» after the joined count, and per month and expense category what the upload changed («Otros · 12/2026  123,61 € → 1.234,68 €», «Pasa su tope en …» when it pushed one past its cap) or «Nada cambia en el presupuesto.»; «Extractos subidos» lists every file with its account and «hasta el <día>». A line joins a captured purchase of the same amount within three days of the day its text carries; a line that joins nothing becomes a movement, source statement, classified as a notice's (merchant, Bizum contact and memo, transfer memo, direct debit creditor read from Openbank's text; an unknown shape keeps the whole text), pending in Bandeja unless a rule confirms it; the same file again adds no line and no movement. A made-up Openbank file is built in `an-openbank-statement-is-uploaded-and-joins-its-purchase`; an upload is undone from «Cambios recientes» in Bandeja, and one whose lines a later upload holds is refused (`a-statement-uploaded-twice-adds-nothing-and-is-undone`). A CaixaBank file (a binary Excel; `caixabank_lines.py`) reads the same way, into CaixaBank, with the upload day as «hasta el» because it writes none; its spec is `a-caixabank-statement-is-uploaded-and-joins-its-transfer`, which makes the file with `service/tests/caixabank_files.py`. A file no template reads (a CSV, Excel or HTML table) is put to the AI once: the list «Subidos ahora» then shows «No se conocía este formato», the list «Vista previa de <fichero>» with the first lines, and the form «Crear la cuenta sugerida» / «Usar una cuenta que ya existe» with «Aprobar y subir»; nothing is stored until then, and the format's next file imports with no preview. The demo AI reads a semicolon CSV whose header cells start with Fecha, Concepto, Importe and Saldo and whose first cell is the bank's name; the spec is `a-statement-of-an-unknown-bank-is-approved-and-the-bank-is-known-after` (it picks an existing account: creating one would change the account lists other specs read).

## Cuadre

Code: `web/src/screens/reconciliation/`; the service's `reconciliation.py` and `store/reconciliation.py`.

The picker «Mes» starts at last month. Per bank account (not Efectivo, Inversiones nor cards), a status «Cuadrado» or «Sin cuadrar», the four checks with Sí or No, the missing stretches («Falta un tramo entre …»), the lists «Líneas sin movimiento» and «Movimientos sin línea», and «Importes corregidos»: each purchase whose line joined it with another amount (same card, day and merchant), with «importe corregido, el aviso decía …» and a «Separar» button that gives it back its notice amount, date and texts and turns the line into a movement of its own (`POST /api/movements/{id}/unjoin`, undoable from Bandeja). A movement without a line whose account's statement reaches five days past its date shows «Sin línea cinco días después del extracto» with «No existió» (the delete), «Línea» + «Juntar» (`POST /api/movements/{id}/join`: the line's own movement goes, the movement takes the line's amount) and «Otra cuenta» + «Mover» (`PUT /api/movements/{id}/account`, without its card). The demo store holds an Openbank statement of every debit card purchase of the complete months since the account started: last month is squared for Openbank unless another upload broke the balance chain, this month is not, and CaixaBank never is. Flows pinned by `a-month-that-is-not-squared-says-what-is-missing` , `a-wrong-join-is-separated-from-the-reconciliation-screen` and `a-movement-without-a-line-is-decided-from-the-reconciliation-screen`. Each line without a movement offers «Es una liquidación» and «Es una carga de la tarjeta virtual» (`PUT /api/statement-lines/{id}/kind`): the line leaves the list; a line of the Openbank account file worded as the credit card's settlement (`RECOBRO DE LIQUIDACION DE LA TARJETA DE CREDITO …`) or the virtual card's top-up is kept with no movement from the start. Pinned by `a-line-is-marked-a-settlement-by-hand`. Below the accounts, a block per credit card («Tarjeta de crédito»: «Las líneas suman el total del fichero», the other three checks, «Sin liquidar» and whether it matches the file's limit minus available) and, per account with such cards, «Saldo entero de <cuenta>»: bank balance, minus unsettled, plus what is left on the virtual card, equals the system balance («La cuenta sale» / «La cuenta no sale»). A credit card file (Openbank's HTML table; `a-credit-card-statement-is-uploaded-and-shown-on-the-reconciliation`) is uploaded from «Subir extracto» like any other.

## Apuntar un movimiento (the + button)

Code: `web/src/screens/new-movement/`, `web/src/format/`; the service's `movements.py` and `store/movements.py`.

A cash entry is saved and counts in Presupuesto (`a-cash-expense-entered-with-plus-counts-in-the-budget`). While an entry is on its way the form stays open: the direction chosen is kept for the next, and an amount the service refuses stays typed (`a-form-stays-open-until-the-service-answers`). Submitted twice, it is entered once (`a-second-tap-sends-no-second-change`).

## Capture, through the API only

Code: the service's `capture.py`, `notice_reader.py`, `trimming.py`, `ai.py`, `ai_providers/` and `store/advance_notices.py`.

`POST /api/capture/notices` with the header `X-Api-Token: dev-token` and `{"source": "openbank" | "caixabank", "raw_text": "…"}`; the shapes are in `web/e2e/service.ts` and the README. A card purchase becomes a pending row whose proposal comes from a rule, memory («La última vez en …»), the AI («La IA lo pone en …») or Otros. A notice that is no movement answers `ignored`; the same notice twice is kept once. Advance notices: `service/tests/test_capturing_an_advance_notice.py`.
