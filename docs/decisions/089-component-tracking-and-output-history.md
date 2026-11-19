# DEC-089: Seguimiento del componente y consulta de todas las salidas netas

Fecha: 2026-11-17. Estado: aceptada e implementada.

## Controles independientes

`Activo en Ficha` determina el seguimiento del componente y sistema exactos en
Ficha, Estado de piezas y Comparar críticos. El estado En uso/Fuera de uso pertenece
al código ERP y se conserva por separado para su utilización presente y futura.
Ninguno elimina evidencia histórica. No se activan códigos ni se modifican fuentes
para recuperar salidas omitidas.

El Maestro heredado repite el flag de seguimiento por código. El adaptador considera
seguido un componente/sistema cuando alguna de sus declaraciones es afirmativa;
incorpora entonces sus códigos clasificados para reconocer cambios. Si todas son
negativas, queda fuera de Ficha. Un sistema vacío es una identidad exacta. Esta
adaptación no replica estados entre productos.

## Edición en Allin

Catálogo → Componentes → detalle → Configuración ofrece «Controlar en Ficha».
El cambio se guarda al seleccionar Sí/No y solicita recálculo. «Usar valor
importado» elimina la elección explícita. No modifica el estado En uso/Fuera de
uso de los códigos, sus salidas ni el Maestro de origen.

La columna nullable `operation_component_workspace.ficha_tracking` (migración
0041) pertenece al sujeto componente/sistema exactos: `NULL` hereda el Maestro,
`true` habilita seguimiento y `false` lo deshabilita. Comparte versión optimista,
actor, fecha y auditoría del workspace; repetir el mismo valor no crea auditorías
ni trabajos. Admite sistema vacío exacto. Solo administradores pueden guardar.

El worker congela la configuración y la aplica exclusivamente a la hoja publicada
de seguimiento. Líquidos, usos de códigos, demanda histórica y Proyección conservan
sus ámbitos base; el próximo MP y el paquete operativo no cambian. Las consultas
fijadas requieren Actualizar datos después del recálculo.

## Historial y cambios

Análisis prepara todas las salidas netas del alcance publicado, manteniendo el
corte y los padrones reconocidos. Se concilian anulaciones antes de agrupar y
atribuir por sede. Un movimiento se conserva una sola vez, aunque el código tenga
clasificaciones ambiguas; en ese caso se deja sin componente. Los códigos sin
clasificación aparecen como «Sin clasificar» y no forman casos de repetición de
un supuesto componente desconocido compartido.

El reconocimiento de cambios utiliza todos los códigos realmente clasificados,
sin filtrar por seguimiento ni uso actual. Ficha aplica después el alcance de
componentes seguidos. Se mantienen mínimos, conciliación, expansión de grupos,
ambigüedades y reglas de mantenimiento. Líquidos utiliza el mismo historial
clasificado para sus componentes controlados sin cambiar ventanas ni umbrales.

Proyección conserva código `.N`, estado de uso vigente y compatibilidad confirmada.
Un No en `Activo en Ficha` no constituye una baja del código; la baja explícita
de su estado de uso sí conserva su efecto en esa selección.

## Publicación y compatibilidad

Versiones: `analysis-general-v4-all-net-outputs`, `component-progress-v7-tracking`,
`vehicle-sheet-v5-explicit-tracking` y adaptador `component-tracking-v2-explicit`.
La primera corrección publicó `vehicle-sheet-v4-tracking`/`component-tracking-v1`;
esas publicaciones conservan sus documentos. Las firmas de fase
incluyen el código de reglas. Se solicita un recálculo por la cola existente y
se publica atómicamente. Las consultas fijadas a publicaciones anteriores conservan
sus resultados hasta Actualizar datos. La consulta de todas las salidas no requirió
migración; el editor añade la columna 0041 sin cambiar los Excel.

Pruebas y comprobación real: [informe de entrega](../reviews/all-net-outputs-tracking-2026-11-17.md).
Control editable: [informe de configuración](../reviews/component-tracking-control-2026-11-17.md).
