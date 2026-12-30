---
status: accepted
---

# Una entrada de dinero se divide en partes

Fecha: 2026-11-17

Una entrada de dinero puede dividirse en partes. Cada parte tiene su importe y es un ingreso o un reembolso de un gasto concreto (o de una categoría, corregido el 2026-12-30, ver abajo); las partes suman el importe recibido. En la cuenta sigue habiendo un solo movimiento, que es lo que cuenta en el saldo y lo que se compara con el extracto. La mayoría de las entradas tienen una sola parte.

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

## Corrección del 2026-12-30: una parte puede devolver una categoría, sin decir el gasto

Muchas veces el dueño sabe a qué se refiere un cobro y no qué compra devuelve: alguien le paga a los tres días "lo de la comida", que son varias cosas. Contarlo como ingreso sube los ingresos y deja la comida igual de cara; vincularlo a un gasto cambia una compra que no es la suya. Se decide:

- Hay una tercera clase de parte: el reembolso de una categoría de gasto, sin gasto. Resta de lo gastado en esa categoría **en el mes en que llega el dinero**, porque no hay otro gasto que diga el mes. Nunca es un ingreso. En la categoría de un piso, baja lo pagado por ese piso.
- El dueño puede vincularlo a su gasto más tarde. Pasa entonces a contar en el mes de ese gasto, como cualquier otro reembolso, y se puede deshacer.
- **Una categoría nunca acaba un mes por debajo de cero.** Un reembolso mayor de lo que le queda gastado ese mes, descontados sus otros reembolsos, se rechaza diciendo cuánto queda y no se guarda nada: el dueño lo vincula a su gasto, lo reparte en partes o lo cuenta como ingreso. Un reembolso vinculado a un gasto también cuenta para ese límite: si la categoría ya se devolvió por otro lado, no cabe.
- El límite se mantiene después. Si borrar un gasto, o cambiar su categoría, su fecha o su importe, dejara la categoría por debajo de cero, vuelven a pendiente los reembolsos sin gasto que ya no caben, empezando por el último, y se busca de nuevo qué devuelven. Lo que solo está propuesto cede antes que lo confirmado. Deshacer el cambio los deja como estaban, y no se puede deshacer uno si, por reembolsos ya confirmados, la categoría quedara por debajo de cero.
- La memoria lo propone para el mismo contacto e importe, si cabe. No hay regla que lo confirme sola.

En el almacén, esa parte es un `split` de clase `refund` con categoría y sin `refund_of_id`: el que está vinculado a un gasto sigue sin categoría propia. Eso cambia una comprobación del esquema y su versión, y por eso se hace antes de crear el almacén real.

Descartado:

- **Dejar la categoría en negativo.** Es uno de los defectos de la hoja antigua que el sistema viene a quitar.
- **Guardar lo que cabe y contar el resto como ingreso**, como se hace con lo que excede de un gasto. Escondería un error de categoría o de mes, y el dueño ya puede repartir la entrada en partes si de verdad mezcla las dos cosas.
