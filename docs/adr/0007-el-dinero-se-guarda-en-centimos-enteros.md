---
status: accepted
---

# El dinero se guarda en céntimos enteros

Fecha: 2026-12-01

Toda cifra de dinero del almacén es un número entero de céntimos, en columnas cuyo nombre acaba en `_cents`: 7243 es 72,43 €. El importe de un movimiento lleva signo (negativo si sale dinero); el de una parte es siempre positivo y su clase dice cómo cuenta. Lo decidió el dueño en "Esquema del almacén".

El motivo es que cada cifra tiene que cuadrar al céntimo con el extracto del banco, y SQLite no tiene un tipo decimal.

## Considered Options

- **Texto decimal ("72.43").** Se lee tal cual en un visor, pero SQLite no lo suma con exactitud: todos los totales, que hoy son vistas, tendrían que calcularse fuera de la base.
- **Número con decimales (REAL).** Descartado: es coma flotante y las sumas pierden céntimos; un mes dejaría de cuadrar por un céntimo sin que falte ninguna línea.
- **Céntimos enteros más vistas que enseñan euros.** No hace falta: quien enseña las cifras es la interfaz, que ya formatea.

## Consequences

- Los totales son sumas exactas dentro de la base. Con noviembre de 2026 cargado, las vistas dan las cifras decididas sin redondear nada.
- Quien abra el fichero con un visor tiene que dividir entre 100. El sufijo `_cents` lo avisa en cada columna.
- La API y el front trabajan también en céntimos enteros; solo se formatea al enseñar.
- Todo el sistema supone una sola moneda, el euro. Una compra en otra moneda entra por lo que el banco cargó en euros.
- Cambiarlo obligaría a reescribir todas las columnas de dinero, todas las vistas y todo lo ya guardado.
