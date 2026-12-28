---
status: accepted
---

# Las tarjetas no son cuentas: la liquidación y la carga son líneas sin movimiento

Fecha: 2026-11-29

Una compra con la tarjeta de crédito o con la tarjeta virtual de prepago es un gasto de la cuenta de Openbank en la fecha de la compra. La liquidación mensual de la tarjeta de crédito y la carga de la tarjeta virtual aparecen como líneas en el extracto de la cuenta, pero no crean movimiento ni cuentan en nada. Lo decidió el dueño: lo que mira es cuánto ha gastado en el mes, y no quiere que la liquidación cuente para nada.

## Considered Options

- **La tarjeta de crédito como cuenta con saldo propio y la liquidación como traspaso.** Es el modelo habitual: cada línea de cada extracto sería un movimiento y el saldo de cada cuenta sería el del banco. Descartado por el dueño el 2026-11-29. Los gastos, ingresos y diferencia del mes son idénticos en los dos modelos; solo cambian los saldos.
- **Juntar cada carga de la tarjeta virtual con su compra por el importe.** Descartado: falla si se carga una cifra distinta de la compra, y puede haber una compra pequeña sin ninguna carga en el extracto.

## Consequences

- El saldo de Openbank en el sistema no es el que enseña el banco. La cuenta que los une es: saldo del banco, menos lo sin liquidar, más lo que queda en la tarjeta virtual, igual al saldo del sistema. Con cifras inventadas: 150,00 € en el banco menos 900,00 € sin liquidar da -750,00 €.
- La conciliación tiene dos clases de línea que se guardan sin movimiento. Hay que guardarlas igualmente: sin ellas no se puede calcular lo sin liquidar ni comprobar que los saldos del extracto encadenan.
- Lo sin liquidar se comprueba con el extracto de la tarjeta de crédito (límite menos disponible). La tarjeta virtual no tiene extracto: sus compras nunca quedan conciliadas.
- Al arrancar hacen falta dos cifras iniciales además del saldo: lo sin liquidar y lo que queda en la tarjeta virtual.
- Quien lea el esquema esperará una cuenta por tarjeta. No la hay a propósito: no "arreglarlo" sin volver a preguntar al dueño.

## Nota del 2026-12-03: las tarjetas tienen tabla propia

En "Esquema del almacén" el dueño eligió guardar las tarjetas en una tabla, para que quepa una segunda tarjeta de crédito sin migrar. Nada de lo de arriba cambia: una tarjeta sigue sin ser una cuenta y sin tener saldo. La tabla guarda de qué cuenta paga, su clase, un nombre, sus cuatro últimas cifras, su día de arranque y su cifra inicial (lo sin liquidar en la de crédito; lo que queda en la virtual). Cada línea de liquidación o de carga dice a qué tarjeta corresponde. Quien lea el esquema y vea la tabla: no es una cuenta, a propósito.

## Nota del 2026-12-28: el dinero que vuelve de la tarjeta virtual

La descarga de la tarjeta virtual (`DESCARGA TARJETA PREPAGO` en Openbank) es la misma clase de línea que la carga, con el importe en positivo: tampoco crea movimiento, y baja lo que queda en la tarjeta.
