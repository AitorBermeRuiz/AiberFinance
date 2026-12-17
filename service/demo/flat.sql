-- Made-up, for the demo store only: the category the rented flat's expenses are in. It
-- points to the asset the start-up data makes, so a payment in it counts as the flat's.
INSERT INTO category (name, kind, description, asset_id) VALUES
  ('Piso', 'expense', 'Lo que paga el piso alquilado.', (SELECT id FROM asset WHERE name = 'Piso Ejemplo'));
