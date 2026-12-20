---
status: accepted
---

# El servicio se organiza por áreas, no por capas

Fecha: 2026-12-20

El código del servicio (`service/src/aiberfinance/`) se agrupa por lo que hace el sistema: un paquete por área (`capture/`, `inbox/`, `movements/`, `rules/`, `recurring/`, `statements/`, `accounts/`, `budget/`, `totals/`, `assets/` y `changes/`), más `ai/` para el puerto de la IA externa y sus proveedores y `shared/` para lo que usan todas (`bounds.py`, `trimming.py`). Dentro de cada área los ficheros se llaman siempre igual: `routes.py` añade sus endpoints, `schemas.py` guarda los modelos que esos endpoints reciben y devuelven, y los demás módulos son su lógica, con el nombre de lo que hacen. Un área solo tiene los ficheros que necesita. `api.py` monta la aplicación (el almacén, el token de captura, la forma de los rechazos) y añade las rutas de cada área; conserva su nombre porque el servicio se arranca con `aiberfinance.api:app_from_env`. `store/` no cambia: sigue siendo el único código que toca SQLite, con un módulo por área.

Lo decidió el dueño el 2026-12-20. Con los 40 módulos sueltos en la raíz del paquete y 51 de los 58 endpoints en un solo `api.py`, no se veía dónde estaban los endpoints, los modelos de la API ni la lógica de cada área, ni había forma de explicarle el repo a otra persona.

## Considered Options

- **Por capas** (`routers/`, `schemas/`, `services/`, `repositories/`), la estructura más habitual. Descartada: reparte cada área en cuatro carpetas, así que entender o cambiar una sola cosa obliga a abrirlas todas, y la spec (#3, `### Architecture`) ya pide un módulo por área detrás de una capa de API fina.
- **Por áreas, con los mismos nombres de fichero dentro de cada una.** Elegida: lo de un área está junto, y los nombres dicen dónde están sus endpoints, sus modelos y su lógica sin abrir nada.
- **Repartir también el almacén por áreas** (un `store.py` en cada paquete). Descartada por ahora: «solo `store/` toca SQLite» se comprueba de un vistazo, y moverlo sería otro cambio con su propia revisión.

## Consequences

- Un modelo de Pydantic va en `schemas.py` si aparece en el documento OpenAPI. Los que no cruzan la frontera HTTP, como las preguntas a la IA, se quedan con su lógica.
- Un endpoint va en el `routes.py` del área cuya lógica llama, aunque su ruta empiece por otra: `POST /api/movements/{movement_id}/confirm` confirma desde la Bandeja y está en `inbox/routes.py`.
- Los `__init__.py` de las áreas están vacíos, así que cada import dice de qué módulo viene.
- Los tests siguen en una sola carpeta, un fichero por comportamiento. Ordenarlos por área queda para más adelante.
- La mudanza no cambió el comportamiento: el documento OpenAPI dice lo mismo, solo con sus rutas en el orden de las áreas, y lo fijan los tests de siempre.
