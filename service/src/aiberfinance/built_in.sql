-- What every store has, whatever its start-up data: the built-in statement templates and
-- the built-in rules. Run after schema.sql, before the start-up data, in the same
-- transaction. Together with schema.sql it defines what a store of its version holds.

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

-- The built-in rules: what each does is code, and deleting its row turns it off.
INSERT INTO rule (kind, built_in_code, created_at) VALUES
  ('built_in', 'atm', '2026-11-01 00:00'),
  ('built_in', 'category_in_memo', '2026-11-01 00:00');
