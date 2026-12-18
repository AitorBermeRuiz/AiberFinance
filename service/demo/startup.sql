-- Made-up start-up data: invented accounts, cards and category descriptions in the
-- real shape. API tests start from it, and generate.py builds on it the demo store
-- that local development and the end-to-end tests run on.
-- The owner's real start-up data is private and never enters the repo.
-- Loaded once, into a new store, in the same transaction that creates it.
-- Otros and Otros ingresos come with the schema: they are fixed by the spec, not start-up
-- data.

INSERT INTO account (name, kind, bank, start_date, opening_balance_cents) VALUES
  ('Openbank', 'bank', 'openbank', '2026-11-01', 150000),
  ('CaixaBank', 'bank', 'caixabank', '2026-11-01', 80000),
  ('Efectivo', 'cash', NULL, '2026-11-01', 5000),
  ('Inversiones', 'investments', NULL, '2026-11-01', 1000000);

INSERT INTO card (account_id, kind, name, last4, start_date, opening_cents) VALUES
  ((SELECT id FROM account WHERE name = 'Openbank'), 'debit', 'Tarjeta de débito', '0000', '2026-11-01', 0),
  ((SELECT id FROM account WHERE name = 'Openbank'), 'credit', 'Tarjeta de crédito', '0001', '2026-11-01', 12000),
  ((SELECT id FROM account WHERE name = 'Openbank'), 'virtual', 'Tarjeta virtual', '0002', '2026-11-01', 3000),
  ((SELECT id FROM account WHERE name = 'CaixaBank'), 'debit', 'Tarjeta CaixaBank', '0003', '2026-11-01', 0);

INSERT INTO category (name, kind, description) VALUES
  ('Alimentación', 'expense', 'Supermercados y tiendas de comida.'),
  ('Transporte', 'expense', 'Gasolina, aparcamiento, transporte público y taxis.'),
  ('Ocio', 'expense', 'Restaurantes, bares, cine, viajes y deporte.'),
  ('Hogar', 'expense', 'Muebles, limpieza y cosas para la casa.'),
  ('Ropa', 'expense', 'Ropa y calzado.'),
  ('Formación', 'expense', 'Libros y cursos.'),
  ('Suscripciones', 'expense', 'Servicios que se pagan cada mes o cada año.'),
  ('Cuidado personal', 'expense', 'Peluquería, farmacia y cuidado personal.'),
  ('Nómina', 'income', 'El sueldo.'),
  ('Rentas', 'income', 'El alquiler que se cobra.');

-- A cap for every expense category, from before any month the demo holds (amounts in cents).
INSERT INTO cap (category_id, from_month, amount_cents)
SELECT id, '2020-01', CASE name
  WHEN 'Alimentación' THEN 32000
  WHEN 'Transporte' THEN 12000
  WHEN 'Ocio' THEN 18340
  WHEN 'Hogar' THEN 15000
  WHEN 'Ropa' THEN 9000
  WHEN 'Formación' THEN 6000
  WHEN 'Suscripciones' THEN 4000
  WHEN 'Cuidado personal' THEN 7000
  ELSE 20000 -- Otros
END FROM category WHERE kind = 'expense';

-- The rented flat: the rent's income rule points to it.
INSERT INTO asset (name) VALUES ('Piso Ejemplo');

-- The flat's expense category: permanent, it points to the flat's asset, and its cap is the
-- flat's planned figure, never in the budget.
INSERT INTO category (name, kind, description, permanent, asset_id) VALUES
  ('Piso', 'expense', 'Lo que paga el piso alquilado.', 1,
   (SELECT id FROM asset WHERE name = 'Piso Ejemplo'));
INSERT INTO cap (category_id, from_month, amount_cents)
  VALUES ((SELECT id FROM category WHERE name = 'Piso'), '2020-01', 30000);
