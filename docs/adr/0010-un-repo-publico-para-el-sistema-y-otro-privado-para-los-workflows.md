---
status: accepted
---

# Un repo público para el sistema y otro privado para los workflows de n8n

Fecha: 2026-12-07

> **Cambio del 2026-12-27:** el dueño decide que este repo sea privado, sin pagar GitHub Pro. Lo demás sigue igual: dos repos, y todo lo que se sube a este lleva datos inventados, como si fuera público. En el plan gratuito, un repo privado no tiene protección de ramas ni secretos de entorno, así que el límite de los despliegues a `main` lo pone Tailscale (`docs/deploy.md`).

El sistema vive en un solo repositorio público: el servicio y el front en carpetas distintas (`service/` y `web/`), sin carpeta compartida y sin herramientas de monorepo. Los workflows de n8n, también los de este sistema, viven en otro repositorio, privado, que es además dueño del contenedor de n8n. Los dos repos se hablan solo por un contrato escrito en `docs/workflows-contract.md`: las dos operaciones de captura, la confirmación de la copia con su carpeta en solo lectura, y la red de Docker que comparten. n8n es la única puerta pública: el servicio no tiene nombre público. Lo decidió el dueño en "Destino de las piezas actuales".

## Considered Options

- **Front y servicio en repos distintos.** Descartado: se despliegan juntos, así que un cambio del contrato de la API serían dos PR que coordinar, y un cambio que atraviesa almacén, servicio, API y front no cabría en un solo diff.
- **Una carpeta compartida entre front y servicio.** Descartado: el contrato lo escribe un solo lado. Los tipos del front se generan del OpenAPI del servicio y una comprobación falla si se desfasan.
- **Los workflows dentro del repo del sistema.** Descartado: una exportación de n8n lleva identificadores de credenciales y rutas de webhook y puede arrastrar avisos reales del banco, y este repo es público. Además n8n sirve a otros proyectos del dueño y tiene su propio ciclo de versiones.
- **Que la captura llegue directa al servicio desde internet.** Descartado: el servicio no tiene login (ADR 0001), así que una regla de red mal puesta publicaría todos los datos. Con n8n delante, el servicio no tiene ninguna ruta pública.
- **Que el servidor baje el código en vez de recibirlo de la CI.** Descartado: su ventaja (GitHub no guarda ninguna llave) es estrecha, y desplegar desde GitHub Actions da el registro de cada despliegue, el correo de fallo y la comprobación programada de los workflows.

## Consequences

- Un cambio del contrato va primero en este repo y después en el de workflows. Nada lo comprueba entre los dos repos: el documento del contrato es la única referencia.
- El workflow de copias no es una tubería tonta: sube, baja, compara, confirma y borra. Su lógica vive fuera de este repo.
- Si n8n se reinicia, un aviso que llegue en ese momento se pierde y su movimiento entra más tarde con el extracto.
- Los datos reales del dueño (muestras, mapa, prototipos y tableros) viven en `.scratch/` y `design/` dentro de la copia local de este repo, fuera de git. Lo único que impide subirlos es el `.gitignore`.
- Todo lo que se sube, también la spec y los tickets, lleva datos inventados con la forma real.
