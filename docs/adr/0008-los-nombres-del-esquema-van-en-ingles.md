---
status: accepted
---

# Los nombres del esquema van en inglés; el glosario sigue en español

Fecha: 2026-12-01

Las tablas, las columnas y los valores fijos del almacén se escriben en inglés (`movement`, `split`, `status = 'pending'`). El glosario del dominio sigue en español y sigue siendo el idioma en que se habla del sistema y el que ve el dueño en la interfaz. Los datos también siguen en español: nombres de cuentas y categorías, descripciones, comercios y conceptos. Lo decidió el dueño en "Esquema del almacén"; el borrador iba en español.

## Considered Options

- **Nombres en español, como el glosario.** Era el borrador: una sola lista de palabras, y términos como "por cobrar", "juntar", "sin liquidar" o "esperado" no necesitan traducción. Descartado por el dueño: el código va en inglés y prefiere un solo idioma en todo lo que no ve el usuario.

## Consequences

- Hay dos vocabularios y hay que mantener la equivalencia. Vive en los comentarios de `esquema.sql`: cada tabla y cada columna que corresponde a un término del glosario lo nombra.
- Equivalencias que no son evidentes: parte → `split`; origen → `asset`; tope → `cap`; por cobrar → `expected_refund_cents`; pareja de un traspaso → `pair_id`; juntar una línea → `statement_line.movement_id`; liquidación de tarjeta → `settlement`; carga de la tarjeta virtual → `topup`; lo puesto → `capital_cents`; fianza guardada → `deposit_cents`; esperado → `expected`.
- "Origen" queda solo como término del glosario (lo que paga una renta). Cómo entró un movimiento se llama `source` y de dónde sale una propuesta del código, `basis`: en los tickets las tres cosas se llamaban "origen".
- La API puede usar los mismos nombres que el almacén. Los textos de la interfaz salen del glosario, no del esquema.
- Renombrar después obliga a tocar el esquema, todas las vistas, la API y el front a la vez.

## Nota del 2026-12-07: la equivalencia vive también en el glosario

En "Destino de las piezas actuales" el dueño decidió que la spec y los tickets van en inglés. Cada entrada del glosario lleva ahora su nombre inglés (`_English_`), el mismo que usa el código. El glosario y los ADR siguen en español.
