<div align="center">

<img src="../web/public/logo.svg" width="48" alt="AiberFinance logo" />

# How AiberFinance is built

<p>From the outside in: what surrounds the system, its parts, one purchase followed through the code, and the decisions behind it.</p>

<p><strong>English</strong> &bull; <a href="ARCHITECTURE.es.md">Español</a></p>

<p><a href="../README.md">README</a> &bull; <a href="FEATURES.md">Features</a> &bull; <strong>Architecture</strong></p>

</div>

---

One person uses AiberFinance, on their own server, and every cent must match the bank. Those facts explain most of what follows: one service, one file of data, no login, and exact arithmetic instead of estimates.

**Contents:** [the system and what surrounds it](#the-system-and-what-surrounds-it) · [the three parts](#the-three-parts) · [the areas of the service](#the-areas-of-the-service) · [a purchase, from notice to squared month](#a-purchase-from-notice-to-squared-month) · [the data model](#the-data-model) · [where the AI takes part](#where-the-ai-takes-part) · [rules that hold everywhere](#rules-that-hold-everywhere) · [how it is tested](#how-it-is-tested) · [where a change goes](#where-a-change-goes) · [the main decisions](#the-main-decisions)

## The system and what surrounds it

**The app never connects to the bank.** What the bank sends to its customer reaches the service in two ways: notices, forwarded by a workflow engine, and statements, uploaded by the owner.

```mermaid
flowchart LR
  bank["Bank"] -- "notices" --> phone["Phone and email"]
  phone --> flows["Workflow engine<br/>(private repo)"]
  flows -- "raw text + token" --> app["AiberFinance"]
  bank -- "statement file" --> owner["Owner's browser"]
  owner <-- "private network" --> app
  app -. "masked questions" .-> ai["External AI"]
  app -. "encrypted reminders" .-> push["Browsers' push services"]
  app -- "encrypted backup" --> folder["Backup folder"]
  folder -- "taken outside by" --> flows
```

- **The workflow engine** is the only public door. It forwards each notice untouched and understands none of it: reading it is the service's job. Its workflows live in a private repository, and [a written contract](workflows-contract.md) is all the two repositories share.
- **The AI and the push services** are optional. Without them the app works, with fewer proposals, no reminders and only the statements it already knows.
- **The app has no login**, so the service publishes no port: the owner reaches it through a private network.

## The three parts

**The service owns the data and every rule about it; the web shows and asks.** Other programs go through its API and never open the store.

```mermaid
flowchart LR
  subgraph browser["Browser"]
    screens["Screens<br/>React + TypeScript"]
    worker["Service worker<br/>last data seen"]
  end
  subgraph server["Server"]
    proxy["Web container<br/>app files, forwards /api"]
    api["Service<br/>FastAPI"]
    jobs["Daily jobs<br/>backup, reminders"]
    store[("Store<br/>one SQLite file")]
  end
  screens --> worker --> proxy --> api --> store
  jobs --> store
  api --- jobs
```

- **The service** (`service/`) is a Python API. Totals, proposals and checks are computed here, and the daily jobs run inside the same process.
- **The web** (`web/`) has one folder per screen in `web/src/screens/`. It shows and sends, and leaves the totals to the service. Its TypeScript types are generated from the API's own description, and a check fails when they fall out of step.
- **The store** is a single SQLite file, which one user never outgrows and a backup copies whole.

Browser and service share one address, because the web container forwards `/api`. Offline, the service worker answers with the last response it kept. [The development guide](development.md) explains how to run each part.

## The areas of the service

**The code is grouped by what the system does, not by technical layer.** Each area is a package in `service/src/aiberfinance/` with the same file names inside: `routes.py` holds its endpoints, `schemas.py` the models they take and give, and the other modules its logic.

| Area | What it owns |
|---|---|
| `capture` | Reading notices and cash, duplicates, advance notices, and the question "is it the one you entered?" |
| `inbox` | What waits for the owner, and the answers: confirm, correct, split, transfer |
| `movements` | Finding, reading, entering and deleting movements; the arithmetic of a split |
| `rules` | The owner's rules, the built-in ones, and the order in which a proposal is worked out |
| `recurring` | Payments that repeat, and whether each one is expected, arrived or missing |
| `statements` | Reading bank files, what their lines mean, and the reconciliation |
| `accounts` | Accounts and cards, with their balances and start dates |
| `budget` | Categories, caps, the month and the year |
| `totals` | The summary and the net worth |
| `assets` | The rented flat: month, year, return and the figures the owner writes |
| `changes` | The list of recent changes, and undoing one |
| `reminders`, `backups` | The two notifications, and the encrypted nightly copy |
| `deploy` | Which commit is running |
| `ai` | The port to the external AI and its providers |
| `shared` | What all of them use: trimming, merchant names, the clock, the scheduler |

`api.py` builds the application from them. Below all of them, `store/` is the only package that touches SQLite.

```mermaid
flowchart TB
  http["api.py<br/>token, refusals"] --> routes["routes.py of each area"]
  routes --> logic["Logic of the area"]
  logic --> shared["shared/"]
  logic --> port["ai/port.py"]
  port --> provider["ai/providers/"]
  logic --> store["store/"]
  store --> file[("SQLite")]
```

## A purchase, from notice to squared month

**This is the path most of the data takes.** You pay 12.40 € at a supermarket, and the bank sends its usual notice.

```mermaid
sequenceDiagram
  participant W as Workflow engine
  participant C as capture
  participant R as rules
  participant A as AI
  participant S as store
  participant O as Owner (web)
  W->>C: raw notice + token
  C->>C: read, check duplicates, trim
  C->>R: propose a category
  R->>S: rule? what was confirmed last time?
  R->>A: category? (only without a rule)
  C->>S: pending movement + proposal
  O->>S: confirm, through inbox
  O->>S: upload the statement, through statements
  S->>S: line joins movement
  O->>S: is the month squared?
```

1. **The door.** `POST /api/capture/notices` arrives. `api.py` checks the token before the body is even parsed.
2. **Reading.** `capture/notice_reader.py` matches the text against one pattern per kind of notice. No AI here: an amount is either read exactly or not at all. Text that matches nothing is answered `ignored`.
3. **Duplicates.** `RecentNotices`, in `capture/capture.py`, drops a notice that reads the same as one that entered less than a minute before.
4. **Trimming.** The card's last four digits find the card: an unknown one is ignored, and the statement will bring the purchase. Then `shared/trimming.py` cuts long numbers out of the texts before anything is stored.
5. **Proposing.** `propose_expense`, in `rules/proposals.py`, applies the owner's rule if there is one. Otherwise it asks memory and the AI: memory goes first, the AI second, and the category *Otros* (other) last.
6. **Storing.** `store.add_movement` writes the movement, its split and the proposal in one transaction. With a rule it is born confirmed; otherwise, pending. A friend's payment that was waiting for this expense is looked at again in the same step.
7. **Confirming.** The inbox shows it. The owner's tap reaches `confirm_movement`, in `inbox/inbox.py`, and `store.confirm` marks it confirmed and logs the change, so it can be undone.
8. **The statement.** At the end of the month, `upload_statements`, in `statements/statements.py`, finds the template that recognises the file and reads its lines. `store/line_joining.py` joins this purchase's line with the movement of the same account and card, for the same amount and at most three days apart. For a card, a line with another amount still joins when the day and the merchant leave only one candidate, and the movement takes the line's amount.
9. **Squaring.** `statements/reconciliation.py` runs its [four checks](FEATURES.md#reconciliation) each time the screen asks.

A line that joins nothing becomes a movement and goes through the same proposals, after two extra questions: is it a transfer between the owner's accounts, and does a built-in rule apply?

Money coming in has a longer search, in `rules/incoming_payments.py`, because it must decide which expense it pays back. It is an ordered list of steps, and the first one with an answer wins.

## The data model

**A movement says that money moved; its splits say what that money was.** So one payment can be part rent and part refund and still match one bank line.

```mermaid
erDiagram
  ACCOUNT ||--o{ CARD : "pays through"
  ACCOUNT ||--o{ MOVEMENT : holds
  MOVEMENT ||--o{ SPLIT : "is made of"
  CATEGORY |o--o{ SPLIT : files
  MOVEMENT |o--o{ SPLIT : "is refunded by"
  MOVEMENT |o--o| MOVEMENT : "transfer pair"
  CATEGORY ||--o{ CAP : "has, by month"
  ASSET |o--o{ SPLIT : "pays rent in"
  STATEMENT ||--o{ STATEMENT_LINE : contains
  STATEMENT_LINE |o--o| MOVEMENT : joins
  MOVEMENT ||--o{ PROPOSAL : "was proposed as"
  RULE |o--o{ PROPOSAL : makes
```

| Table | What to know |
|---|---|
| `movement` | One entry or exit of money, with a signed amount and a status: pending or confirmed. Both sides of a transfer are movements that point at each other, and they have no splits. |
| `split` | The kind (expense, income or refund) and the category. An expense has exactly one. A refund has no category: it points at the expense it pays back. |
| `card` | A way to pay from an account, with no balance. |
| `cap` | The most to spend in a category, valid from a month until the next one. |
| `statement_line` | Every row of every file, kept once, except those from before the account's start date. Card settlements and virtual card top-ups are marked and have no movement. |
| `rule` | The owner's order. With a frequency, it is also a recurring payment. |
| `proposal` | What the code and the AI proposed, and why. It stays when the owner chooses something else. |
| `asset` | What pays a rent, such as the flat. A category can belong to it: that is how an expense becomes the flat's. |
| `change_log` | The rows each change touched, as they were before. |

What can be computed is not stored: balances, totals, expected payments, memory and whether a month is squared come from the rows each time. [`schema.sql`](../service/src/aiberfinance/schema.sql) explains every table and column.

## Where the AI takes part

**The AI proposes and never decides.** It answers three questions, and every answer is checked before use:

| Question | What it receives | What counts as an answer |
|---|---|---|
| Which category is this expense? | Merchant, message, contact, amount, day and time, and the expense categories with their descriptions | One of those categories |
| What does this payment pay back? | The payment's contact, message, amount, day and time, and the recent expenses that still have something left | Some of those expenses, none beyond what it has left |
| How is this file laid out? | The first rows of a file no template reads | A template the code can read the file with, approved by the owner |

Long numbers are masked before any question leaves, and accounts and cards are never in it. The third question is asked once per format: from then on, code reads that bank's files.

**When it fails, nothing stops.** A capture waits five seconds for each answer and goes on with memory or *Otros*. An upload has more patience, with twenty seconds per question and a second try, but after five failures in a row it stops asking. The upload then says how many questions had no answer.

**An upload does not lock the store while the AI thinks.** It runs first as a rehearsal to collect its questions, asks them with the store free, and then runs for real with the answers. A notice that arrives meanwhile gets in. It does not work that way yet when a waiting payment is proposed again, because an expense arrived or was deleted, or another payment took its place: the AI is then asked with the store locked.

## Rules that hold everywhere

- **Money is whole cents.** 12.40 € is `1240`, in the store, the API and the web, and only the screen formats it.
- **Only `store/` touches SQLite.** Every write is one transaction, and a change that reads before it writes takes the write lock first, so nothing moves in between.
- **The owner's decisions can be undone.** A change records the rows it touched. Undoing puts them back in one transaction, and is refused if later work depends on them. Two things leave no such record: a movement entered by hand, which is deleted instead, and the approval of a new bank's format.
- **Private numbers are cut before storing.** Account and card numbers, tax ids and mandate references go from every bank text. Only a card's last four digits are kept, in its own row, and no API answer includes them. The cut must never change: a line already uploaded is recognised by its trimmed text.
- **The repository holds made-up data only.** The git hooks refuse a value that appears in the owner's private samples, on the machine that has them.
- **Code is in English and the interface in Spanish.** [`GLOSSARY.md`](../GLOSSARY.md), in Spanish, gives each term with its English name.

## How it is tested

**Tests drive the system from the outside, one file per behaviour.** A service test calls the HTTP API on a real store, so the code behind can be rearranged without touching it.

- **Any sequence of changes.** One test makes up long sequences of operations and checks that undoing the last one leaves every table as it was.
- **Any request.** Another sends whatever the API's description allows, looking for a failure.
- **The whole app.** End-to-end tests open the built web in a browser, at phone and computer size. Each has its own copy of the demo store on a fixed day, so they run in parallel and read the same on any date.
- **Where parts meet.** A check compares the web's types with the API, and another builds the containers and tries them as a server would.

`make check` runs what must pass before a change lands. [The development guide](development.md#checks) lists every check, the git hooks and what CI runs.

## Where a change goes

- **A new bank's statement** needs no code if the AI is on: the owner uploads a file, approves the preview, and the template is stored. Built-in support reads more, such as the real day of a purchase: it takes a template in `built_in.sql`, which changes the store's version, and a module in `statements/banks/`, named in `BANKS` in `statements/line_movements.py`.
- **A new bank's notices** need patterns in `capture/notice_reader.py`, the bank's name among the sources in `capture/schemas.py`, and its reader chosen in `capture/capture.py`. The contract changes first.
- **A new screen** is a folder in `web/src/screens/` and an entry in `web/src/app/App.tsx`. What it reads as it opens also goes in the list at the top of `web/src/offline/sw.ts`, or it opens empty offline. If it needs new data, the endpoint goes in the area that owns it.
- **A new AI provider** is a module in `ai/providers/`, a line in its registry and its library among the dependencies.

## The main decisions

Each has a record in [`docs/adr/`](adr), in Spanish, with the alternatives that were turned down.

| Decision | Why |
|---|---|
| [Build it, with SQLite, one service and a web app](adr/0001-almacen-e-interfaz-propios.md) | Ready-made tools lacked the pending state or the link between a refund and its expense, and another database server gives one user nothing. |
| [Split money coming in, never an expense](adr/0002-una-entrada-se-divide-en-partes.md) | One payment can be rent and a refund at once; one purchase in two categories did not happen in practice. |
| [Create the missing side of a transfer](adr/0003-el-lado-que-falta-de-un-traspaso-lo-crea-el-sistema.md) | Usually only one side is announced, and without the other the balances would be wrong until the statement. |
| [A card is not an account](adr/0004-las-tarjetas-no-son-cuentas.md) | What matters is what was spent in the month, on the day of the purchase, not when the bank settles the card. |
| [Code reads statements, the AI only describes a new format](adr/0005-el-extracto-lo-lee-el-codigo-con-una-plantilla.md) | A model can change a digit while copying hundreds of lines, and the file carries account numbers. |
| [Measure the flat by money in and out](adr/0006-el-piso-se-mide-por-el-dinero-que-entra-y-sale.md) | It gives a figure the owner can find in the bank, and a yearly tax stops spoiling the personal budget. |
| [Whole cents](adr/0007-el-dinero-se-guarda-en-centimos-enteros.md) | SQLite has no decimal type, and sums must be exact. |
| [English names in the schema](adr/0008-los-nombres-del-esquema-van-en-ingles.md) | One language for everything the user does not see. |
| [Store trimmed texts](adr/0009-el-almacen-guarda-los-textos-recortados.md) | Otherwise the store and every backup would carry full card numbers and the tax id. |
| [Two repositories, one contract](adr/0010-un-repo-publico-para-el-sistema-y-otro-privado-para-los-workflows.md) | Exported workflows carry credentials' ids and can drag real notices along. |
| [No fixed AI provider](adr/0011-la-ia-externa-no-se-ata-a-un-proveedor.md) | Changing model is a setting, and changing provider a small module. |
| [Built-in rules belong to the product](adr/0012-las-filas-integradas-son-del-producto.md) | Every new store needs them, whatever private data it starts with. |
| [Never wait for the AI with the store locked](adr/0013-la-ia-no-se-espera-con-el-almacen-bloqueado.md) | A notice that arrived during an upload was refused. |
| [Organise the service by area](adr/0014-el-servicio-se-organiza-por-areas.md) | Understanding one feature means opening one folder. |
