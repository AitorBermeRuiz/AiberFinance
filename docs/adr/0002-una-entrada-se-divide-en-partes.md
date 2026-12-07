---
status: accepted
---

# Una entrada de dinero se divide en partes

Fecha: 2026-11-17

Una entrada de dinero puede dividirse en partes. Cada parte tiene su importe y es un ingreso o un reembolso de un gasto concreto; las partes suman el importe recibido. En la cuenta sigue habiendo un solo movimiento, que es lo que cuenta en el saldo y lo que se compara con el extracto. La mayoría de las entradas tienen una sola parte.

Esto corrige la regla con la que se cerró el vocabulario ("todo movimiento es de exactamente una clase"). El motivo son tres casos del día a día del dueño que esa regla no podía registrar bien (las cifras son inventadas):

- Un Bizum que devuelve dos gastos a la vez: 75 € por "50 cena 25 copas".
- Un Bizum que mezcla ingreso y reembolso: 530 € del inquilino, 500 € de alquiler y 30 € de una luz que había pagado el dueño.
- Una entrada mayor que lo que queda por devolver del gasto: lo que sobra tiene que contar como algo.

## Considered Options

- **Mantener una sola clase por movimiento.** Descartado: los 530 € contarían enteros como ingreso y la luz quedaría 30 € más cara de lo que costó; el Bizum de 75 € iría entero a un gasto y dejaría mal las dos categorías.
- **Partir la entrada en dos movimientos.** Descartado: cada movimiento seguiría teniendo una clase, pero habría dos movimientos para una sola línea del extracto, y la conciliación tendría que aprender a casar una línea con un grupo.
- **Que un reembolso admita varios gastos, sin partes de ingreso.** Descartado: resuelve el primer caso y deja sin respuesta los otros dos.

## Consequences

- La clase, la categoría y el vínculo con el gasto viven en la parte, no en el movimiento. El esquema del almacén y la API tienen que reflejarlo desde el principio; añadirlo después obliga a migrar todos los movimientos.
- Los totales suman partes: un mismo movimiento puede contar a la vez en ingresos y como reducción de un gasto. El saldo suma movimientos.
- La conciliación no cambia: una línea del extracto corresponde a un movimiento, tenga las partes que tenga.
- El reparto lo hace el dueño o lo proponen el código o la IA de respaldo (corregido el 2026-12-07, ver abajo).
- Las partes son solo para entradas. Un gasto no se divide: lleva una sola categoría (corregido el 2026-11-30, ver abajo).

## Corrección del 2026-11-30: un gasto no se divide

En "Dividir un gasto entre varias categorías" el dueño dijo que lo que mezcla cosas en su día a día son las entradas (un amigo le manda un solo Bizum por la cena y las copas que pagó él), nunca un gasto. Como mucho, un Bizum que él manda por dos cosas ("un partido de pádel y unas cañas"), y ahí las dos suelen ser de la misma categoría. Se decide:

- Un gasto lleva siempre una sola categoría. Si una compra mezcla cosas, va entera a la de lo que más pesa; se acepta el error. También si mezcla "Piso" y algo personal, que pasa poco.
- En el almacén, la categoría vive en la parte también en un gasto: todo gasto y toda entrada (ingreso o reembolso) tienen al menos una parte, y un gasto, exactamente una. En el vocabulario del dueño, "parte" sigue siendo solo el trozo de una entrada. La categoría queda en un solo sitio y permitir más de una parte en un gasto más adelante no obligaría a migrar.
- Descartado dividir gastos: no hay casos reales, y obligaba a decidir a qué parte se vincula un reembolso, cómo cuenta "por cobrar" y qué aprende la memoria de un gasto partido.

## Corrección del 2026-12-07: el código también reparte

La consecuencia "el código solo propone un gasto" dejó de ser cierta en "El piso alquilado" y se cierra en "Propuesta de reparto de una entrada en partes". El código propone una entrada ya repartida en dos casos:

- Lo que manda el inquilino mientras haya un gasto de ese piso por cobrar: primero se salda lo por cobrar y el resto es alquiler.
- Una entrada sin pistas que llega después de varios gastos seguidos y no cabe en el último: se reparte entre ellos en proporción a lo que le queda a cada uno, saldando primero lo que esté por cobrar.

La IA sigue repartiendo cuando el concepto trae importes que suman la entrada o cuando el código no encuentra nada. Si su reparto no coincide con el del código, el dueño lo ve como segunda opción. Un reparto del código se guarda igual que uno de la IA: no cambia nada del esquema.
