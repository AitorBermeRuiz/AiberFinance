<div align="center">

<img src="../web/public/logo.svg" width="48" alt="Logotipo de AiberFinance" />

# Cómo está hecha AiberFinance

<p>De fuera adentro: lo que rodea al sistema, sus partes, una compra seguida por el código y las decisiones que hay detrás.</p>

<p><a href="ARCHITECTURE.md">English</a> &bull; <strong>Español</strong></p>

<p><a href="../README.es.md">README</a> &bull; <a href="FEATURES.es.md">Qué hace</a> &bull; <strong>Arquitectura</strong></p>

</div>

---

AiberFinance la usa una sola persona, en su propio servidor, y cada céntimo tiene que coincidir con el banco. De ahí sale casi todo lo que sigue: un solo servicio, un solo fichero de datos, ningún inicio de sesión y cuentas exactas en lugar de estimaciones.

**Contenido:** [el sistema y lo que lo rodea](#el-sistema-y-lo-que-lo-rodea) · [las tres partes](#las-tres-partes) · [las áreas del servicio](#las-áreas-del-servicio) · [una compra, del aviso al mes cuadrado](#una-compra-del-aviso-al-mes-cuadrado) · [el modelo de datos](#el-modelo-de-datos) · [dónde participa la IA](#dónde-participa-la-ia) · [reglas que valen en todas partes](#reglas-que-valen-en-todas-partes) · [cómo se prueba](#cómo-se-prueba) · [dónde va cada cambio](#dónde-va-cada-cambio) · [las decisiones principales](#las-decisiones-principales)

## El sistema y lo que lo rodea

**La app nunca se conecta al banco.** Lo que el banco manda a su cliente llega al servicio por dos caminos: los avisos, que reenvía un motor de workflows, y los extractos, que sube el dueño.

```mermaid
flowchart LR
  bank["Banco"] -- "avisos" --> phone["Móvil y correo"]
  phone --> flows["Motor de workflows<br/>(repo privado)"]
  flows -- "texto tal cual + token" --> app["AiberFinance"]
  bank -- "fichero del extracto" --> owner["Navegador del dueño"]
  owner <-- "red privada" --> app
  app -. "preguntas con números tapados" .-> ai["IA externa"]
  app -. "recordatorios cifrados" .-> push["Servicios de notificaciones<br/>de los navegadores"]
  app -- "copia cifrada" --> folder["Carpeta de copias"]
  folder -- "la saca fuera" --> flows
```

- **El motor de workflows** es la única puerta pública. Reenvía cada aviso sin tocarlo y no entiende ninguno: leerlo es cosa del servicio. Sus workflows viven en un repositorio privado, y [un contrato escrito](workflows-contract.md) (en inglés) es lo único que comparten los dos.
- **La IA y los servicios de notificaciones** son opcionales. Sin ellos la app funciona, con menos propuestas, sin recordatorios y solo con los extractos que ya conoce.
- **La app no tiene inicio de sesión**, así que el servicio no publica ningún puerto: el dueño entra por una red privada.

## Las tres partes

**El servicio es el dueño de los datos y de todas sus reglas; la web enseña y pregunta.** Los demás programas pasan por su API y nunca abren el almacén.

```mermaid
flowchart LR
  subgraph browser["Navegador"]
    screens["Pantallas<br/>React + TypeScript"]
    worker["Service worker<br/>últimos datos vistos"]
  end
  subgraph server["Servidor"]
    proxy["Contenedor web<br/>ficheros de la app, reenvía /api"]
    api["Servicio<br/>FastAPI"]
    jobs["Tareas diarias<br/>copia, recordatorios"]
    store[("Almacén<br/>un fichero SQLite")]
  end
  screens --> worker --> proxy --> api --> store
  jobs --> store
  api --- jobs
```

- **El servicio** (`service/`) es una API en Python. Aquí se calculan los totales, las propuestas y las comprobaciones, y las tareas diarias corren en el mismo proceso.
- **La web** (`web/`) tiene una carpeta por pantalla en `web/src/screens/`. Enseña y envía, y deja los totales al servicio. Sus tipos de TypeScript se generan de la descripción que la propia API da de sí misma, y una comprobación falla si dejan de coincidir.
- **El almacén** es un solo fichero SQLite, que a un único usuario nunca se le queda pequeño y que se copia entero.

Navegador y servicio comparten dirección, porque el contenedor web reenvía `/api`. Sin conexión, el service worker responde con lo último que guardó. [La guía de desarrollo](development.md), en inglés, explica cómo arrancar cada parte.

## Las áreas del servicio

**El código se agrupa por lo que hace el sistema, no por capas técnicas.** Cada área es un paquete de `service/src/aiberfinance/` con los mismos nombres dentro: `routes.py` tiene sus endpoints, `schemas.py` los modelos que reciben y devuelven, y los demás módulos, su lógica.

| Área | De qué se encarga |
|---|---|
| `capture` | Leer los avisos y el efectivo, los duplicados, los avisos previos y la pregunta «¿es el que apuntaste?» |
| `inbox` | Lo que espera al dueño y sus respuestas: confirmar, corregir, repartir, traspasar |
| `movements` | Buscar, leer, apuntar y borrar movimientos; las cuentas de un reparto |
| `rules` | Las reglas del dueño, las que vienen de serie y el orden en que se busca una propuesta |
| `recurring` | Los pagos que se repiten, y si cada uno se espera, llegó o falta |
| `statements` | Leer los ficheros del banco, qué dice cada línea y el cuadre |
| `accounts` | Cuentas y tarjetas, con sus saldos y días de arranque |
| `budget` | Categorías, topes, el mes y el año |
| `totals` | El Resumen y el patrimonio |
| `assets` | El piso alquilado: mes, año, rendimiento y las cifras que escribe el dueño |
| `changes` | La lista de cambios recientes y deshacer uno |
| `reminders`, `backups` | Los dos recordatorios y la copia cifrada de cada noche |
| `deploy` | Qué commit está en marcha |
| `ai` | El puerto hacia la IA externa y sus proveedores |
| `shared` | Lo que usan todas: recorte de textos, nombres de comercio, reloj, planificador |

`api.py` monta la aplicación con ellas. Por debajo de todas, `store/` es el único paquete que toca SQLite.

```mermaid
flowchart TB
  http["api.py<br/>token, rechazos"] --> routes["routes.py de cada área"]
  routes --> logic["Lógica del área"]
  logic --> shared["shared/"]
  logic --> port["ai/port.py"]
  port --> provider["ai/providers/"]
  logic --> store["store/"]
  store --> file[("SQLite")]
```

## Una compra, del aviso al mes cuadrado

**Este es el camino de la mayoría de los datos.** Pagas 12,40 € en un supermercado y el banco manda su aviso de siempre.

```mermaid
sequenceDiagram
  participant W as Motor de workflows
  participant C as capture
  participant R as rules
  participant A as IA
  participant S as store
  participant O as Dueño (web)
  W->>C: aviso tal cual + token
  C->>C: lee, busca duplicados, recorta
  C->>R: propón una categoría
  R->>S: ¿regla? ¿qué se confirmó la última vez?
  R->>A: ¿categoría? (solo si no hay regla)
  C->>S: movimiento pendiente + propuesta
  O->>S: confirma, por inbox
  O->>S: sube el extracto, por statements
  S->>S: la línea se junta con el movimiento
  O->>S: ¿está cuadrado el mes?
```

1. **La puerta.** Llega `POST /api/capture/notices`. `api.py` comprueba el token antes incluso de leer el cuerpo.
2. **La lectura.** `capture/notice_reader.py` compara el texto con un patrón por cada clase de aviso. Aquí no hay IA: un importe se lee exacto o no se lee. A un texto que no encaja con nada se responde `ignored`.
3. **Los duplicados.** `RecentNotices`, en `capture/capture.py`, descarta un aviso que dice lo mismo que otro que entró hace menos de un minuto.
4. **El recorte.** Las cuatro últimas cifras sirven para encontrar la tarjeta: si no se conoce, el aviso se ignora y la compra llegará con el extracto. Después, `shared/trimming.py` quita los números largos de los textos antes de guardar nada.
5. **La propuesta.** `propose_expense`, en `rules/proposals.py`, aplica la regla del dueño, si la hay. Si no, consulta la memoria y la IA: manda la memoria, después la IA y, por último, la categoría *Otros*.
6. **El guardado.** `store.add_movement` escribe el movimiento, su parte y la propuesta en una sola transacción. Con una regla nace confirmado; si no, pendiente. En ese mismo paso se vuelve a mirar el pago de un amigo que estuviera esperando este gasto.
7. **La confirmación.** La Bandeja lo enseña. Al pulsar *Confirmar* se llama a `confirm_movement`, en `inbox/inbox.py`, y `store.confirm` lo deja confirmado y anota el cambio, para poder deshacerlo.
8. **El extracto.** A final de mes, `upload_statements`, en `statements/statements.py`, busca la plantilla que reconoce el fichero y lee sus líneas. `store/line_joining.py` junta la de esta compra con el movimiento de la misma cuenta y tarjeta, del mismo importe y con tres días de diferencia como mucho. En un pago con tarjeta, una línea de otro importe también se junta si el día y el comercio dejan un solo candidato, y el movimiento toma el importe de la línea.
9. **El cuadre.** `statements/reconciliation.py` hace sus [cuatro comprobaciones](FEATURES.es.md#cuadre) cada vez que la pantalla pregunta.

Una línea que no se junta con nada se convierte en movimiento y pasa por las mismas propuestas, tras dos preguntas más: ¿es un traspaso entre cuentas del dueño?, ¿le sirve una regla de serie?

El dinero que entra tiene una búsqueda más larga, en `rules/incoming_payments.py`, porque hay que decidir qué gasto devuelve. Es una lista ordenada de pasos, y gana el primero que tenga respuesta.

## El modelo de datos

**Un movimiento dice que el dinero se movió; sus partes dicen qué era ese dinero.** Así, una entrada puede ser alquiler y reembolso a la vez y seguir siendo una sola línea del banco.

```mermaid
erDiagram
  ACCOUNT ||--o{ CARD : "paga con"
  ACCOUNT ||--o{ MOVEMENT : tiene
  MOVEMENT ||--o{ SPLIT : "se compone de"
  CATEGORY |o--o{ SPLIT : clasifica
  MOVEMENT |o--o{ SPLIT : "lo devuelve"
  MOVEMENT |o--o| MOVEMENT : "pareja del traspaso"
  CATEGORY ||--o{ CAP : "tiene, por mes"
  ASSET |o--o{ SPLIT : "paga renta en"
  STATEMENT ||--o{ STATEMENT_LINE : contiene
  STATEMENT_LINE |o--o| MOVEMENT : "se junta con"
  MOVEMENT ||--o{ PROPOSAL : "se propuso como"
  RULE |o--o{ PROPOSAL : hace
```

| Tabla | Qué hay que saber |
|---|---|
| `movement` | Movimiento: una entrada o salida de dinero, con su importe con signo y su estado, pendiente o confirmado. Los dos lados de un traspaso son movimientos que se apuntan el uno al otro, y no tienen partes. |
| `split` | Parte: la clase (gasto, ingreso o reembolso) y la categoría. Un gasto tiene exactamente una. Un reembolso no lleva categoría: apunta al gasto que devuelve. |
| `card` | Tarjeta: una forma de pagar desde una cuenta, sin saldo. |
| `cap` | Tope: lo máximo para gastar en una categoría, válido desde un mes hasta el siguiente tope. |
| `statement_line` | Línea: cada fila de cada fichero, guardada una vez, salvo las anteriores al día de arranque de la cuenta. Las liquidaciones de tarjeta y las cargas de la tarjeta virtual van marcadas y no tienen movimiento. |
| `rule` | Regla: la orden del dueño. Si dice cada cuánto se repite, es además un pago recurrente. |
| `proposal` | Propuesta: lo que propusieron el código y la IA, y por qué. Se conserva aunque el dueño elija otra cosa. |
| `asset` | Origen: lo que paga una renta, como el piso. Una categoría puede ser suya: así un gasto pasa a ser del piso. |
| `change_log` | Las filas que tocó cada cambio, como estaban antes. |

Lo que se puede calcular no se guarda: los saldos, los totales, los pagos esperados, la memoria y si un mes está cuadrado salen de las filas cada vez. [`schema.sql`](../service/src/aiberfinance/schema.sql), en inglés, explica cada tabla y cada columna.

## Dónde participa la IA

**La IA propone y nunca decide.** Responde a tres preguntas, y cada respuesta se comprueba antes de usarla:

| Pregunta | Qué recibe | Qué se acepta como respuesta |
|---|---|---|
| ¿De qué categoría es este gasto? | Comercio, concepto, contacto, importe, día y hora, y las categorías de gasto con sus descripciones | Una de esas categorías |
| ¿Qué devuelve esta entrada? | El contacto, el concepto, el importe, el día y la hora, y los gastos recientes a los que aún les queda algo | Algunos de esos gastos, ninguno por encima de lo que le queda |
| ¿Cómo es este fichero? | Las primeras filas de un fichero que ninguna plantilla lee | Una plantilla con la que el código sepa leerlo, aprobada por el dueño |

Los números largos se tapan antes de que salga ninguna pregunta, y en ellas nunca van cuentas ni tarjetas. La tercera se hace una sola vez por formato: desde entonces, los ficheros de ese banco los lee el código.

**Cuando falla, no se para nada.** Una captura espera cinco segundos por respuesta y sigue con la memoria o con *Otros*. Una subida tiene más paciencia, veinte segundos por pregunta y un segundo intento, pero tras cinco fallos seguidos deja de preguntar. Al terminar dice cuántas preguntas se quedaron sin respuesta.

**Una subida no bloquea el almacén mientras la IA piensa.** Primero hace un ensayo para reunir sus preguntas, las hace con el almacén libre y después corre de verdad con las respuestas. Un aviso que llegue entretanto entra. Aún no va así cuando hay que volver a proponer un pago pendiente, porque llega o se borra un gasto o porque otro pago ocupa su sitio: entonces se pregunta a la IA con el almacén bloqueado.

## Reglas que valen en todas partes

- **El dinero son céntimos enteros.** 12,40 € es `1240` en el almacén, en la API y en la web, y solo se le da formato al enseñarlo.
- **Solo `store/` toca SQLite.** Cada escritura es una transacción, y un cambio que lee antes de escribir coge primero el bloqueo de escritura, para que nada se mueva entre medias.
- **Las decisiones del dueño se pueden deshacer.** Cada cambio anota las filas que tocó. Deshacerlo las devuelve en una sola transacción, y se rechaza si algo posterior depende de ellas. Dos cosas no dejan esa anotación: un movimiento apuntado a mano, que se borra, y aprobar el formato de un banco nuevo.
- **Los números privados se recortan antes de guardar.** De cada texto del banco se quitan los números de cuenta y de tarjeta, el NIF y las referencias de mandato. De una tarjeta solo se guardan las cuatro últimas cifras, en su propia fila, y ninguna respuesta de la API las incluye. El recorte no puede cambiar nunca: una línea ya subida se reconoce por su texto recortado.
- **En el repositorio solo hay datos inventados.** Los ganchos de git rechazan un valor que aparezca en las muestras privadas del dueño, en el ordenador que las tiene.
- **El código va en inglés y la interfaz, en español.** [`GLOSSARY.md`](../GLOSSARY.md) da cada término con su nombre en inglés.

## Cómo se prueba

**Los tests manejan el sistema desde fuera, con un fichero por comportamiento.** Un test del servicio llama a la API HTTP sobre un almacén de verdad, así que el código de detrás se puede reordenar sin tocarlo.

- **Cualquier secuencia de cambios.** Un test inventa secuencias largas de operaciones y comprueba que deshacer la última deja todas las tablas como estaban.
- **Cualquier petición.** Otro manda todo lo que permite la descripción de la API en busca de un fallo.
- **La app entera.** Los tests de extremo a extremo abren la web ya construida en un navegador, a tamaño de móvil y de ordenador. Cada uno tiene su propia copia de los datos de demostración, en un día fijo, así que corren en paralelo y dan lo mismo en cualquier fecha.
- **Las uniones entre partes.** Una comprobación compara los tipos de la web con la API, y otra construye los contenedores y los prueba como lo haría un servidor.

`make check` pasa todo lo que hace falta antes de dar por bueno un cambio. [La guía de desarrollo](development.md#checks), en inglés, detalla cada comprobación, los ganchos de git y lo que corre en la CI.

## Dónde va cada cambio

- **El extracto de un banco nuevo** no necesita código si la IA está activada: el dueño sube un fichero, aprueba la vista previa y la plantilla queda guardada. Un banco integrado de serie se lee con más detalle, como el día real de una compra: pide una plantilla en `built_in.sql`, que cambia la versión del almacén, y un módulo en `statements/banks/`, nombrado en `BANKS`, en `statements/line_movements.py`.
- **Los avisos de un banco nuevo** necesitan sus patrones en `capture/notice_reader.py`, el nombre del banco en `capture/schemas.py` y elegir su lector en `capture/capture.py`. Antes se cambia el contrato.
- **Una pantalla nueva** es una carpeta en `web/src/screens/` y una entrada en `web/src/app/App.tsx`. Lo que lee al abrirse va también en la lista del principio de `web/src/offline/sw.ts`, o se abrirá vacía sin conexión. Si necesita datos nuevos, el endpoint va en el área a la que pertenecen.
- **Un proveedor de IA nuevo** es un módulo en `ai/providers/`, una línea en su registro y su librería entre las dependencias.

## Las decisiones principales

Cada una tiene su documento en [`docs/adr/`](adr), con las alternativas que se descartaron.

| Decisión | Por qué |
|---|---|
| [Hacerla propia, con SQLite, un servicio y una web](adr/0001-almacen-e-interfaz-propios.md) | A las herramientas ya hechas les faltaba el estado pendiente o el vínculo entre un reembolso y su gasto, y otro servidor de base de datos no aporta nada a un solo usuario. |
| [Dividir el dinero que entra, nunca un gasto](adr/0002-una-entrada-se-divide-en-partes.md) | Una entrada puede ser alquiler y reembolso a la vez; una compra en dos categorías no se daba en la práctica. |
| [Crear el lado que falta de un traspaso](adr/0003-el-lado-que-falta-de-un-traspaso-lo-crea-el-sistema.md) | Casi siempre se avisa solo de un lado, y sin el otro los saldos estarían mal hasta el extracto. |
| [Una tarjeta no es una cuenta](adr/0004-las-tarjetas-no-son-cuentas.md) | Importa lo que se ha gastado en el mes, el día de la compra, no cuándo liquida el banco la tarjeta. |
| [El código lee los extractos, la IA solo describe un formato nuevo](adr/0005-el-extracto-lo-lee-el-codigo-con-una-plantilla.md) | Un modelo puede cambiar una cifra al copiar cientos de líneas, y el fichero lleva números de cuenta. |
| [Medir el piso por el dinero que entra y sale](adr/0006-el-piso-se-mide-por-el-dinero-que-entra-y-sale.md) | Da una cifra que el dueño puede encontrar en el banco, y un impuesto anual deja de estropear el presupuesto personal. |
| [Céntimos enteros](adr/0007-el-dinero-se-guarda-en-centimos-enteros.md) | SQLite no tiene un tipo decimal, y las sumas tienen que ser exactas. |
| [Nombres en inglés en el esquema](adr/0008-los-nombres-del-esquema-van-en-ingles.md) | Un solo idioma para todo lo que el usuario no ve. |
| [Guardar los textos recortados](adr/0009-el-almacen-guarda-los-textos-recortados.md) | Si no, el almacén y todas sus copias llevarían números de tarjeta enteros y el NIF. |
| [Dos repositorios y un contrato](adr/0010-un-repo-publico-para-el-sistema-y-otro-privado-para-los-workflows.md) | Un workflow exportado lleva identificadores de credenciales y puede arrastrar avisos reales. |
| [Ningún proveedor de IA fijo](adr/0011-la-ia-externa-no-se-ata-a-un-proveedor.md) | Cambiar de modelo es un ajuste, y cambiar de proveedor, un módulo pequeño. |
| [Las reglas de serie son del producto](adr/0012-las-filas-integradas-son-del-producto.md) | Las necesita cualquier almacén nuevo, tenga los datos privados que tenga. |
| [No esperar a la IA con el almacén bloqueado](adr/0013-la-ia-no-se-espera-con-el-almacen-bloqueado.md) | Un aviso que llegaba durante una subida se rechazaba. |
| [Organizar el servicio por áreas](adr/0014-el-servicio-se-organiza-por-areas.md) | Entender una función es abrir una sola carpeta. |
