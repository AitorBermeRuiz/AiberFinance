---
status: accepted
---

# Almacén e interfaz propios: SQLite, un servicio y un front web instalable

Fecha: 2026-11-17

El sistema de finanzas se construye propio en vez de adoptar una aplicación autoalojada. Los datos viven en un único fichero SQLite en el servidor, que es la única fuente de verdad; solo el servicio FastAPI lo lee y lo escribe. La interfaz es una web instalable: un proyecto de front separado, desplegado en su propio contenedor, que consume la API del servicio bajo el mismo nombre de host. A la interfaz se llega solo por Tailscale; el webhook de captura sigue público con cabecera secreta.

El motivo de fondo son las restricciones del sistema: un solo usuario, datos en servidor propio y ningún servicio de pago.

## Considered Options

- **Adoptar Actual Budget o Firefly III.** Descartado por el dueño: quiere construirlo él. Además, a Actual le faltan el estado "pendiente" y el vínculo reembolso–gasto, y a Firefly III el estado "pendiente" y una web instalable oficial.
- **App de iOS en Swift.** Descartada: exige 99 USD al año para tener firma estable y avisos, no cubre el Mac y solo gana en widgets, acciones de Atajos y Face ID.
- **Seguir en Google Sheets, o escribir en Sheets y en el almacén a la vez.** Descartado: Sheets no expresa bien el vínculo reembolso–gasto ni el par de un traspaso, y la escritura doble obliga a mantener dos sitios cuadrados.
- **Postgres.** Descartado: otro contenedor que mantener sin beneficio para un solo usuario.
- **HTML generado en el servidor.** Descartado por el dueño: quiere un front separado que consuma los datos del servidor.
- **Front y API en nombres de host distintos.** Descartado: obliga a configurar CORS, a publicar dos direcciones y, si se migra a Cloudflare Access, a tratar aparte las peticiones previas `OPTIONS`.
- **Cloudflare Access o login propio expuesto a internet.** Se empieza cerrado con Tailscale; Cloudflare Access queda como salida si la fricción diaria de la VPN molesta.

## Consequences

- La aplicación no lleva login propio: la puerta es la capa de red. No debe apoyarse en nada específico de Tailscale (por ejemplo, su identidad de usuario), para que migrar a Cloudflare Access sea solo configuración.
- Una web instalable va atada a su dirección: cambiar de nombre de host obliga a reinstalarla en el iPhone y a volver a dar permiso de avisos.
- Si Tailscale está desconectado en el iPhone, la interfaz no carga.
- Escribir exige conexión. Lo que el front guarde en el dispositivo es caché; no hay cambios en cola para sincronizar después.
- El contenedor del front reenvía `/api` al servicio por la red de Docker. El navegador ve un solo origen, así que no hay CORS.
- La deduplicación y las reglas de categorización dejan de vivir en la hoja de Sheets y pasan al almacén.
- Cualquier otra pieza que quiera leer o escribir datos (n8n, el servidor MCP) pasa por la API del servicio, nunca abre el fichero.
