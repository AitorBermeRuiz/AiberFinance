# Finanzas automáticas

Registro de los gastos e ingresos personales de un solo dueño: los movimientos bancarios entran solos, el efectivo se apunta a mano, las inversiones salen de los traspasos, y cada mes lo registrado cuadra con los extractos de los bancos.

## Language

`_English_` es el nombre de cada término en el código, la spec y los tickets (ADR 0008). Los nombres de categorías y cuentas son datos y no se traducen.

### Movimientos y sus clases

**Movimiento**:
Una única entrada o salida de dinero en una cuenta, con fecha, importe y sentido. Todo movimiento es de exactamente una clase: gasto, ingreso, traspaso o reembolso. La excepción es una entrada dividida en partes: ahí la clase es de cada parte.
_English_: `movement`
_Totales_: siempre cuenta en el saldo de su cuenta; en gastos e ingresos, según su clase.
_Avoid_: transacción, apunte, operación

**Fecha**:
Día en que el movimiento ocurrió de verdad para el dueño, no el día en que el banco lo anotó. Decide el mes en que cuenta.
_English_: `date`
_Avoid_: fecha de operación y fecha valor (son columnas del extracto del banco y pueden ir días después del día real)

**Gasto**:
Movimiento en el que sale dinero hacia fuera de las cuentas del dueño. Incluye lo que el dueño envía a un contacto para pagar su parte de algo.
_English_: `expense`
_Totales_: suma en gastos del mes, menos sus reembolsos. Los de la categoría Piso no: cuentan en lo pagado por el piso.
_Avoid_: pago, cargo, compra

**Ingreso**:
Movimiento en el que entra dinero de fuera que no devuelve ningún gasto (nómina, intereses, un regalo, el alquiler cobrado a un inquilino).
_English_: `income`
_Totales_: suma en ingresos del mes. El alquiler no suma entero: cuenta en lo cobrado por el piso, y a los ingresos del mes llega el resultado del piso.
_Avoid_: abono, entrada

**Traspaso**:
Paso de dinero de una cuenta del dueño a otra. Nombra la operación completa; cada lado (la salida y la entrada) es un movimiento de clase traspaso. Sacar del cajero, meter efectivo en el banco, aportar a inversiones y retirar de ellas son traspasos.
_English_: `transfer`
_Totales_: no cuenta en gastos ni en ingresos; solo cambia los saldos de las dos cuentas.
_Avoid_: transferencia interna, ahorro (como categoría de gasto), pata (por cada lado)

**Reembolso**:
Entrada de dinero, o parte de una, que devuelve todo o parte de lo gastado, venga de un contacto o de un comercio y por cualquier vía o cuenta. Lo normal es que esté vinculado a un gasto concreto; un gasto admite varios y puede quedar en cero, nunca en negativo: lo que exceda es otra parte. Cuando no se sabe cuál fue el gasto, es el reembolso de una categoría de gasto, y se puede vincular a su gasto más tarde. Una categoría tampoco acaba un mes por debajo de cero: no cabe un reembolso mayor de lo que le queda gastado ese mes.
_English_: `refund`
_Totales_: no cuenta en ingresos; resta del gasto al que está vinculado, dentro de la categoría de ese gasto y en el mes de ese gasto. El de una categoría resta de lo gastado en ella en el mes en que llega.
_Avoid_: devolución, abono, ingreso por Bizum

**Parte**:
Trozo en que se divide una entrada de dinero que mezcla cosas distintas. Cada parte tiene su importe y es un ingreso, el reembolso de un gasto o el reembolso de una categoría de gasto; las partes suman el importe del movimiento. Un gasto no se divide: aunque la compra mezcle cosas, lleva una sola categoría.
_English_: `split`
_Totales_: cada parte cuenta según su clase; en el saldo cuenta el movimiento entero, una sola vez.
_Avoid_: división, subapunte, desglose, gasto dividido

**Liquidación de tarjeta**:
Cargo mensual del banco que paga juntas las compras hechas con la tarjeta de crédito. Aparece como una línea en el extracto de la cuenta, pero no es un movimiento: esas compras ya están registradas una a una como gastos.
_English_: `settlement`
_Totales_: no cuenta en nada, tampoco en el saldo.
_Avoid_: pago de tarjeta, recibo de tarjeta

**Carga de la tarjeta virtual**:
Dinero que el dueño pasa de la cuenta a la tarjeta virtual antes de pagar con ella. Aparece como una línea en el extracto de la cuenta, pero no es un movimiento: el gasto es la compra. Cuando el dinero vuelve de la tarjeta a la cuenta es una **descarga**: la misma clase de línea con el importe en positivo, que baja lo que queda en la tarjeta.
_English_: `topup`
_Totales_: no cuenta en nada, tampoco en el saldo.
_Avoid_: recarga, traspaso a la tarjeta

### Estados y marcas

**Pendiente**:
Movimiento cuya clase o categoría propuso el sistema sin certeza y que el dueño aún no ha validado. Se refiere a la revisión del dueño, no al estado en el banco.
_English_: `pending`
_Totales_: cuenta igual que un confirmado, con la clase y categoría propuestas; los totales indican qué parte es pendiente.
_Avoid_: sin revisar, provisional, retenido

**Confirmado**:
Movimiento cuya clase y categoría son firmes: porque lo clasificó una regla del dueño (también las que trae el sistema de serie y él puede borrar, como la de la retirada de cajero) o porque el dueño lo aceptó o corrigió.
_English_: `confirmed`
_Totales_: cuenta según su clase.
_Avoid_: validado, revisado

**Conciliado**:
Movimiento que está junto a su línea del extracto. Es independiente de pendiente y confirmado. Los movimientos de Efectivo y de Inversiones y las compras con la tarjeta virtual nunca lo están: no tienen extracto.
_English_: `reconciled`
_Totales_: no cambia ningún total.
_Avoid_: cuadrado, verificado

**Por cobrar**:
Marca que el dueño pone a mano sobre un gasto del que espera reembolso, con el importe que espera recuperar. Se quita sola cuando los reembolsos vinculados igualan o superan ese importe. No guarda quién debe.
_English_: `expected refund`
_Totales_: no cambia ningún total; el gasto cuenta entero hasta que llega cada reembolso.
_Avoid_: compartido, pendiente de reembolso, deuda

### Cuentas y contrapartes

**Cuenta**:
Sitio donde hay dinero del dueño con saldo propio: Efectivo, Inversiones y una por cada cuenta de banco (hoy Openbank y CaixaBank). Inversiones incluye la cuenta de ahorro. Las tarjetas, sean de débito, de crédito o la virtual, no son cuentas: son formas de pagar desde una cuenta.
_English_: `account`
_Avoid_: banco, tarjeta, monedero

**Tarjeta**:
Forma de pagar desde una cuenta: de débito, de crédito o virtual. No es una cuenta y no tiene saldo. Puede haber varias de la misma clase en una cuenta, cada una con el nombre que le pone el dueño.
_English_: `card`
_Avoid_: cuenta de la tarjeta

**Tarjeta virtual**:
Tarjeta de prepago para pagar por internet, que el dueño carga desde la cuenta antes de cada compra. Sus compras son gastos de esa cuenta en la fecha de la compra.
_English_: `virtual card`
_Avoid_: tarjeta de prepago (a secas), monedero

**Saldo**:
Saldo inicial de una cuenta más la suma de sus movimientos desde el día de arranque, de las cuatro clases. En Openbank no es el que enseña el banco: descuenta ya las compras sin liquidar y las hechas con la tarjeta virtual, y no descuenta liquidaciones ni cargas; en Inversiones significa lo aportado menos lo retirado, no el valor de la cartera, y en negativo es lo ganado; en Efectivo es lo que dicen los movimientos apuntados y no se cuadra contra nada.
_English_: `balance`

**Sin liquidar**:
Suma de las compras con la tarjeta de crédito que ninguna liquidación ha pagado todavía. Es lo que el saldo del banco tiene de más respecto al saldo de la cuenta.
_English_: `unsettled`
_Avoid_: deuda, dispuesto, pendiente de liquidar (pendiente es otra cosa)

**Saldo inicial**:
Cifra con la que arranca una cuenta en el sistema: la de justo antes del día de arranque. No es un movimiento: no cuenta en gastos ni en ingresos.
_English_: `opening balance`
_Avoid_: ajuste, saldo de apertura

**Día de arranque**:
Día desde el que el sistema lleva el saldo de una cuenta o lo sin liquidar de una tarjeta. Un movimiento con fecha anterior es histórico: cuenta en los totales de su mes, pero no en el saldo. Al subir un extracto se descartan las líneas que el banco anotó antes de ese día, salvo que el dueño pida cargarlas.
_English_: `start date`
_Avoid_: fecha de alta, fecha de inicio

**Total de Sheets**:
Gasto o ingreso histórico que resume lo que el dueño apuntó en la hoja de cálculo antigua para una categoría en un mes. No es un movimiento del banco: el de un gasto ya resta los ingresos y reembolsos de su categoría, no trae CaixaBank, no lleva tope, no se cuadra, no entra en ninguna media y no se compara con los meses del sistema.
_English_: `Sheets total`
_Avoid_: mes migrado, movimiento antiguo

**Contacto**:
Persona conocida con la que el dueño intercambia dinero. El sistema no lleva la cuenta de lo que cada contacto debe.
_English_: `contact`
_Avoid_: persona, deudor, usuario

**Comercio**:
Negocio o entidad que cobra o paga al dueño, distinto de un contacto. Puede llevar un nombre propio que le da el dueño y que se ve en lugar del texto del banco ("El Súper" para SUPERMERCADO EJEMPLO 0123).
_English_: `merchant`
_Avoid_: tienda, establecimiento, proveedor

**Categoría**:
Etiqueta única de un movimiento o de cada una de sus partes. Los gastos siempre llevan una, y solo una: una compra que mezcla cosas va entera a la categoría de lo que más pesa; los ingresos llevan una de una lista propia; los traspasos no llevan; los reembolsos vinculados a un gasto no tienen propia y cuentan en la de ese gasto, y los que no tienen gasto llevan la de gasto que reducen. Las de gasto son Alimentación, Ocio, Transporte, Ropa, Hogar, Suscripciones, Formación, Cuidado personal, Piso y Otros; las de ingreso, Nómina, Rentas y Otros ingresos. Cada una lleva una descripción que dice qué entra en ella. Los ingresos de Rentas llevan además un origen. Una categoría que el dueño quita queda retirada: sus movimientos pasan a otra y sus topes de los meses pasados se conservan.
_English_: `category`
_Avoid_: etiqueta, tipo, concepto

### Extracto y cuadre

**Extracto**:
Fichero que el dueño baja del banco con lo anotado en una cuenta o en la tarjeta de crédito.
_English_: `statement`
_Avoid_: certificado, listado, descarga

**Línea**:
Fila de un extracto. Toda línea corresponde a un movimiento, salvo la liquidación de tarjeta y la carga o descarga de la tarjeta virtual.
_English_: `statement line`
_Avoid_: apunte, fila, registro

**Juntar**:
Unir una línea con un movimiento que ya estaba registrado, en vez de crear otro. El movimiento queda conciliado y toma el importe de la línea.
_English_: `join`
_Avoid_: emparejar, casar, fusionar

**Plantilla**:
Descripción de cómo es el extracto de un banco: qué columna es cada dato y cómo se escriben fechas e importes.
_English_: `statement template`
_Avoid_: formato, mapeo, parser

**Cuadrado**:
Mes en el que, para cada cuenta de banco y para la tarjeta de crédito, no falta ninguna línea, toda línea tiene su movimiento y ningún movimiento con fecha en ese mes o antes está sin línea. Deja de estarlo si después cambia algo de ese mes.
_English_: `squared`
_Avoid_: cerrado, conciliado (eso se dice de un movimiento)

### Reglas y propuestas

**Propuesta**:
Clase, categoría o vínculo que el sistema sugiere para un pendiente; en una entrada puede venir ya repartida en partes. Sale del código (memoria, búsqueda de gasto, gastos seguidos, la regla del inquilino con algo por cobrar) o de la IA. El dueño la acepta o la corrige; si la IA no coincide con el código, la suya se le ofrece aparte.
_English_: `proposal`
_Avoid_: sugerencia, recomendación

**Gastos seguidos**:
Los últimos gastos antes de una entrada de dinero que son de la misma categoría y se hicieron uno detrás de otro, con poco tiempo entre cada uno: la cena y las copas de una misma noche. Los gastos muy pequeños no cuentan. Una entrada sin pistas que no cabe en el último se propone repartida entre todos ellos.
_English_: `consecutive expenses`
_Avoid_: serie (las reglas "de serie" son las que trae el sistema), racha, grupo de gastos

**Memoria**:
Lo que el dueño confirmó la última vez en el mismo caso: el mismo comercio en un gasto, el mismo contacto e importe en una entrada (también si fue el reembolso de una categoría), el mismo concepto en un Bizum enviado o en lo apuntado a mano. Solo sirve para proponer; nunca confirma.
_English_: `memory`
_Avoid_: aprendizaje, historial

**Regla**:
Orden que clasifica sola los movimientos que encajan con ella; lo que clasifica nace confirmado. Las crea el dueño (de gasto, de ingreso o de reembolso; la de gasto puede ser además un pago recurrente) o vienen de serie, como la del cajero o la que lee la categoría que el dueño escribe en el concepto de un Bizum enviado, y el dueño las puede borrar. Una corrección nunca crea una regla por sí sola.
_English_: `rule`
_Avoid_: filtro, automatismo, patrón (por la regla entera)

**Excepción**:
Movimiento clasificado por una regla cuya clase o categoría el dueño cambió a mano. Cambia solo ese movimiento; la regla sigue igual.
_English_: `exception`
_Avoid_: anulación, override

### Pagos recurrentes

**Pago recurrente**:
Gasto que se repite cada mes o cada año: un recibo domiciliado, una suscripción pagada con tarjeta o un pago anual. Es una regla de gasto a la que el dueño añade cada cuánto se repite; lleva además el importe y el día del último cargo. Solo lo crea el dueño; el sistema, como mucho, lo sugiere.
_English_: `recurring payment`
_Avoid_: recibo (es solo el domiciliado), suscripción (Suscripciones es una categoría), gasto fijo, cargo periódico

**Esperado**:
Pago recurrente que toca en un mes y cuyo cargo el sistema aún no ha visto en el banco, aunque el banco ya lo haya cobrado. No es un movimiento: lo calcula el sistema y desaparece cuando llega el cargo, sea cual sea su importe. Si el banco manda un aviso previo, toma su importe y su día. Solo un extracto puede decir que no llegó. Solo hay esperados de gastos.
_English_: `expected`
_Totales_: no cuenta en el gastado, en los gastos del mes, en lo pagado del piso ni en ningún saldo; se enseña aparte. Solo el sobrante lo descuenta.
_Avoid_: previsto (es el tope de Piso), pendiente, provisional, gasto futuro

**Aviso previo**:
Aviso con el que el banco anuncia, días antes, un cargo que va a hacer: un recibo domiciliado o la liquidación de tarjeta. No es un movimiento y no crea ninguno. Si no está entre los pagos recurrentes, pregunta en la bandeja si se repite; la pregunta sale de ella al quinto día después del anunciado y el aviso sigue guardado.
_English_: `advance notice`
_Avoid_: preaviso, recibo pendiente

### Bandeja y recordatorios

**Bandeja**:
Pantalla donde está todo lo que espera un toque del dueño: los movimientos pendientes y cinco cosas que no son movimientos (la pregunta «¿es el que apuntaste?», el aviso previo de un recibo que no está entre los pagos recurrentes, la sugerencia «¿se repite cada mes?», «Copia sin hacer» y «Toca probar una copia»). Su número cuenta todo ello.
_English_: `inbox`
_Avoid_: bandeja de entrada, pendientes (por la pantalla)

**Aviso**:
Mensaje con el que el banco comunica al dueño un movimiento: una notificación en el móvil o un correo. El sistema lo captura y saca de él un movimiento.
_English_: `notice`
_Avoid_: recordatorio (eso lo manda el sistema)

**Recordatorio**:
Notificación que el sistema manda al dueño. Hay dos: el de pendientes, dos veces al día mientras haya algo en la Bandeja y con su número; y el de sobrante, el último día del mes si sobra dinero.
_English_: `reminder`
_Avoid_: aviso (eso lo manda el banco), alerta

### Totales

**Gastos del mes**:
Suma de los gastos con fecha en el mes, menos sus reembolsos, lleguen en el mes que lleguen, y menos los reembolsos de una categoría que llegan ese mes. Sin traspasos y sin lo de la categoría Piso.
_English_: `month expenses`

**Ingresos del mes**:
Suma de los ingresos con fecha en el mes, sin el alquiler, más el resultado del piso de ese mes, que resta si es negativo. Sin reembolsos ni traspasos.
_English_: `month income`

**Diferencia del mes**:
Ingresos del mes menos gastos del mes, en tres líneas: la personal (los ingresos sin el resultado del piso, menos los gastos), la del piso (su resultado) y el total. No es saldo ni ahorro: lo que aún ha de salir va aparte y no la cambia. Un traspaso a Inversiones no la cambia.
_English_: `month difference`
_Avoid_: ahorro del mes

### Categorías y presupuesto

**Formación**:
Categoría de gasto para libros y cursos.
_Avoid_: Inversiones (es una cuenta)

**Piso**:
Categoría de gasto con todo lo que el dueño paga por el piso que tiene alquilado: préstamo, seguros, comunidad, IBI, reparaciones y lo que adelanta al inquilino. Es la única que queda fuera de lo personal: no cuenta en los gastos del mes ni en el presupuesto.
_Avoid_: Hogar (es la casa donde vive el dueño), Vivienda

**Rentas**:
Categoría de ingreso para lo que paga de forma periódica algo que el dueño posee: el alquiler del piso, dividendos, intereses. Lo ganado al retirar de Inversiones no es renta ni ingreso: la retirada es un traspaso entero. Cada ingreso de Rentas lleva su origen.
_Avoid_: Alquiler (como categoría), inversiones recurrentes, Inversiones

**Tope**:
Cifra máxima que el dueño se da para gastar al mes en una categoría de gasto. Toda categoría de gasto tiene uno; las de ingreso, ninguno. Vale igual todos los meses desde el mes en que se fija hasta que el dueño lo cambia; los meses anteriores conservan el suyo. El de la categoría Piso se llama previsto.
_English_: `cap`
_Avoid_: límite, objetivo, presupuesto (por la cifra de una sola categoría)

**Presupuesto**:
El conjunto de los topes de las categorías de gasto, sin la de Piso. Su total es la suma de esos topes.
_English_: `budget`
_Avoid_: plan, objetivo

**Acumulado del año**:
Lo gastado en una categoría desde enero hasta el mes que se mira, frente a la suma de sus topes de esos meses. Solo informa: nada pasa de un mes al siguiente.
_English_: `year to date`
_Avoid_: arrastre, saldo de la categoría

**Sobrante**:
El presupuesto menos los gastos del mes y menos los esperados de ese mes que no son del piso, cuando es mayor que cero. Lo que una categoría pasa de su tope se compensa con lo que otra no gasta.
_English_: `surplus`
_Avoid_: ahorro del mes, diferencia del mes (eso es ingresos menos gastos), remanente

**Gastado**:
Lo que una categoría de gasto lleva en un mes: sus gastos con fecha en ese mes menos sus reembolsos, y menos los reembolsos de la propia categoría que llegan ese mes. Nunca es menos de cero. Los pendientes cuentan con la categoría propuesta. Ni los traspasos ni los ingresos lo cambian.
_English_: `spent`
_Totales_: la suma del gastado de todas las categorías, salvo Piso, es los gastos del mes.
_Avoid_: consumido, utilizado

### El piso

**Origen**:
Aquello que el dueño posee y que paga una renta: el piso, una cuenta remunerada, unas acciones. Todo ingreso de Rentas lleva uno. Solo existe dentro de Rentas.
_English_: `asset`
_Avoid_: subcategoría, fuente, origen de un movimiento (cómo entró: capturado, apuntado a mano, del extracto, creado o de Sheets)

**Inquilino**:
Contacto que vive en el piso y paga el alquiler.
_English_: `tenant`
_Avoid_: arrendatario

**Alquiler**:
Ingreso de Rentas con origen Piso que paga el inquilino. Cuenta en el mes de su fecha, sea del mes que sea.
_English_: `rent`
_Avoid_: renta (por el alquiler solo), Alquiler como categoría

**Cobrado**:
Suma de los ingresos de Rentas con origen Piso con fecha en el mes: el alquiler y lo que el dueño se queda de una fianza.
_English_: `collected`
_Avoid_: ingresos del piso, alquiler (por el total)

**Pagado**:
Lo gastado en la categoría Piso en el mes: sus gastos menos sus reembolsos. La cuota del préstamo cuenta entera.
_English_: `paid`
_Avoid_: gastos del piso, costes

**Resultado del piso**:
Cobrado menos pagado, en un mes o en un año. Puede ser negativo.
_English_: `asset result`
_Totales_: suma en ingresos del mes; si es negativo, resta.
_Avoid_: beneficio, rentabilidad (es un porcentaje), flujo de caja

**Previsto**:
Tope de la categoría Piso: lo que el dueño espera pagar por el piso al mes. No forma parte del presupuesto.
_English_: `planned`
_Avoid_: presupuesto del piso

**Cuota**:
Cargo mensual del préstamo del piso. Es un gasto entero de la categoría Piso; no se separa en intereses y capital.
_English_: `loan payment`
_Avoid_: hipoteca, amortización

**Deuda del préstamo**:
Lo que el dueño debe todavía del préstamo del piso, escrito por él con su fecha. La diferencia entre dos apuntes es lo devuelto.
_English_: `loan balance`
_Totales_: no cambia ningún total.
_Avoid_: capital pendiente, hipoteca

**Lo puesto**:
Dinero que el dueño sacó de su bolsillo para tener el piso: entrada, gastos de la compra y reformas. Lo escribe él y lo puede cambiar.
_English_: `capital`
_Avoid_: precio del piso, inversión, Inversiones (es una cuenta)

**Rentabilidad**:
Resultado del piso de los últimos doce meses completos dividido entre lo puesto, en porcentaje. Con menos de doce meses no existe.
_English_: `return`
_Avoid_: retorno, beneficio

**Fianza**:
Dinero del inquilino que el dueño guarda como garantía y devuelve cuando se va. La cifra guardada la escribe el dueño. Si alguna vez pasa por una cuenta que el sistema lleva, va en una categoría que no cuenta en nada.
_English_: `deposit`
_Totales_: recibirla y devolverla no cuenta en cobrado ni en pagado, ni en ingresos ni en gastos; lo que el dueño se queda es cobrado.
_Avoid_: depósito, garantía

### Copias

**Copia**:
Duplicado del almacén entero, guardado fuera del servidor, que permite devolver el sistema a un estado anterior. No es una exportación legible.
_English_: `backup`
_Avoid_: backup, respaldo, exportación

**Copia confirmada**:
Copia que está fuera del servidor y se ha comprobado que es igual que la del servidor. Con dos días sin ninguna, la Bandeja dice «Copia sin hacer».
_English_: `confirmed backup`

**Prueba de una copia**:
Abrir una copia con la llave del dueño para saber que sirve. La Bandeja la pide cada tres meses: «Toca probar una copia».
_English_: `backup test`
