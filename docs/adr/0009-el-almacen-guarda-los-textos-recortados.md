---
status: accepted
---

# El almacén guarda los textos recortados y, de cada tarjeta, solo las cuatro últimas cifras

Fecha: 2026-12-03

El texto de un aviso o de una línea de extracto se recorta antes de guardarlo: se le quitan los números de cuenta y de tarjeta, el NIF y las referencias de mandato. El almacén no guarda el texto del banco entero en ningún sitio. La única cifra de una tarjeta que se guarda son sus cuatro últimas, en la tabla de tarjetas, porque es lo único que trae un aviso para decir con qué tarjeta se pagó. Lo decidió el dueño en "Esquema del almacén".

## Considered Options

- **Guardar el texto del banco entero.** Nada se pierde y nunca habría que volver a subir un fichero. Descartado por el dueño: el almacén y todas sus copias llevarían números de tarjeta enteros y el NIF.
- **Guardar los dos, recortado y entero.** Descartado: las copias llevan los números igual.
- **Las cuatro últimas cifras en la configuración del servidor.** Descartado: añadir o cambiar una tarjeta obligaría a tocar la configuración y reiniciar.
- **No guardar ninguna cifra y deducir la tarjeta de los extractos ya subidos.** Es lo que hace el prototipo. Descartado para el sistema real: hasta el primer extracto, un aviso no sabría si la compra fue a crédito o a débito.

## Consequences

- Lo recortado no se recupera. Si un día hiciera falta, hay que volver a subir los ficheros; el almacén no los conserva.
- El recorte tiene que dar siempre el mismo resultado: una línea ya subida se reconoce, entre otras cosas, por su texto recortado. Cambiar la forma de recortar haría que las líneas viejas entrasen otra vez como nuevas.
- Una línea de liquidación pierde el número de contrato, que era lo que decía de qué tarjeta es. Por eso la línea guarda a qué tarjeta corresponde, resuelto al leerla.
- Las cuatro últimas cifras viven solo en el almacén y en sus copias. No salen a la IA externa ni se escriben en el tracker ni en el repo.
- Una copia del almacén sigue siendo privada: lleva nombres de contactos, conceptos e importes.
