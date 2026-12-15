# Probes

Each probe comes from a bug that reached a commit. Run those whose trigger the diff matches; a probe that held still goes in the report. The inputs are exact: the fix commit's test holds the shape that broke, and a near miss proves nothing.

Add a probe when a bug gets past verification, with its trigger, probe and fix commit; delete one whose code is gone.

## The capture never answers 500

- **Trigger**: `notice_reader.py`, `capture.py`, `trimming.py`, or the capture route in `api.py`.
- **Probe**: capture an amount of 5000 digits, a `raw_text` of 100 000 characters, an empty text, an unknown `source`, and a request without the token. Each answers `ignored` or a 4xx with a Spanish sentence, never a 500, and `.verify/service.log` shows no traceback.
- **Origin**: `4de2a83`. On its parent, the 5000 digits answered 500; with 1000 they do not show it.

## Dates at the edges of the year

- **Trigger**: how `notice_reader.py` reads a day, or how `capture.py` and `store/advance_notices.py` spot a duplicate.
- **Probe**: notices dated 29/02 of a leap year, 31/12 and 01/01, near midnight. Each lands on its day, and the same notice sent twice is kept once.
- **Origin**: `c414007`.

## A second tap sends nothing

- **Trigger**: a button or form in `web/src/screens/` that sends a change.
- **Probe**: two clicks in one task (`evaluate` calling `click()` twice), and a click while the first request is held (`hold`). One request, one status sentence.
- **Origin**: `web/e2e/a-second-tap-sends-no-second-change.spec.ts`.

## A stale screen answers only what it showed

- **Trigger**: `web/src/screens/inbox/`, `same_as.py`, or a route in `api.py` that takes an id.
- **Probe**: two pages on the inbox. Answer a card in one, then the same card in the other: the second is refused in a sentence and nothing else changes.
- **Origin**: `d31a7bd`.

## Money never over-refunds, and undo restores exactly

- **Trigger**: `store/pay_back.py`, `store/same_as.py`, `store/corrections.py`, `store/changes.py`, `splitting.py`, `incoming_payments.py` or `budget.py`.
- **Probe**: note Presupuesto's totals. Refund, join or split at the edge (exactly what is left, then a cent more), change the same movement again, and undo the first change. The cent more is refused, the later change survives the undo, and the totals end as noted.
- **Origin**: `8cb7a6e`, `66fb5b2`, `0f82dc9`, `8348449`.

## A typed amount shows what the service kept

- **Trigger**: `web/src/screens/inbox/SplitForm.tsx`, `web/src/format/`, or any amount field.
- **Probe**: type more than an expense has left, then the same amount again, a decimal with a comma and with a dot, and edit a shown amount in place. The field ends on the service's amount; an amount it refuses stays typed beside its sentence.
- **Origin**: `2b71c64`, `e984c7c`, `39724ad`, `527ec1f`.

## A form works while what it reads is late or fails

- **Trigger**: a screen that reads another resource with `useRead` (categories, assets, accounts).
- **Probe**: hold that resource with `page.route`, then answer it with a 500. Nothing can be chosen before it arrives, and the form still saves without it.
- **Origin**: `47d2309`, `web/e2e/a-category-is-offered-only-once-the-categories-arrive.spec.ts`.

## The AI proposes only what can be confirmed

- **Trigger**: `ai.py`, `ai_providers/`, `proposals.py` or `incoming_payments.py`.
- **Probe**: with the real AI, capture a merchant the store never saw and a received Bizum whose memo names a recent purchase. Each proposal and alternative confirms with one tap, and no text the AI returns shows card digits.
- **Origin**: `1bf6a5a`, `ee7a440`.

## A transfer appears once

- **Trigger**: `store/transfers.py`, or how `capture.py` joins a transfer notice.
- **Probe**: turn a payment into a transfer from the inbox, then capture the other side's notice. One transfer in each account, and nothing left pending.
- **Origin**: `0c52d31`, `6e1c388`.
