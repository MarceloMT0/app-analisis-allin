# DEC-081: Programación unificada y selección por historial compatible

Fecha: 2026-11-09. Estado: aprobada al implementar la consolidación de Programación.

Mantenimiento ofrece una sola consulta de **Programación**, con pestañas Buses y
Demanda de repuestos. La antigua ruta de Previsión y demanda se conserva como
adaptador hacia la pestaña correspondiente. Buses y Demanda mantienen consultas y
páginas separadas y comparten el identificador de la publicación preventiva.

Para cada necesidad del siguiente MP, el cálculo elige el movimiento ERP nuevo
(`.N`) elegible más reciente del mismo componente y sistema exactos. Primero busca
en el padrón destinatario y después en toda la flota. En ambos casos el código debe
estar activo, tener clasificación efectiva inequívoca y ser compatible confirmado
con el perfil técnico del padrón destinatario, mediante el evaluador compartido.
Se omiten movimientos posteriores al corte, netos no positivos, anulados,
reclasificados/inactivos e incompatibles. Una salida `.R` no se transforma ni se
usa como sustituto: se busca otra salida `.N`. Si no hay candidato, la necesidad
queda sin resolver y no se suplanta por el código original del plan.

La cantidad procede de la fila del plan. Se aceptan unidades idénticas, alias
inequívocos de conteo y litros/galón estadounidense con el factor establecido.
No se infieren envases por descripción. Una unidad no verificable deja la necesidad
fuera de la demanda utilizable, conservando código y causa para resolver. Los costos
se calculan solo con precio y unidad coherentes y se presentan como costo conocido;
no son presupuesto total. La evidencia de una salida seleccionada no confirma una
instalación ni altera el paquete para registrar el MP.

La proyección usa entradas congeladas del cálculo y aumenta su versión a
`preventive-projection-v2`. Cambios efectivos de compatibilidad, variantes o perfil
técnico también encolan un `preventive_status` para que la selección no quede obsoleta.
La consulta no consulta publicaciones técnicas "más recientes" durante una lectura.
Se reutilizan JSONB y lectores publicados existentes; no se añade migración.

La proyección fija conserva horizonte de 90 días; Programación ofrece filtros de
30/60/90 días y Demanda vuelve a agrupar desde sus necesidades. La lista Buses añade
fecha estimada y mantiene accesibles los casos sin estimación. La selección de MP,
frecuencias, planes y registro operativo no cambia.
