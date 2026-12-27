---
status: accepted
---

# La IA no se espera con el almacén bloqueado

Fecha: 2026-12-17

Ninguna escritura que tenga el bloqueo de escritura del almacén (`BEGIN IMMEDIATE`) espera una respuesta de la IA. Cuando una escritura larga necesita a la IA, como una subida de extracto que crea movimientos y propone su categoría, primero hace una pasada en seco que solo apunta sus preguntas. Después se le pregunta a la IA sin el bloqueo puesto, y por último la escritura corre de verdad con las respuestas ya sabidas (`AnsweredBefore` en `ai/port.py`, `_answered_first` en `statements/statements.py`). Lo vio el agente que construía la subida de extractos (hito 3), y la revisión lo exigió antes de fusionar: con la IA esperada bajo el bloqueo, un aviso capturado mientras tanto se rechazaba con "database is locked".

## Considered Options

- **Esperar a la IA dentro de la transacción.** Era lo más sencillo. Descartado: la IA tarda hasta 5 s por pregunta, una subida puede hacer muchas, y mientras tanto el almacén rechaza cualquier otra escritura, también la captura de avisos.
- **Escribir sin propuesta y preguntar después.** Descartado: el movimiento quedaría un rato sin propuesta y haría falta una segunda escritura por cada uno.

## Consequences

- Una pregunta que la pasada en seco no vio se trata como una que la IA no sabe contestar: el movimiento cae en los respaldos (memoria, reglas u Otros).
- Como nadie espera con el almacén bloqueado, las preguntas ya apuntadas se hacen de cuatro en cuatro, tras una primera sola, y dejan de hacerse si cinco seguidas quedan sin respuesta. Una subida de extracto puede darle además más tiempo a la IA que una captura: hasta 20 s por pregunta y un segundo intento si falla (issue #224). La captura sigue con sus 5 s y un solo intento, y separar o juntar una línea a mano también, porque el dueño espera la respuesta.
- Lo fijan los tests que intentan escribir en el almacén mientras se pregunta a la IA y esperan encontrarlo libre (`test_creating_a_movement_from_a_line.py` y `test_separating_a_wrong_join.py`).
- Una escritura nueva que pregunte a la IA sigue la misma forma.
