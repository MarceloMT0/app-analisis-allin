# DEC-090 — Cantidad mínima de cambio por componente

Aceptada. Sustituye el alcance de DEC-069 y DEC-070 para cálculos nuevos.

El umbral corresponde al componente y sistema exactos de la clasificación efectiva.
Una cantidad configurada en Allin vale para todos sus códigos y variantes. Al
heredar del Maestro se usa el mayor valor positivo y finito del componente. La
elección conserva el umbral más exigente si hay diferencias. Cuando no hay un
valor válido, se usa 1. El valor se compara en la unidad ERP de cada salida neta
según la agrupación vigente. Cada movimiento conserva sus unidades y procedencia.

El PUT de cantidades mínimas valida el alcance de componente, versión y lote.
Guardar o restaurar es una operación auditada y solicita el cálculo preventivo.
Los valores históricos por código y variante se conservan en sus tablas y quedan
fuera de la resolución vigente. Cambiar la variante de un código no altera su
mínimo. El esquema y el Maestro original se conservan.

El worker aplica el criterio a una copia efectiva del Maestro usando el ajuste
congelado en la ejecución. Las publicaciones previas mantienen sus resultados.
La interfaz muestra un editor compartido y agrupa origen y restauración en un
desplegable.
