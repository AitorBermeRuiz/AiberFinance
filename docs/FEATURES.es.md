<div align="center">

<img src="../web/public/logo.svg" width="48" alt="Logotipo de AiberFinance" />

# Qué hace AiberFinance

<p>Un recorrido por la app en el orden en que su dueño vive un mes: llega una compra, se revisa, cuenta en el presupuesto y acaba cuadrada con el banco.</p>

<p><a href="FEATURES.md">English</a> &bull; <strong>Español</strong></p>

<p><a href="../README.es.md">README</a> &bull; <strong>Qué hace</strong> &bull; <a href="ARCHITECTURE.es.md">Arquitectura</a></p>

</div>

---

Las imágenes son de la app real con sus datos de demostración: todos los nombres e importes son inventados. El nombre de cada pantalla va en cursiva. El [README](../README.es.md#cómo-funciona) explica las cinco palabras que salen en todas partes: movimiento, pendiente, regla, línea y cuadrado.

**El mes:** [captura](#captura) · [revisión](#revisión) · [gastos compartidos](#gastos-compartidos) · [reglas](#reglas) · [movimientos](#movimientos) · [presupuesto](#presupuesto) · [el piso](#el-piso) · [pagos recurrentes](#pagos-recurrentes) · [cuadre](#cuadre) · [el año](#el-año) · [ajustes](#ajustes) · [deshacer](#deshacer) · [móvil, sin conexión y recordatorios](#móvil-sin-conexión-y-recordatorios)

## Captura

**Un pago con tarjeta entra solo.** El banco manda su aviso de siempre, una automatización del móvil o del correo lo reenvía, y la app lo convierte en un gasto con su comercio, importe, fecha y tarjeta. El [README](../README.es.md#qué-sabe-leer) dice qué avisos entiende.

El efectivo no tiene aviso, así que lo apuntas tú, en el móvil mientras pagas o en *Apuntar un movimiento*. Si eliges la categoría, queda confirmado. Si la dejas en blanco, la app te propone una y el movimiento te espera.

<p align="center"><img width="560" alt="El formulario para apuntar un movimiento a mano: 3,50 € en efectivo por un café, en Ocio" src="assets/new-movement.png" /></p>

- El mismo aviso dos veces en menos de un minuto es un solo gasto, porque a veces el móvil lo manda dos veces.
- Un aviso que no habla de un movimiento se ignora. También el que nombra una tarjeta o una cuenta que la app no conoce: ese gasto lo traerá más tarde el extracto.

## Revisión

**Todo lo que espera algo de ti está en un solo sitio**, la *Bandeja*. Cada movimiento pendiente enseña una categoría propuesta y su motivo, como «La última vez en este comercio fue Transporte». En la vista *Una a una*, desliza a la derecha para confirmar y a la izquierda para elegir otra. La vista inicial usa botones.

<p align="center"><img width="300" alt="En un móvil, deslizar a la derecha confirma un billete de metro; deslizar a la izquierda en la peluquería abre las categorías, y se elige y se guarda otra" src="assets/confirm.gif" /></p>

En un gasto, la propuesta sale de lo primero de esta lista que sirva:

1. **Una regla** tuya lo clasifica y lo confirma, así que ni pasa por la Bandeja.
2. **La memoria**: lo que confirmaste la última vez en ese comercio.
3. **La IA**, si la has activado. Se le pregunta siempre que no haya regla: si la memoria también responde y no coinciden, la categoría de la IA sale como segundo botón.
4. ***Otros***, cuando no se sabe nada.

La memoria y la IA nunca confirman. Aparte de tus reglas, solo lo hace un extracto, en casos claros como un traspaso visto en los dos bancos o un cargo que el comercio anuló el mismo día. Mientras tanto, un gasto pendiente ya cuenta en el mes con la categoría propuesta.

La Bandeja también hace algunas preguntas:

<p align="center"><img width="560" alt="Tres preguntas en la Bandeja: si se repite un cargo anunciado, si se repite un gimnasio pagado dos meses seguidos y si un aviso es la compra que ya estaba apuntada a mano" src="assets/questions.png" /></p>

- **¿Es el que apuntaste?** Apuntaste un gasto y ha llegado un aviso de la misma cuenta y el mismo importe con tres días de diferencia como mucho. Cuentan los dos hasta que dices si son uno o dos.
- **¿Se repite?** El banco anuncia un recibo que no tenías registrado, o el mismo comercio te cobra lo mismo dos meses seguidos.
- **Copia sin hacer, o toca probar una**, si usas las [copias de seguridad](backups.md) (en inglés).

El dinero que pasa entre tus cuentas no es un gasto. *Es un traspaso* convierte el movimiento en traspaso, y la app crea el otro lado en la cuenta que elijas. Cuando llega la línea del banco de ese lado, se junta con el que se creó.

## Gastos compartidos

**En tus gastos queda solo tu parte.** Pagas la cena y las copas, y un amigo te manda lo suyo por Bizum. Ese dinero no es un ingreso: es un reembolso, y baja los gastos que devuelve, en el mes de esos gastos.

La app busca el gasto: un comercio nombrado en el concepto, aunque esté mal escrito, o un gasto que marcaste *Por cobrar*, entre otras pistas. Si el dinero no cabe en el último gasto de una noche, propone repartirlo entre todos. Puedes cambiar cualquier parte, y lo que sobre es un ingreso.

<p align="center"><img width="720" alt="Un Bizum de 41 € llega ya repartido entre un bar y un restaurante; la parte del bar se cambia a 12 €, el restaurante se lleva el resto y se confirma" src="assets/split.gif" /></p>

- Un reembolso nunca pasa de lo que le queda a su gasto.
- Si el concepto no da ninguna pista útil, la app dice que no sabe qué gasto devuelve, y el dinero cuenta en *Otros ingresos* hasta que elijas uno. Si no hay concepto, puede suponer que devuelve el último gasto de los tres días anteriores donde cabe, y avisa de que es una suposición.
- Solo se reparte el dinero que entra. Un gasto lleva una sola categoría, aunque la compra mezcle cosas.

## Reglas

**Una regla es tu orden para clasificar solo todo lo que encaje.** Se crea desde un gasto de la Bandeja o en *Ajustes › Reglas*: «todo gasto en este comercio es Alimentación». También confirma los gastos pendientes que ya encajan.

<p align="center"><img width="720" alt="La pantalla Reglas: las guardadas, escritas como frases, y el formulario para una nueva" src="assets/rules.png" /></p>

Las hay de gasto, por comercio, y de ingreso y de reembolso, por quien paga. Si encajan dos reglas de gasto, gana la que lleva un importe exacto y, después, la del texto más largo. Corregir un movimiento nunca crea una.

Dos reglas vienen de serie y actúan sobre las líneas del extracto: sacar del cajero es un traspaso a Efectivo, y un Bizum enviado cuyo concepto nombra una categoría va a ella.

## Movimientos

**Cualquier movimiento se puede encontrar y explicar.** *Movimientos* filtra por mes, cuenta, categoría, estado y texto. El detalle dice de dónde sale cada uno, como su línea del extracto o los reembolsos recibidos.

<p align="center"><img width="720" alt="Los movimientos de noviembre en un restaurante, con el detalle de uno: su tarjeta, su categoría y la línea del extracto con la que está junto" src="assets/movements.png" /></p>

Desde ahí también puedes crear una regla, marcar que se repite o borrar un movimiento que nunca ocurrió (*No existió*). Un gasto confirmado no tiene botón para cambiar de categoría: antes hay que deshacer la confirmación. El importe y la fecha no se pueden editar.

## Presupuesto

**La primera pantalla responde cuánto te queda por gastar.** *Resumen* empieza con los gastos del mes frente al presupuesto y sigue con los ingresos, el gasto por categoría, el saldo de cada cuenta y lo que va de año.

<p align="center"><img width="720" alt="El Resumen: los gastos del mes, lo que queda del presupuesto, los ingresos, la diferencia y el gasto por categoría" src="assets/summary.png" /></p>

*Presupuesto* compara cada categoría con su tope, lo máximo que quieres gastar en ella al mes. La barra avisa desde el 80 % y se pone roja al pasar el tope. Al abrir una categoría ves lo que lleva en el año frente a la suma de sus topes.

<p align="center"><img width="720" alt="El Presupuesto: una barra por categoría frente a su tope, una de ellas en rojo, y un tramo de puntos para un pago que aún se espera" src="assets/budget.png" /></p>

- Un tope nuevo vale desde el mes que elijas. Los meses anteriores conservan el suyo, así que su presupuesto no cambia.
- Nada pasa de un mes al siguiente.
- Los pagos recurrentes que faltan por llegar son un tramo de puntos. Aún no están gastados, pero el *Excedente*, lo que queda del presupuesto, ya los descuenta.

## El piso

**Un piso alquilado se cuenta aparte, para que el IBI no te estropee el mes.** *Piso* enseña lo cobrado, lo pagado, lo que aún se espera y el resultado, por mes o por año.

<p align="center"><img width="720" alt="El piso en noviembre: 640 € de alquiler cobrados, el préstamo, el seguro y la comunidad pagados, y el resultado" src="assets/flat.png" /></p>

- Los gastos del piso, los de su propia categoría, no cuentan en tus gastos del mes ni en tu presupuesto. A tus ingresos solo llega su resultado, lo cobrado menos lo pagado, que resta si es negativo.
- Mide el dinero que entra y sale del banco: la cuota del préstamo cuenta entera, y un impuesto anual, en el mes en que se paga.
- Desde el día 10, un mes sin alquiler lo dice.
- El rendimiento divide el resultado de los últimos doce meses completos entre lo que pusiste de tu bolsillo. Si hay menos, dice cuántos faltan.

Lo puesto, la deuda del préstamo y la fianza del inquilino son cifras que escribes tú. No cambian ningún mes: la primera sirve para el rendimiento, y las dos primeras, para el patrimonio.

## Pagos recurrentes

**Ves lo que aún tiene que salir del banco.** Préstamos, suscripciones y seguros están en *Ajustes › Recurrentes*, cada uno con su importe, su día y su estado este mes: esperado, llegó o no llegó.

<p align="center"><img width="720" alt="Los pagos recurrentes de diciembre: el préstamo y un servicio de streaming han llegado, y una academia no" src="assets/recurring.png" /></p>

Se crean desde un gasto (*Se repite*), al responder a la pregunta de la Bandeja o a mano. Son también reglas, así que sus cargos se clasifican solos. Después siguen a la realidad: el importe y el día salen del último cargo, o del aviso previo del banco si lo hay.

Solo un extracto puede decir que un pago no llegó, cuando cubre hasta cinco días después de su fecha. *Ya no lo pago* deja de esperarlo y conserva su regla.

## Cuadre

**Cuando acaba el mes, lo registrado se comprueba con el banco.** Descargas el extracto y lo eliges en *Subir extracto*. Mientras se sube, que puede tardar minutos, no se puede cambiar nada más. Cada línea se junta con su movimiento, y la que no encaja con ninguno crea uno nuevo, con su propuesta como cualquier otro. Subir el mismo fichero dos veces no añade nada.

También vale un banco que la app no conoce, si la IA está activada y el fichero es un CSV, un `.xls` o una tabla HTML. La IA ve solo las primeras filas, con los números largos tapados, y dice qué es cada columna. El fichero lo lee el código, y tú apruebas una vista previa antes de que se guarde nada. El siguiente fichero de ese banco se lee ya sin la IA.

<p align="center"><img width="720" alt="El fichero de un banco desconocido: las columnas que ha reconocido la IA, las líneas leídas con ellas y los pasos que faltan tras aprobarlo" src="assets/new-format.png" /></p>

Después, *Cuadre* hace cuatro comprobaciones en cada cuenta de banco, y el mes está cuadrado cuando se cumplen todas en todas ellas:

1. No falta ninguna línea: cada saldo sale del anterior.
2. Toda línea tiene su movimiento, salvo las dos clases de más abajo.
3. Ningún movimiento de ese mes o anterior está sin línea.
4. Los extractos llegan al día 5 del mes siguiente, porque los bancos anotan con retraso.

Una tarjeta de crédito pasa las mismas, pero en la primera sus líneas tienen que sumar el total del fichero.

Cuando un movimiento de una cuenta sigue sin línea cinco días después, lo decides ahí mismo: no existió, es esta línea o es de otra cuenta.

<p align="center"><img width="720" alt="Una cena apuntada como 16,14 € se junta con la línea de 18,14 € del banco, y la cuenta principal pasa de sin cuadrar a cuadrada en noviembre" src="assets/square.gif" /></p>

- La línea tiene la última palabra sobre el importe: si al aviso le faltaba la propina, se corrige, y la pantalla lo enseña en una lista, con un botón para separarlos.
- Que un mes esté cuadrado no se guarda en ningún sitio: si una línea o un movimiento se queda sin pareja, deja de estarlo.
- Dos clases de línea no tienen movimiento: la liquidación mensual de la tarjeta de crédito, porque sus compras ya están apuntadas una a una, y la carga de la tarjeta virtual, una de prepago para pagar por internet. Por eso tu saldo no es el del banco, y la pantalla enseña el cálculo que explica la diferencia.
- Las líneas anteriores al día en que una cuenta empieza en la app se descartan, salvo que pidas cargarlas.

## El año

***Resumen anual* compara meses completos.** Enseña ingresos, gastos y diferencia mes a mes, cada categoría frente a su tope y los mismos meses del año anterior. Otra vista compara hasta cinco años cerrados.

<p align="center"><img width="720" alt="El año 2026: ingresos, gastos, diferencia, el mes con más gasto y las barras mes a mes" src="assets/annual.png" /></p>

- El mes en curso lleva un asterisco y no entra en las cifras.
- Los meses marcados con † son totales de una hoja de cálculo antigua. Se enseñan, pero nunca se comparan con los de la app.
- El patrimonio es a coste: el saldo de tus cuentas, lo puesto en el piso y lo devuelto del préstamo. Lo que vale hoy el piso sale como dato que falta.

## Ajustes

***Ajustes* reúne lo que tocas de vez en cuando**: categorías, pagos recurrentes, reglas, cuentas y tarjetas, y recordatorios.

<p align="center"><img width="720" alt="Ajustes abierto en las categorías: cada una con su tope, y el formulario para una nueva" src="assets/settings.png" /></p>

- La descripción de una categoría es lo que lee la IA para elegir.
- Una categoría no se borra, se retira: sus movimientos y reglas pasan a otra, y sus topes de los meses pasados se conservan.

## Deshacer

**Equivocarse al pulsar no cuesta nada.** Confirmar, corregir, repartir, añadir una regla, cambiar un tope o subir un extracto entero deja una entrada en *Cambios recientes*, cada una con su botón *Deshacer*.

<p align="center"><img width="720" alt="Un gasto se confirma y sale de la Bandeja; al deshacerlo desde los cambios recientes, vuelve" src="assets/undo.gif" /></p>

- Se puede deshacer cualquier cambio reciente, no solo el último. Si algo posterior depende de él, la app no lo deshace y dice por qué.
- Deshacer un extracto retira de una vez todas sus líneas y movimientos. El formato y la cuenta de un banco nuevo, una vez aprobados, se quedan.
- Un movimiento apuntado a mano no sale ahí: se borra desde su detalle, y ese borrado sí se puede deshacer.

## Móvil, sin conexión y recordatorios

**Se instala como una app en el iPhone y en el Mac.** Sin conexión se abre con los últimos datos que vio, y lo dice. Los botones que cambian algo se atenúan hasta que vuelve la conexión: nada se queda en cola.

<p align="center"><img width="260" alt="El Resumen en un iPhone sin conexión: las últimas cifras y un mensaje al pie" src="assets/offline-phone.png" /></p>

Cada dispositivo puede pedir [recordatorios](reminders.md) (en inglés). Dos veces al día, y solo si algo espera, dice cuántas cosas hay en la Bandeja, sin nombres ni importes. El último día del mes, si hay excedente, llega uno más que dice cuánto.

---

Sigue con [cómo está hecha y por qué](ARCHITECTURE.es.md).
