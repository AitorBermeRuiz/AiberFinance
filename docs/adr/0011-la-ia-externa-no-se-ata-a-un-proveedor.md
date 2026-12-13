---
status: accepted
---

# La IA externa no se ata a un proveedor ni a un modelo

Fecha: 2026-12-13

El proveedor de IA y su modelo se eligen por configuración: `AIBERFINANCE_AI_PROVIDER` y `AIBERFINANCE_AI_MODEL`, con la clave de cada proveedor en su propia variable (`AIBERFINANCE_ANTHROPIC_API_KEY`). El código no nombra ningún modelo. Todo lo que no depende del proveedor (las instrucciones, el gasto que se envía, el esquema de la respuesta con la lista de categorías, la lectura de la respuesta) está escrito una vez. Cada proveedor tiene un adaptador pequeño en `service/src/aiberfinance/ai_providers/` que solo hace la llamada con el SDK de ese proveedor y dice si el modelo terminó bien. El primero es Anthropic. Lo decidió el dueño al construir la issue #30, que pedía un adaptador sobre el SDK de Anthropic: "No quiero casarme a ningún proveedor o modelo".

## Considered Options

- **Un adaptador sobre el SDK de Anthropic, con el modelo en la configuración.** Lo que pedía la #30. Descartado: cambiar de proveedor obligaba a reescribir el adaptador entero.
- **Una librería que habla con muchos proveedores (Pydantic AI).** Cambiar de proveedor sería solo configuración. Descartado por el dueño: prefiere no depender de una capa ajena y escribir el adaptador de cada proveedor que use.
- **La API compatible con OpenAI que ofrecen varios proveedores.** Descartado: cada proveedor la imita a su manera, y Anthropic dice que la suya no está pensada para producción.

## Consequences

- Cambiar de modelo, o de proveedor entre los que ya tienen adaptador, es cambiar la configuración y reiniciar.
- Un proveedor nuevo es un módulo en `ai_providers/` con su llamada, una línea en el registro de proveedores y su SDK en las dependencias. El resto no se toca.
- Sin `AIBERFINANCE_AI_PROVIDER` no hay IA y valen los respaldos. Con proveedor pero sin modelo, o con un proveedor desconocido, el servicio no arranca. Sin la clave del proveedor arranca sin IA y lo avisa en el log.
- La IA no busca en internet. El dueño lo descartó el 2026-12-13 y lo volverá a plantear si la IA no acierta lo suficiente.
