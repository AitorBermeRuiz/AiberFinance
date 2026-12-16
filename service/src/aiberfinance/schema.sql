-- The store schema (spec #3, "Store schema"). Applied once, to a new store.
--
-- Conventions
--   * Tables, columns and fixed values are in English (ADR 0008). Each comment
--     names the GLOSSARY.md term it stands for.
--   * Money: integer cents in columns ending in _cents (7243 = 72,43 €, ADR 0007).
--   * Days: 'YYYY-MM-DD'. Months: 'YYYY-MM'. Times: 'HH:MM'. Moments: 'YYYY-MM-DD HH:MM'.
--   * Closed lists (split kind, status, card kind...) have a CHECK. Open lists
--     (source, basis, remembered.kind, change_log.action) do not: in SQLite,
--     adding a value to a CHECK means rebuilding the table.
--   * Nothing computed is stored: it lives in views and service code.
--   * No text holds account numbers, card numbers, tax ids or mandate
--     references: they are trimmed before storing (ADR 0009).
--   * The owner's data (account and category names, descriptions, merchants,
--     memos) stays in Spanish: it is data, not schema names.
--   * The schema version lives in PRAGMA user_version, set by the store module.

-- ───────────────────────── Accounts ─────────────────────────

-- Account (glossary: cuenta): a place holding the owner's money. Cards are
-- NOT accounts (ADR 0004): they live in card, under the account they pay from.
CREATE TABLE account (
  id    INTEGER PRIMARY KEY,
  name  TEXT NOT NULL UNIQUE,
  kind  TEXT NOT NULL CHECK (kind IN ('bank', 'cash', 'investments')),
  -- The bank whose notices speak of it, as a notice's source names it
  -- ('openbank', 'caixabank'); none for cash or investments. Open list, no CHECK.
  bank  TEXT,
  -- Start date. The opening balance is the one just before that day.
  -- A movement dated earlier is history: it counts in its month's totals,
  -- but not in the balance.
  start_date             TEXT NOT NULL,
  opening_balance_cents  INTEGER NOT NULL DEFAULT 0
) STRICT;

-- Card (glossary: tarjeta): a way to pay from an account. NOT an account and
-- has no balance (ADR 0004). An account can hold several of the same kind.
CREATE TABLE card (
  id          INTEGER PRIMARY KEY,
  account_id  INTEGER NOT NULL REFERENCES account(id),
  kind        TEXT NOT NULL CHECK (kind IN ('debit', 'credit', 'virtual')),
  name        TEXT NOT NULL, -- the owner's name for it ("Tarjeta de crédito")
  -- The last four digits: only to tell which card a notice speaks of.
  -- They live here and nowhere else, and never leave the API or reach the AI.
  last4       TEXT CHECK (last4 GLOB '[0-9][0-9][0-9][0-9]'),
  -- The card's start date and its figure just before that day:
  -- credit, the unsettled amount; virtual, what was left; debit, nothing.
  -- A purchase dated earlier is history: it does not count in the unsettled.
  start_date     TEXT NOT NULL,
  opening_cents  INTEGER NOT NULL DEFAULT 0
) STRICT;

-- ───────────────────── Categories, caps and assets ─────────────────────

-- Asset (glossary: origen): something the owner holds that pays a rent.
-- A second flat would be another row.
CREATE TABLE asset (
  id             INTEGER PRIMARY KEY,
  name           TEXT NOT NULL UNIQUE,
  permanent      INTEGER NOT NULL DEFAULT 0 CHECK (permanent IN (0, 1)), -- cannot be removed
  capital_cents  INTEGER, -- glossary: lo puesto; written by the owner
  deposit_cents  INTEGER  -- glossary: fianza guardada; written by the owner
) STRICT;

-- Loan balance (glossary: deuda del préstamo): dated entries; two of them
-- give what was paid back.
CREATE TABLE loan_balance (
  asset_id      INTEGER NOT NULL REFERENCES asset(id),
  date          TEXT NOT NULL,
  amount_cents  INTEGER NOT NULL,
  PRIMARY KEY (asset_id, date)
) STRICT;

-- Category (glossary: categoría).
CREATE TABLE category (
  id           INTEGER PRIMARY KEY,
  name         TEXT NOT NULL UNIQUE,
  kind         TEXT NOT NULL CHECK (kind IN ('expense', 'income')),
  description  TEXT NOT NULL, -- sent to the AI and shown in the app
  permanent    INTEGER NOT NULL DEFAULT 0 CHECK (permanent IN (0, 1)), -- cannot be removed (Otros, Piso)
  -- Expense categories only. A category with an asset is outside personal
  -- totals: its expenses are what that asset paid.
  asset_id     INTEGER REFERENCES asset(id),
  -- 0: what is in this category counts in no expense, income, budget or asset
  -- figure; only in the balance. For money kept and returned (a deposit that
  -- passes through the bank).
  counts_in_totals  INTEGER NOT NULL DEFAULT 1 CHECK (counts_in_totals IN (0, 1)),
  -- Removing a category does not delete the row: it is retired from this
  -- month. Its movements move to another one, and its caps for earlier months
  -- are kept, so those months' budgets do not change.
  retired_from_month  TEXT,
  CHECK (permanent = 0 OR retired_from_month IS NULL),
  CHECK (asset_id IS NULL OR kind = 'expense')
) STRICT;

-- Otros and Otros ingresos are fixed by the spec: the last step when proposing an
-- expense and an incoming payment. They cannot be removed. Every other category is the
-- owner's start-up data.
INSERT INTO category (name, kind, description, permanent) VALUES
  ('Otros', 'expense', 'Lo que no encaja en ninguna otra categoría.', 1),
  ('Otros ingresos', 'income', 'Cualquier otro ingreso.', 1);

-- Cap (glossary: tope) of an expense category, from the month it is valid.
-- A month's cap is the row with the highest from_month not after it, while
-- the category is not retired that month.
CREATE TABLE cap (
  category_id   INTEGER NOT NULL REFERENCES category(id),
  from_month    TEXT NOT NULL,
  amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
  PRIMARY KEY (category_id, from_month)
) STRICT;

-- ───────────────────── Movements and splits ─────────────────────

-- Movement (glossary: movimiento). It has no kind: kind lives in its splits.
-- AUTOINCREMENT on movement, split and proposal: undoing a delete puts rows back by
-- id, so a deleted id must never be handed to a newer row.
CREATE TABLE movement (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id    INTEGER NOT NULL REFERENCES account(id),
  date          TEXT NOT NULL,  -- glossary: fecha, the real day
  time          TEXT,           -- when the source gives one (a notice, a card line)
  amount_cents  INTEGER NOT NULL CHECK (amount_cents <> 0), -- signed: negative = money out
  card_id       INTEGER REFERENCES card(id), -- the card it was paid with, if any
  -- How it came in. Today: 'captured', 'manual', 'statement', 'created',
  -- 'sheets'. Open list, no CHECK.
  source        TEXT NOT NULL,
  -- Read from the notice, the line or what the owner typed, already trimmed.
  -- A statement line's own text is not copied here: it lives in statement_line.
  merchant      TEXT, -- glossary: comercio
  contact       TEXT, -- glossary: contacto
  memo          TEXT, -- glossary: concepto
  -- Only when joining the statement corrected the amount: what the notice said.
  notice_amount_cents  INTEGER,
  status        TEXT NOT NULL CHECK (status IN ('pending', 'confirmed')),
  -- Transfer: the other side (ADR 0003). A movement is a transfer side if and
  -- only if it has a pair; a transfer has no splits.
  pair_id       INTEGER REFERENCES movement(id),
  -- Expected refund (glossary: por cobrar): the amount expected back from this
  -- expense. Kept after collection: what is still owed is computed.
  expected_refund_cents  INTEGER CHECK (expected_refund_cents > 0),
  note          TEXT,          -- the owner's note when choosing
  created_at    TEXT NOT NULL  -- when it entered the system
) STRICT;

CREATE INDEX movement_date ON movement (date);

-- Split (glossary: parte). Kind, category, refund link and asset live here
-- (ADR 0002). An expense has exactly one; an incoming payment one or more that
-- sum its amount; a transfer none.
CREATE TABLE split (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  movement_id   INTEGER NOT NULL REFERENCES movement(id) ON DELETE CASCADE,
  amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0), -- always positive
  kind          TEXT NOT NULL CHECK (kind IN ('expense', 'income', 'refund')),
  category_id   INTEGER REFERENCES category(id), -- expense and income; a refund counts in its expense's
  refund_of_id  INTEGER REFERENCES movement(id), -- refund: the (whole) expense it pays back
  asset_id      INTEGER REFERENCES asset(id),    -- rent income: its asset
  CHECK ((kind = 'refund') = (refund_of_id IS NOT NULL)),
  CHECK ((kind = 'refund') = (category_id IS NULL)),
  CHECK (asset_id IS NULL OR kind = 'income')
) STRICT;

CREATE INDEX split_movement ON split (movement_id);
CREATE INDEX split_refund_of ON split (refund_of_id);

-- ───────────────────── Statements and lines ─────────────────────

-- Statement template (glossary: plantilla, ADR 0005): how a bank's statement
-- file is laid out.
CREATE TABLE statement_template (
  id           INTEGER PRIMARY KEY,
  name         TEXT NOT NULL UNIQUE,
  built_in     INTEGER NOT NULL DEFAULT 0 CHECK (built_in IN (0, 1)),
  definition   TEXT NOT NULL, -- JSON: which column holds each datum, how dates and amounts are written
  approved_at  TEXT           -- when the owner approved it (empty for built-in ones)
) STRICT;

-- The built-in templates. definition: the bank; the table it is and its encoding; the
-- header of each column read; how dates and amounts are written; whether the newest line
-- comes first; and where the day it covers up to is written (a pattern with its date).
INSERT INTO statement_template (name, built_in, definition) VALUES
  ('Openbank, cuenta', 1, '{
    "bank": "openbank",
    "table": "html",
    "encoding": "iso-8859-1",
    "columns": {
      "booking_date": "Fecha Operación",
      "value_date": "Fecha Valor",
      "text": "Concepto",
      "amount": "Importe",
      "balance": "Saldo"
    },
    "date_format": "%d/%m/%Y",
    "decimal_mark": ",",
    "newest_first": true,
    "covers_until": "Fecha de descarga:\\s*(\\d{2}/\\d{2}/\\d{4})"
  }'),
  -- Credit card file: "figures" are read by label outside the lines; "card" its kind.
  ('Openbank, tarjeta de crédito', 1, '{
    "bank": "openbank",
    "card": "credit",
    "table": "html",
    "encoding": "iso-8859-1",
    "columns": {"booking_date": "Fecha Operación", "time": "Hora", "text": "Concepto", "amount": "Importe"},
    "figures": {"total": "Total", "limit": "Límite:", "available": "Disponible:"},
    "date_format": "%d-%m-%Y",
    "decimal_mark": ",",
    "newest_first": true,
    "covers_until": "Fecha descarga:\\s*(\\d{2}/\\d{2}/\\d{4})",
    "covers_until_format": "%d/%m/%Y"
  }'),
  -- A binary Excel with typed cells; "Más datos" is read with the text; no download day.
  ('CaixaBank, cuenta', 1, '{
    "bank": "caixabank",
    "table": "xls",
    "columns": {
      "booking_date": "Fecha",
      "value_date": "Fecha valor",
      "text": "Movimiento",
      "more_text": "Más datos",
      "amount": "Importe",
      "balance": "Saldo"
    },
    "date_format": "%d/%m/%Y",
    "decimal_mark": ",",
    "newest_first": true
  }');

-- Statement (glossary: extracto): one uploaded file.
CREATE TABLE statement (
  id               INTEGER PRIMARY KEY AUTOINCREMENT, -- undo deletes an upload by id
  account_id       INTEGER NOT NULL REFERENCES account(id),
  card_id          INTEGER REFERENCES card(id), -- empty: the account's; otherwise that credit card's
  template_id      INTEGER NOT NULL REFERENCES statement_template(id),
  file_name        TEXT NOT NULL,
  covers_until     TEXT NOT NULL, -- download day: what has arrived is known up to it
  uploaded_at      TEXT NOT NULL,
  -- Credit card statements only: they check the unsettled figure.
  total_cents      INTEGER,
  limit_cents      INTEGER,
  available_cents  INTEGER
) STRICT;

-- Statement line (glossary: línea): one row of a statement. All are kept.
CREATE TABLE statement_line (
  id             INTEGER PRIMARY KEY AUTOINCREMENT, -- undo deletes an upload's lines by id
  statement_id   INTEGER NOT NULL REFERENCES statement(id),
  account_id     INTEGER NOT NULL REFERENCES account(id), -- repeated from the statement on purpose:
  card_id        INTEGER REFERENCES card(id),              -- needed to recognise a line already uploaded
  position       INTEGER NOT NULL, -- order in the file, from the oldest (1) to the newest
  booking_date   TEXT NOT NULL,    -- the bank's operation date
  value_date     TEXT,             -- the credit card file has none
  time           TEXT,             -- credit card lines only
  text           TEXT NOT NULL,    -- the bank's text, trimmed
  detail         TEXT,             -- a second text column, when the bank has one
  amount_cents   INTEGER NOT NULL, -- signed
  balance_cents  INTEGER,          -- balance after the line; the credit card file has none
  repeat_no      INTEGER NOT NULL DEFAULT 1, -- 1, 2, 3... among identical lines of one file
  -- 'settlement' (card settlement) and 'topup' (virtual card top-up) are the
  -- two line kinds without a movement (ADR 0004).
  kind           TEXT NOT NULL DEFAULT 'normal' CHECK (kind IN ('normal', 'settlement', 'topup')),
  -- The movement it is joined to (glossary: juntar). Deleting the movement leaves the
  -- line without one: the bank still wrote it.
  movement_id    INTEGER REFERENCES movement(id) ON DELETE SET NULL,
  -- Settlement or top-up: the card it settles or tops up.
  for_card_id    INTEGER REFERENCES card(id),
  CHECK (kind = 'normal' OR movement_id IS NULL),
  CHECK ((kind = 'normal') = (for_card_id IS NULL))
) STRICT;

-- How a line already uploaded is recognised: uploading a file twice adds nothing.
CREATE UNIQUE INDEX line_already_uploaded ON statement_line (
  account_id, ifnull(card_id, 0), booking_date, ifnull(value_date, ''), ifnull(time, ''),
  text, ifnull(detail, ''), amount_cents, ifnull(balance_cents, ''), repeat_no
);

-- A movement is joined to one line at most.
CREATE UNIQUE INDEX line_one_movement ON statement_line (movement_id) WHERE movement_id IS NOT NULL;

-- ───────────────────── Rules, recurring payments and proposals ─────────────────────

-- Rule (glossary: regla). With a frequency it is also a recurring payment
-- (glossary: pago recurrente).
CREATE TABLE rule (
  id            INTEGER PRIMARY KEY,
  kind          TEXT NOT NULL CHECK (kind IN ('expense', 'income', 'refund', 'built_in')),
  -- Built-in rules only: which one ('atm', 'category_in_memo'). What it does
  -- is code; deleting the row turns it off.
  built_in_code  TEXT UNIQUE,
  match_text    TEXT,    -- expense: the merchant contains this; income and refund: the contact
  amount_cents  INTEGER, -- exact amount, optional
  display_name  TEXT,    -- the owner's name for the merchant, also shown in Recurring
  category_id   INTEGER REFERENCES category(id), -- expense and income
  asset_id      INTEGER REFERENCES asset(id),    -- rent income: its asset
  refund_merchant  TEXT, -- refund: pays back the latest expense at this merchant
  -- Recurring payment: an expense rule with a frequency.
  frequency     TEXT CHECK (frequency IN ('monthly', 'yearly')),
  month         INTEGER CHECK (month BETWEEN 1 AND 12), -- yearly only: the month it falls in
  -- As written by the owner (or taken from the expense marked "it repeats").
  -- Once there is a real charge, amount, day and account follow the last
  -- charge: they are not copied here.
  day                     INTEGER CHECK (day BETWEEN 1 AND 31),
  recurring_amount_cents  INTEGER,
  account_id              INTEGER REFERENCES account(id),
  from_month    TEXT,    -- expected from this month
  until_month   TEXT,    -- "I no longer pay it": the first month it is not expected
  created_at    TEXT NOT NULL,
  CHECK ((kind = 'built_in') = (built_in_code IS NOT NULL)),
  CHECK (frequency IS NULL OR kind = 'expense'),
  CHECK ((ifnull(frequency, '') = 'yearly') = (month IS NOT NULL))
) STRICT;

-- Proposal (glossary: propuesta) and its log: what the code proposed (and
-- why) and what the AI proposed, one row per proposed split. Rows stay as
-- proposed when the owner corrects: the choice is what split (or the pair,
-- for a transfer) holds, and the owner's note is on the movement. It also
-- says which rule classified each expense: expected payments come from there.
CREATE TABLE proposal (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  movement_id   INTEGER NOT NULL REFERENCES movement(id) ON DELETE CASCADE,
  author        TEXT NOT NULL CHECK (author IN ('code', 'ai')),
  -- Where it comes from. Today: 'rule', 'built_in', 'memory', 'expected_exact',
  -- 'expected', 'search', 'series', 'rule_expected', 'ai', and 'fallback' for
  -- Otros or Otros ingresos when no step applies. Open list, no CHECK.
  basis         TEXT,
  rule_id       INTEGER REFERENCES rule(id) ON DELETE SET NULL,
  amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
  kind          TEXT NOT NULL CHECK (kind IN ('expense', 'income', 'refund', 'transfer')),
  category_id   INTEGER REFERENCES category(id),
  refund_of_id  INTEGER REFERENCES movement(id) ON DELETE SET NULL,
  asset_id      INTEGER REFERENCES asset(id),
  account_id    INTEGER REFERENCES account(id), -- transfer: the other account
  created_at    TEXT NOT NULL
) STRICT;

CREATE INDEX proposal_movement ON proposal (movement_id);

-- Memory (glossary: memoria) has no table: it is "the last thing confirmed in
-- the same case", computed from confirmed movements.

-- Advance notice (glossary: aviso previo) of a direct debit: not a movement
-- and creates none. Which recurring payment it matches is computed.
CREATE TABLE advance_notice (
  id            INTEGER PRIMARY KEY,
  account_id    INTEGER NOT NULL REFERENCES account(id),
  issuer        TEXT NOT NULL,
  amount_cents  INTEGER NOT NULL,
  due_date      TEXT NOT NULL, -- the announced day of the charge
  received_at   TEXT NOT NULL,
  ignored_at    TEXT           -- the owner ignored the "does it repeat?" card
) STRICT;

-- ───────────────────── What is remembered without being a movement ─────────────────────

CREATE TABLE remembered (
  -- Today: 'surplus_notified', 'repeat_dismissed', 'they_are_two',
  -- 'backup_confirmed', 'backup_tested'. Open list, no CHECK.
  kind         TEXT NOT NULL,
  subject      TEXT NOT NULL, -- e.g. surplus_notified: the month; repeat_dismissed: the merchant
  detail       TEXT,          -- e.g. surplus_notified: the surplus sent, in cents
  happened_at  TEXT NOT NULL,
  PRIMARY KEY (kind, subject)
) STRICT;

-- What undo needs. What the owner deletes ("it didn't exist") is really
-- deleted from its table; here it stays as it was, in case of undo.
CREATE TABLE change_log (
  id           INTEGER PRIMARY KEY,
  changed_at   TEXT NOT NULL,
  -- Today: 'confirm', 'correct', 'delete', 'join', 'unjoin', ... Open list, no CHECK.
  action       TEXT NOT NULL,
  summary      TEXT NOT NULL, -- what the owner reads: "Borrado Supermercado Ejemplo 12,40 € del 03/11"
  before_json  TEXT NOT NULL, -- JSON: the touched rows, as they were
  undone_at    TEXT
) STRICT;

-- ───────────────────── Reminders ─────────────────────

-- A device registered for reminders (glossary: recordatorio): the browser's
-- push endpoint and keys.
CREATE TABLE push_device (
  id             INTEGER PRIMARY KEY,
  endpoint       TEXT NOT NULL UNIQUE,
  p256dh         TEXT NOT NULL,
  auth           TEXT NOT NULL,
  registered_at  TEXT NOT NULL
) STRICT;
