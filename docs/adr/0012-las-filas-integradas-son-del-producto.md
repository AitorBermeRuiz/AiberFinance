---
status: accepted
---

# Las reglas y plantillas integradas son del producto, no de los datos de arranque

Fecha: 2026-12-17

Las reglas integradas (la del cajero y la de la categoría en el concepto) y las plantillas integradas de extracto (Openbank cuenta, Openbank tarjeta de crédito, CaixaBank cuenta) las trae el producto: están en `service/src/aiberfinance/built_in.sql`, que corre después de `schema.sql` y antes de los datos de arranque, en la misma transacción. Los datos de arranque (`AIBERFINANCE_STARTUP_DATA`) son solo del dueño: sus cuentas, tarjetas y categorías. Los reales son privados; `service/demo/startup.sql` es su versión inventada. Se decidió al revisar el ticket #76 del hito 3: las reglas integradas estaban en `service/demo/startup.sql`, así que un almacén real, creado con los datos privados del dueño, habría arrancado sin ellas.

## Considered Options

- **En los datos de arranque.** Era como estaban. Descartado: cada almacén las necesita, y el fichero real de arranque no está en el repo para llevarlas.
- **Dentro de `schema.sql`.** Descartado: `schema.sql` dice qué forma tiene el almacén, y estas son filas. Se guardan aparte, pero cuentan igual para la versión del almacén.

## Consequences

- Un almacén nuevo tiene las filas integradas con cualquier dato de arranque, y también sin ninguno. Lo fija `service/tests/test_opening_a_store_with_the_built_in_rows.py`.
- Cambiar `built_in.sql` es cambiar la versión del almacén, igual que cambiar `schema.sql`: el hash de `SCHEMA_SHA256` cubre los dos ficheros. Tras subir `SCHEMA_VERSION`, `make schema-hash` lo vuelve a apuntar.
- Una regla o plantilla nueva que deba tener todo almacén va en `built_in.sql`; lo que sea del dueño va en sus datos de arranque.
