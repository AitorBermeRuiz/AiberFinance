# Product principles

What AiberFinance must be and why, for the owner and for any agent changing it. Read it before adding a feature, changing what confirms a movement or what a figure counts, or proposing scope. Some of this is not built yet; the GitHub milestones say what is.

- The rules in detail live in the spec (issue #3) and `docs/adr/`; where they disagree, the ADR wins. This file points to them instead of restating them.
- Words are the glossary's `_English_` names (`GLOSSARY.md`). Category and account names (Piso, Rentas, Otros, Efectivo, Inversiones) are data and stay in Spanish.
- How it looks and feels: [DESIGN.md](DESIGN.md). What is protected and from whom: [SECURITY.md](SECURITY.md).

## Who it is for

One owner, who builds it, runs it on their own server and uses it from an iPhone and a Mac as one installable web app (ADR 0001, spec «Solution»).

- Build for exactly one person. There are no users, roles, sharing or settings for someone else; anyone else, such as the tenant, is a `contact`. Why: one user, data on the owner's server and no paid service are the fixed constraints behind every other decision (ADR 0001, spec «Out of Scope»).
- The problem is trust in the numbers. The old spreadsheet missed movements, counted refunds as income and transfers as expenses, mixed the flat into personal spending, could not show mid-month the fixed payments still to be charged, and could not prove a month against the bank (spec «Problem Statement»). Every feature serves one of those five gaps; a feature that serves none of them needs the owner's say first (inferred).
- Built, not adopted: the owner chose to build one over adopting Actual Budget or Firefly III (ADR 0001). Propose a dependency for a piece; leave the product the owner's (inferred).

## What done looks like each month

A month is `squared` against every bank statement without the owner having typed a single bank movement; confirming or correcting a `pending` one with a tap is allowed (spec «Solution», "Done means").

- `squared` is a proof, computed and never a button, and it is lost the moment something in that month changes (stories 86-87). The four checks are in spec «Domain rules» › Statements.
- Efectivo and Inversiones never take part in squaring; virtual card purchases expect no line (spec «Domain rules» › Statements).
- The month's figure is the `month difference` (income minus expenses), in three lines: personal, the `asset result`, total. It is never called savings (`GLOSSARY.md`, «Diferencia del mes»; story 127).
- The monthly routine is: empty the `inbox`, upload the statements around the 5th, read the `surplus` and decide what to move to savings (stories 61, 69, 86, 142; inferred as a routine).

## Core promises

A change that breaks one is a product change: bring it to the owner.

1. **The owner never has to type a bank movement.** Notices are captured as they arrive; whatever a bank does not announce, or a notice that got lost, arrives with the statement (stories 1, 12, 74). Only cash needs hand entry; any movement may still be entered by hand, and a bank one joins its statement line later (stories 14, 17). Inversiones never needs an entry: its movements are the created sides of `transfer`s (stories 13, 20, ADR 0003).
2. **A guess waits; the owner's word or the bank's evidence confirms.** A movement is `confirmed` only by the owner's tap, by a `rule` (the owner's or a built-in one), by the owner choosing its kind and category on a hand entry, or by statement evidence (both sides of a transfer have their line; two lines of one merchant and day cancel out). Memory, the code's own search and the AI always propose `pending`, and so does a rule match that still has something to settle (an `expected refund` first, or an expense that has not arrived) (spec «Proposing an expense» and «Proposing an incoming payment»; `capture/capture.py`, `store/statements.py`). Why: a wrong guess counted as fact is the problem the product exists to remove.
3. **Every proposal says where it comes from and why, in one sentence** (`proposal.basis`, `reason`, story 51), and the code's proposal, the AI's, the owner's choice and note are stored per movement (story 35). Why: the owner must trust or correct at a glance, and later measure who is right.
4. **A wrong tap costs nothing.** A change made from the app returns a `change_id` and a one-sentence `summary`, and `POST changes/{id}/undo` takes it back, a statement upload included; undo answers `409` when the thing changed afterwards, so it never overwrites newer work (stories 64-65, spec «API contract», `changes/changes.py`). A new write follows the same shape. Today three return no `change_id`: a hand entry (taken back with «No existió»), a new asset, and turning a device's reminders on or off (its own switch takes it back).
5. **Nothing is deleted behind the owner's back.** A movement with no statement line is flagged and the owner decides (stories 79-80); accounts are suggested, never created (story 84). The created side of a transfer follows its pair and goes when the owner corrects the transfer to something else (ADR 0003).
6. **History is not rewritten.** A new or changed rule confirms matching `pending` movements and never touches `confirmed` ones; a correction changes only `memory`, never invents a rule; a `cap` runs from the month it is set; a retired category merges and keeps its past caps; "I no longer pay it" stops from this month (stories 26, 29-30, 90, 100, 122). The exception is the statement itself: see «The statement, over the notice» below.
7. **Fact and forecast stay apart.** `expected` payments are never `movement`s, never touch a `balance` or squaring, and appear beside every total, not inside it; only the `surplus` subtracts them (stories 117, 124, 126, spec «Budget and flat»).
8. **Unknown shows as unknown.** A figure never written reads «Sin apuntar», never zero; the `return` needs twelve complete months and says how many are missing; a month not squared says so (stories 97, 112-113).
9. **Totals follow the real day.** A movement counts in the month of its real `date`, and a `refund` lowers its expense in that expense's category and month whenever it arrives (spec «Dates and totals», story 38). The accepted cost: a past month's total can still change (spec «Further Notes»).
10. **The phone stays quiet.** Exactly two `reminder`s: the inbox count at fixed hours while it is not empty, and the surplus on the last day of the month; no other (stories 140-144).
11. **Capture never blocks.** Each AI use has a fallback, and a proposal falls back to memory or Otros when the AI does not answer (story 24, ADR 0013).

## What the product's AI may do

This is the external AI inside the product (`service/src/aiberfinance/ai/`), not the coding agents that build it.

- It has three uses: classify an expense, propose the refund or split of an incoming payment, propose a `statement template` for an unknown format (spec «Architecture»).
- It proposes; it never confirms. When it disagrees with the code it appears as the `alternative`, a second one-tap choice (story 23; spec «Proposing an incoming payment»).
- It describes a file; code reads it. A template is asked once and the owner approves the preview before it is saved (ADR 0005). Why: an amount copied by a model can drift by a cent, and every cent must square.
- It is optional and swappable: no provider configured means no AI, and the fallbacks run; provider and model are configuration (ADR 0011). It does not search the web (ADR 0011).
- What it may receive is a privacy rule: see [SECURITY.md](SECURITY.md).

## Deliberately not done

Two kinds, and they are treated differently.

**Ruled out**: the owner decided against them; reopen only if they do.

- Bank aggregators, paid services, several users (spec «Out of Scope»).
- An AI reading a whole statement file, and LangGraph-style multi-model pipelines (ADR 0005).
- Splitting an expense across categories: one expense, one category; a mixed purchase goes whole to what weighs most (ADR 0002, correction of 2026-11-30).
- Cards as accounts, and settlements or top-ups as movements (ADR 0004).
- Splitting the loan payment into interest and capital, or spreading a yearly payment over twelve months (ADR 0006).
- Editing a movement's amount or date in place: delete it and enter it again (spec «API contract»).
- A queue of offline writes: writing needs a connection (ADR 0001).
- Transfer rules made by the owner; counting cash (spec «Domain rules», «Out of Scope»).

**Deferred**: wanted later, each waiting for something the system must first have (spec «Out of Scope»; the split into ruled out and deferred is inferred from the planning notes).

- A judge model that confirms without the owner, and rules or AI that improve themselves from the owner's notes; they wait for months of the proposal log (story 35).
- Savings goals and a savings account of its own; netted accounts between two people; proposing a made transfer as a transfer at notice time.
- PDF statements; caps raised with inflation each January; a reminder before a yearly payment; a reminder schedule screen or Telegram.
- A second flat or other asset (the schema already admits it); a readable CSV export; an MCP server or a new bot over the API.
- The market value of the investments and the flat (open in #103).

YAGNI here means: leave room in the schema when a later migration would be costly (ADR 0002, ADR 0004 note), and build no feature for that room.

## When principles pull apart

Each line names the side the owner took, and the decision that shows it.

- **Cash the owner actually has, over accounting form.** The flat is measured by money in and out, the loan payment counts whole, a yearly payment counts whole in its month (ADR 0006); investments are contributions, and a withdrawal above them is a transfer, never income (story 60).
- **The owner's view of their money, over the bank's model.** Cards are ways to pay, not accounts, and the system balance differs from the bank's by an equation the screens show (ADR 0004, story 88).
- **One tap, over perfect attribution.** A single category per expense and a few misattributed purchases are accepted (ADR 0002, spec «Further Notes»).
- **The statement, over the notice, for the amount.** When a line joins, the movement takes the statement amount and its date is worked out again; the bank's operation date still decides nothing (story 73, spec «Dates and totals» and «Statements»).
- **The real day, over a frozen past.** A late refund changes its expense's month (principle 9).
- **The owner in control, over automation.** When the system could act alone or ask, it asks (inferred as a general rule): suggestions for accounts, recurring payments and rules all wait for a tap (stories 27, 84, 116).
- **Capture always lands, over a better proposal.** A slow or missing AI degrades the proposal, never the capture (story 24, ADR 0013).

No priority order across these lines has been stated (inferred). When two clash in a way not listed, read the «Considered Options» of the ADRs involved and bring the choice to the owner.
