<a id="top"></a>

<div align="center">

<img width="100%" alt="AiberFinance. Un pago con tarjeta entra en el logotipo, un hocico de cerdo, y sale guardado en su categoría. Tus gastos se apuntan solos." src="docs/assets/banner-es.svg" />

<p><strong>El registro de tu dinero, en tu propio servidor, que se rellena con los avisos de tu banco.</strong><br/>
Pagas con la tarjeta y el gasto te espera en la Bandeja con una categoría propuesta. Tú solo confirmas.</p>

<p>
<a href="https://github.com/AitorBermeRuiz/AiberFinance/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/AitorBermeRuiz/AiberFinance/ci.yml?branch=main&style=for-the-badge&labelColor=141715&color=d0ed91&label=CI" alt="CI"></a>
<img src="https://img.shields.io/badge/Python-3.13-81a58f?style=for-the-badge&labelColor=141715" alt="Python 3.13">
<img src="https://img.shields.io/badge/React-19-81a58f?style=for-the-badge&labelColor=141715" alt="React 19">
<img src="https://img.shields.io/badge/SQLite-81a58f?style=for-the-badge&labelColor=141715" alt="SQLite">
<a href="LICENSE"><img src="https://img.shields.io/badge/licencia-todos_los_derechos_reservados-b0bcaf?style=for-the-badge&labelColor=141715" alt="Licencia: todos los derechos reservados"></a>
</p>

<p>
<a href="#qué-hace"><strong>Qué hace</strong></a> &bull;
<a href="#cómo-funciona"><strong>Cómo funciona</strong></a> &bull;
<a href="#probar-la-demo"><strong>Probar la demo</strong></a> &bull;
<a href="#privacidad"><strong>Privacidad</strong></a> &bull;
<a href="#estado"><strong>Estado</strong></a>
</p>

<p><a href="README.md">English</a> &bull; <strong>Español</strong></p>

</div>

---

Apuntar cada gasto a mano acaba cansando, y las apps que lo hacen por ti piden entrar en tu banco. AiberFinance lee los avisos que el banco ya te manda, así que no das a nadie acceso a tus cuentas. A final de mes compara lo registrado con el extracto del banco y te dice si cuadra.

https://github.com/user-attachments/assets/58ee3e95-cc35-4516-a99d-46bac3b93cdf

<p align="center"><em>AiberFinance en dos minutos y medio. Todos los nombres e importes que salen son inventados.</em></p>

## Qué hace

- **Los gastos se apuntan solos.** El aviso de un pago con tarjeta se convierte en un movimiento con su comercio, importe y fecha. El efectivo se apunta en un momento.
- **Una categoría, y su porqué.** Tus reglas clasifican un gasto al instante. Si no hay regla, te propone lo que elegiste la última vez en ese comercio, o lo que sugiere una IA opcional, y tú tienes la última palabra.
- **Una Bandeja pensada para el móvil.** Desliza a la derecha para confirmar y a la izquierda para cambiar la categoría.
- **Gastos compartidos que salen bien.** Une el dinero que te manda un amigo con la cena que te devuelve, o repártelo entre varios gastos, y en tus cuentas queda solo tu parte.
- **Un presupuesto con topes.** Cada categoría tiene su tope al mes, y los pagos recurrentes que aún no han llegado se enseñan aparte.
- **Meses que cuadran.** Sube el extracto del banco: cada línea se junta con su movimiento, se crean los que faltaban y la app enseña lo que no coincide.
- **Marcha atrás.** Los cambios recientes salen en una lista, cada uno con su botón para deshacerlo.
- **Una app que se abre sin conexión.** Instálala en el iPhone o en el Mac: sin conexión enseña los últimos datos que vio, y para cambiar algo hay que volver a tenerla.
- **Pocos recordatorios.** A las 8:00 y a las 18:00, si algo espera en la bandeja, cada dispositivo que los quiera dice cuántas cosas son, y nada más. El último día del mes, si sobra dinero, uno más dice cuánto.

También lleva un piso alquilado aparte de tus gastos personales: alquiler cobrado, facturas pagadas, resultado y rentabilidad.

<table>
<tr>
<td width="50%"><img alt="La pantalla Resumen: gastos, ingresos y diferencia del mes" src="docs/assets/summary.png" /></td>
<td width="50%"><img alt="La Bandeja: gastos pendientes, cada uno con su categoría propuesta y el motivo" src="docs/assets/inbox.png" /></td>
</tr>
<tr>
<td align="center"><sub><strong>Entiende.</strong> El mes de un vistazo (<em>Resumen</em>)</sub></td>
<td align="center"><sub><strong>Confirma.</strong> Cada propuesta dice por qué (<em>Bandeja</em>)</sub></td>
</tr>
<tr>
<td width="50%"><img alt="El Presupuesto: una barra por categoría frente a su tope del mes, en rojo si se pasa" src="docs/assets/budget.png" /></td>
<td width="50%"><img alt="El Cuadre: las comprobaciones de cada cuenta en noviembre, con la cuenta principal cuadrada" src="docs/assets/reconciliation.png" /></td>
</tr>
<tr>
<td align="center"><sub><strong>Controla.</strong> Un tope para cada categoría (<em>Presupuesto</em>)</sub></td>
<td align="center"><sub><strong>Cuadra.</strong> Lo registrado frente al extracto (<em>Cuadre</em>)</sub></td>
</tr>
</table>

<div align="center"><sub>La app real con sus datos de demostración: todos los nombres e importes son inventados.</sub></div>

## Cómo funciona

<img align="right" width="230" alt="La Bandeja en un iPhone, enseñando los gastos de uno en uno" src="docs/assets/inbox-phone.png" />

1. **El banco te avisa.** Un atajo del iPhone, o un workflow que recibe los correos de alerta del banco, reenvía el aviso tal cual.
2. **El servicio lo lee** y guarda un movimiento pendiente con una categoría propuesta.
3. **Tú lo confirmas** en la Bandeja, o lo cambias. Una regla puede hacerlo por ti a partir de entonces.
4. **A final de mes** subes el extracto que descargas del banco y el mes se comprueba con él.

| Término | Qué significa |
|---|---|
| **Movimiento** | Dinero que entra o sale: un gasto, un ingreso, un traspaso o un reembolso. |
| **Pendiente** | Clasificado con una propuesta que aún no has confirmado. |
| **Regla** | Tu orden para clasificar solo todo lo que encaje. |
| **Línea** | Una fila del extracto. Se junta con el movimiento al que corresponde. |
| **Cuadrado** | No falta ninguna línea, y cada línea y cada movimiento tienen su pareja. |

<br clear="right"/>

```mermaid
flowchart LR
  notice["Aviso del banco"] --> flow["Atajo del iPhone o correo de alerta<br/>+ workflows privados"]
  flow --> service["Servicio<br/>FastAPI"]
  statement["Extracto del banco"] --> web["Web<br/>React"]
  cash["Efectivo, a mano"] --> web
  web <--> service
  service <--> store[("SQLite")]
  service -. opcional .-> ai["IA externa"]
```

El servicio es el único dueño de los datos, un solo fichero SQLite. La parte que recibe los avisos del móvil vive en otro repositorio, privado; [el contrato entre los dos](docs/workflows-contract.md) es público y está en inglés.

### Qué sabe leer

| Origen | Qué admite |
|---|---|
| Avisos de Openbank | Pagos con tarjeta, transferencias, Bizum y avisos previos de recibos |
| Correos de alerta de CaixaBank | Transferencias enviadas |
| Extractos de Openbank y CaixaBank | De serie |
| Extracto de otro banco (CSV, Excel o tabla HTML) | La IA propone cómo leer las columnas, tú apruebas una vista previa y, desde entonces, el código lee los ficheros de ese banco sin ayuda |

## Probar la demo

Para el autor y para quien tenga su permiso escrito (consulta la [Licencia](#licencia)). Hacen falta [uv](https://docs.astral.sh/uv/), `make` y la versión de Node que dice [`web/.nvmrc`](web/.nvmrc). Desde la raíz del repo:

```sh
make dev
```

Abre <http://localhost:5173>. Arranca el servicio y la web con unos tres años de movimientos inventados, que se generan de nuevo en cada arranque, y con una IA de mentira que no necesita clave, salvo que `.env` configure la de verdad (en Ajustes, más abajo). <kbd>Ctrl</kbd>+<kbd>C</kbd> para los dos.

Para ver llegar un gasto, mándale un aviso inventado desde otra terminal y mira en la Bandeja:

```sh
export AIBERFINANCE_CAPTURE_TOKEN=dev-token
curl -X POST http://127.0.0.1:8000/api/capture/notices \
  -H "X-Api-Token: $AIBERFINANCE_CAPTURE_TOKEN" -H 'Content-Type: application/json' \
  -d '{"source": "openbank", "raw_text": "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en SUPERMERCADO EJEMPLO ES."}'
```

Las operaciones de la API están en <http://127.0.0.1:8000/docs>.

<details>
<summary><b>Ajustes</b></summary>

| Variable | Qué fija |
|---|---|
| `AIBERFINANCE_CAPTURE_TOKEN` | El token que debe traer un aviso. Sin él, el servicio no arranca. |
| `AIBERFINANCE_STORE` | Ruta del fichero SQLite. Por defecto, `aiberfinance.db`. |
| `AIBERFINANCE_STARTUP_DATA` | Fichero SQL con las cuentas, tarjetas y categorías con las que empieza un almacén nuevo. |
| `AIBERFINANCE_OWNER_NAME` | Tu nombre como lo escriben los bancos, para distinguir tus traspasos de los gastos. |
| `AIBERFINANCE_AI_PROVIDER` | La IA externa: hoy, `anthropic`. Sin él, no se usa ninguna. |
| `AIBERFINANCE_AI_MODEL` | El modelo. Obligatorio si hay proveedor. |
| `AIBERFINANCE_ANTHROPIC_API_KEY` | La clave del proveedor. |
| `AIBERFINANCE_BACKUP_PUBLIC_KEY` | La clave pública que cifra las [copias](docs/backups.md) de cada noche. Sin ella no se hace ninguna. |
| `AIBERFINANCE_BACKUP_FOLDER` | La carpeta donde se dejan. `backups` por defecto. |
| `AIBERFINANCE_PUSH_PRIVATE_KEY` | La clave que activa los [recordatorios](docs/reminders.md). Sin ella no se envía ninguno. |
| `AIBERFINANCE_PUSH_CONTACT` | Tu correo, que piden los servicios de notificaciones. Obligatorio con esa clave. |
| `AIBERFINANCE_API` | Dónde busca la web el servicio. Por defecto, `http://127.0.0.1:8000`. Los contenedores no lo usan. |
| `AIBERFINANCE_WEB_PORT` | El puerto de los contenedores en la máquina. Por defecto, `8080`. |

Para usar la IA de verdad, guarda sus ajustes en `.env`, en la raíz del repo, que git ignora:

```sh
# .env
AIBERFINANCE_AI_PROVIDER=anthropic
AIBERFINANCE_AI_MODEL=claude-opus-5-5
AIBERFINANCE_ANTHROPIC_API_KEY=<tu clave>
```

</details>

## Ejecutarla en contenedores

Así funciona en un servidor. Hacen falta Docker 25 con Compose 2.24.4, o posteriores, y `make`. Para probarla con datos inventados:

```sh
make containers-demo
```

Construye las imágenes del servicio y de la web, las arranca y escribe la dirección, <http://127.0.0.1:8081>. `make containers-demo-down` las para y borra esos datos.

Con tus datos, escribe los ajustes en `.env`, en la raíz del repo: como mínimo `AIBERFINANCE_CAPTURE_TOKEN` y, para el primer arranque, `AIBERFINANCE_STARTUP_DATA`, porque sin él un almacén nuevo no tiene cuentas y después ya no lo lee. Luego ejecuta:

```sh
make containers-up
```

La app queda en <http://127.0.0.1:8080>, y solo desde esa máquina: publicarla dentro de tu red privada es cosa de un proxy tuyo. El servicio no publica ningún puerto. Repetir la orden reconstruye las imágenes y reinicia la app, y `make containers-down` la para. Las dos conservan el almacén, que vive en el volumen de Docker `aiberfinance_store`. [La guía de desarrollo](docs/development.md#the-containers), en inglés, da los detalles.

## Privacidad

| Dato | Adónde va |
|---|---|
| Tus movimientos, cuentas y líneas de extracto | A un solo fichero SQLite en tu propio servidor y, en cada dispositivo donde abras la app, a una copia sin cifrar de lo último que enseñaron sus pantallas, para abrirla sin conexión |
| La contraseña de tu banco | A ningún sitio: la app nunca la pide ni se conecta al banco |
| Lo que ve la IA, si la activas | Los textos de un gasto o de una entrada de dinero (con el nombre del contacto, si lo hay), su importe, fecha y hora, tus categorías de gasto y los gastos recientes que esa entrada podría devolver. De un extracto desconocido, sus primeras filas. Los números largos, como los de tarjeta o cuenta, se tapan antes de que salga nada. |
| Un recordatorio, si los activas | Pasa por el servicio de notificaciones del navegador del dispositivo (de Apple, Google, Mozilla o Microsoft), con tu correo de contacto. Lo que dice viaja cifrado: el número de cosas que esperan o, a fin de mes, el sobrante y los pagos que descuenta. |

La app no tiene inicio de sesión propio: está pensada para entrar solo desde una red privada.

## Estado

Se construye en seis hitos. Los cinco primeros están hechos: captura, clasificación, extractos, presupuesto y piso. El sexto, en curso, trae [el despliegue, las copias de seguridad, los recordatorios y la app instalable](https://github.com/AitorBermeRuiz/AiberFinance/issues). Ya funciona [en contenedores](#ejecutarla-en-contenedores).

## Desarrollo

```sh
make check
```

pasa todos los linters, comprobadores de tipos y tests, incluidos los de extremo a extremo. [La guía de desarrollo](docs/development.md), en inglés, explica cada parte, los ganchos de git y cómo repetir estas capturas. Las decisiones de diseño están en [`docs/adr/`](docs/adr) y el vocabulario, en [`GLOSSARY.md`](GLOSSARY.md).

## Licencia

Todos los derechos reservados. El código es público para leerlo, no para usarlo: ejecutarlo, copiarlo o reutilizarlo necesita permiso escrito del autor. Consulta [`LICENSE`](LICENSE).

<div align="center">
<br/>
<img src="web/public/logo.svg" width="48" alt="Logotipo de AiberFinance" />
<br/>
<sub>Tus gastos se apuntan solos · <a href="#top">volver arriba ↑</a></sub>
</div>
