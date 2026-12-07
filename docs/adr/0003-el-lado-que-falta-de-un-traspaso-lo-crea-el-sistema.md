---
status: accepted
---

# El lado que falta de un traspaso lo crea el sistema

Fecha: 2026-11-23

Un traspaso tiene dos lados: la salida en una cuenta y la entrada en otra. Casi siempre solo se captura uno: los avisos son de Openbank, CaixaBank no avisa, y Efectivo e Inversiones no tienen avisos ni extracto. Por eso, cuando un movimiento se marca o se propone como traspaso, el sistema crea el otro lado en la otra cuenta, con el mismo importe y la misma fecha. Ese lado cuenta en el saldo desde ese momento, sigue el estado de su pareja (pendiente o confirmado) y desaparece si el traspaso se corrige a otra cosa. Cuando llega el lado real (con el extracto o con un aviso), se junta con el creado, que queda conciliado.

## Considered Options

- **Dejar el traspaso con un solo lado hasta que llegue el extracto.** Descartado: el saldo de CaixaBank estaría mal todo el mes, y los de Efectivo e Inversiones siempre, porque no tienen extracto que traiga el otro lado.
- **Un solo registro por traspaso, con cuenta de origen y de destino.** Descartado: cada lado es una línea de un extracto distinto y puede tener otra fecha (una transferencia ordinaria del viernes llega el lunes). La conciliación casa una línea con un movimiento; con un registro doble tendría que casar una línea con medio registro.
- **Que el dueño teclee el otro lado.** Descartado: el destino es no teclear movimientos bancarios, y el lado de Efectivo o de Inversiones sale de un toque en "es un traspaso".

## Consequences

- Hay movimientos que no vienen de ningún aviso ni extracto. El almacén guarda el origen de cada movimiento (capturado, del extracto o creado) y la pareja de cada lado de un traspaso.
- La conciliación tiene que juntar una línea del extracto con un lado creado en vez de crear un movimiento nuevo. También tiene que señalar el lado creado que a fin de mes no tiene línea, porque eso significa que la otra cuenta estaba mal elegida.
- Si algún día CaixaBank avisa en tiempo real, no hace falta una regla para emparejar dos lados capturados: el primero crea el otro y el segundo se junta con él.
- En la bandeja solo aparece un lado; el creado se confirma o se corrige con su pareja.
