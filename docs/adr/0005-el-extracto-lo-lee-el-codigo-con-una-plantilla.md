---
status: accepted
---

# El extracto lo lee el código con una plantilla; la IA solo describe un formato nuevo

Fecha: 2026-11-29

El dueño quiere poder subir el extracto de cualquier banco, no solo los tres ficheros de hoy, y propuso un sistema con IA (LangGraph o varios modelos que se repartan un fichero largo). Se decide que el fichero lo lee siempre el código, con una plantilla que dice qué columna es cada dato y cómo se escriben fechas e importes. Ante un formato desconocido, la IA recibe la cabecera y unas pocas filas con los números largos tapados y devuelve la plantilla, una sola vez; el dueño aprueba lo leído y la plantilla se guarda. Lo que viene después de leer (juntar, líneas nuevas, cuadre) trabaja sobre líneas ya leídas y no depende del banco.

## Considered Options

- **Que la IA lea el fichero entero y devuelva las líneas.** Descartado por tres motivos. Puede cambiar una cifra al copiar cientos de líneas, y aquí cada importe tiene que cuadrar al céntimo. El fichero lleva números de cuenta y de tarjeta en la cabecera y en las líneas, y la restricción fija del sistema es que esos números nunca salen a una IA externa. Y el coste crece con el tamaño del fichero.
- **Varios modelos que parten un fichero largo, orquestados con LangGraph.** Descartado: con la plantilla la longitud da igual y solo hay una llamada a la IA. LangGraph sería una dependencia para un flujo de un paso.
- **Un lector escrito a mano por cada banco y nada más.** Descartado por el dueño: no quiere tocar código para añadir un banco.

## Consequences

- Solo se leen tablas (Excel, CSV, tabla HTML). El PDF queda fuera, en Ideas para después.
- Lo que el sistema sabe de más sobre Openbank y CaixaBank (la fecha real escrita en el texto, la forma de la línea de Bizum, el texto de la liquidación) es código de esos dos bancos. Un banco nuevo se lee con menos detalle: vale la fecha valor y clasifican la memoria y la IA.
- Las plantillas viven en el almacén. Un banco nuevo es una cuenta nueva, que el sistema sugiere y el dueño crea.
- Si un fichero no trae saldo por línea, no se puede comprobar que no falten líneas.
