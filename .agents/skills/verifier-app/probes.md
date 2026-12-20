# Probes

Each probe replays a bug fixed in this repo, at a surface verify reaches: its origin names the fix commit, or the e2e spec that pins it. Run those whose trigger the diff matches; a probe that held still goes in the report. Use the input as written: it is the one that broke, and a near miss proves nothing.

Add a probe when a bug gets past verification, with its trigger, its exact input and its origin. Delete one whose code is gone.

## The capture never answers 500

- **Trigger**: `capture/notice_reader.py`, `capture/capture.py`, `shared/trimming.py`, or the capture routes in `capture/routes.py`.
- **Probe**: capture `Openbank info: pago con tu tarjeta **0000 el <dd/mm> 10:00 por <5000 nines>,00 EUR en COMERCIO EJEMPLO ES.` It answers `{"status":"ignored"}`, and `.verify/service.log` gains no traceback.
- **Origin**: `4de2a83`. Graded: on its parent this answered 500 Internal Server Error; with 1000 nines it does not show.

## A leap-day notice is kept

- **Trigger**: how `capture/notice_reader.py` reads a day, or how `capture/capture.py` spots a duplicate.
- **Probe**: `captureNotice` with `Openbank info: pago con tu tarjeta **0000 el 29/02 18:18 por 12,40 EUR en SUPERMERCADO EJEMPLO ES.` received at `2028-02-29T18:20:00+01:00`. It answers `created`.
- **Origin**: `c414007`.

## A second tap sends nothing

- **Trigger**: a button or form in `web/src/screens/` that sends a change.
- **Probe**: two clicks in one task (`evaluate` calling `click()` twice), then a click while the first request is held with `hold`. One request, one status sentence.
- **Origin**: `web/e2e/a-second-tap-sends-no-second-change.spec.ts`.

## A stale card answers only its own question

- **Trigger**: `web/src/screens/inbox/SameAsCard.tsx`, `capture/same_as.py` or `store/same_as.py`.
- **Probe**: enter two hand payments that match one notice, and capture it. Page A shows the card for the notice and the first entry. In page B, answer `Son dos`: the card now asks about the second entry. Answer `Es el mismo` in page A. It is refused with «Ese movimiento no tiene ninguna pregunta de si es el apuntado.», and all three movements and «Cambios recientes» stay as they were.
- **Origin**: `d31a7bd`.

## Joining a notice with its hand entry keeps the money right

- **Trigger**: `capture/same_as.py`, `store/same_as.py`, `store/changes.py` or `store/pay_back.py`.
- **Probe**:
  - A purchase of 12,40 € entered by hand and its notice, with a confirmed refund of 8,00 € on each. `Es el mismo` is refused: the two refunds would pay back more than it cost.
  - The same pair with one refund of 5,00 € on the notice. Join them, then correct or delete that refund, then undo the join. The undo is refused with «No se puede deshacer: el movimiento ha cambiado después de ese cambio.»
  - A received Bizum of 25,00 € (`Has recibido un Bizum de 25,00  EUR de Ana López G. por Cena`) and 25,00 € entered by hand as income on its day. They are asked about, and `Es el mismo` joins them.
- **Origin**: `8cb7a6e`, `66fb5b2`.

## A split shows what the service kept

- **Trigger**: `web/src/screens/inbox/SplitForm.tsx`, `web/src/format/` or `movements/splitting.py`.
- **Probe**: the moves of `splitting-a-bizum-between-a-dinner-and-the-drinks.spec.ts` against the change:
  - Type more than the drinks have left. The field shows the capped part and the excess shows as Otros ingresos.
  - Type the same amount again. The field still shows the capped part.
  - Type in the dinner's field while the drinks' recalculation is held. What was typed stays, with the focus.
  - Edit a prefilled part as shown, with its thousands dot and euro sign. It is taken.
  - Through the API, `refund-candidates` with two typed amounts for one expense answers 422 «Un gasto no puede tener dos importes.»
- **Origin**: `e984c7c`, `2b71c64`, `39724ad`, `527ec1f`, `0f82dc9`.

## A form works while what it reads fails

- **Trigger**: a screen that reads another resource with `useRead` (categories, assets, accounts).
- **Probe**:
  - `page.route("**/api/assets", …)` answering 500, then open Ajustes › Reglas. It says «No se han podido leer los orígenes.», an income rule's Origen offers only «Sin origen», and an expense rule is still created.
  - Categories held with `hold`. No category can be chosen until they arrive, then the proposed one is offered.
- **Origin**: `47d2309`, `web/e2e/a-category-is-offered-only-once-the-categories-arrive.spec.ts`.

## A notice that names someone never joins a transfer

- **Trigger**: `store/transfers.py`, or how `capture/capture.py` joins a notice with the side a transfer created.
- **Probe**: enter 25,00 € out of CaixaBank yesterday and turn it into a transfer to Openbank, then capture the Bizum of 25,00 € above. The Bizum is its own pending row with its contact, and the transfer's created side is unchanged.
- **Origin**: `0c52d31`.
