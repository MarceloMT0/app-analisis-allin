# Proyección preventiva

## Publicación y selección de producto

La proyección preventiva conserva el horizonte de 90 días y calcula únicamente el
siguiente MP por padrón. `preventive-projection-v2` selecciona el código nuevo más
reciente por componente y sistema exactos entre los movimientos ERP netos anteriores
al corte. Requiere código activo, clasificación inequívoca y compatibilidad confirmada
con el padrón destinatario. Busca primero en sus salidas y, si no hay candidato,
revisa las salidas de la flota con el mismo control de compatibilidad contra el
destinatario. No transforma códigos reparados `.R` ni usa automáticamente el código
del plan como reemplazo.

La cantidad viene de la fila del plan. Solo se convierten unidades verificables:
alias inequívocos de conteo y litros/galón estadounidense. Una unidad sin conversión
segura queda por resolver. La falta de precio o una base incompatible deja el costo
desconocido/parcial. Cada necesidad conserva código original, selección, origen,
salida de referencia, unidades y problemas para explicar la demanda. La selección es
una referencia de planificación; no confirma instalación ni altera el paquete de
ejecución.

## Fecha de corte

El worker elige la última fecha común que tenga al menos 20 registros de Salidas y
20 de Kilometraje. El corte configurado en `FECHA_CORTE` actúa como límite superior:
si indica una fecha anterior, se respeta. Si no existe una fecha común con ese mínimo,
el cálculo falla sin sustituir ni publicar resultados incompletos. Así el corte no
avanza más allá de la cobertura real de las fuentes. En el lote vigente, la fecha es
el 28 oct. 2026: 263 registros de Salidas y 309 lecturas de Kilometraje asociadas a
padrones de la flota.

Los resultados y entradas congeladas pertenecen a la publicación preventiva; las
lecturas no combinan versiones. Cambios efectivos en historial, Catálogo, actividad,
compatibilidad, perfiles técnicos, cantidades, Maestro o precios afectan la firma de
proyección. No hay migración: los datos se guardan en las estructuras JSONB existentes.

La pantalla canónica se encuentra en `/app/mantenimiento/programacion`, pestaña
Demanda de repuestos. Sus periodos de 30/60/90 días se aplican a las necesidades
antes de agrupar. Ver [DEC-081](../decisions/081-projection-compatible-history.md)
y el [contrato API](../reference/api.md#proyeccion).
## Demanda histórica adicional

Implementación de 2026-11-12; [DEC-085](../decisions/085-historical-additional-demand.md).
Complementa la proyección del siguiente MP sin cambiar sus frecuencias, fechas,
paquetes operativos ni formularios. El producto preventivo existente se conserva.

`allin_core.historical_demand.build_historical_demand` consume las mismas entradas
congeladas del worker y devuelve respaldo por cohorte, exposición por bus,
necesidades por horizonte, exclusiones y eventos netos de la ventana efectiva.
Usa cinco eventos/tres buses en 12 meses o amplía a 24; incluye unidades nuevas y
reparadas y km de buses aplicables sin eventos. Toda preparación usa `.N` compatible.
La necesidad adicional descuenta solo el MP del mismo bus/componente/sistema/unidad.
Si falta tasa o recorrido, la cantidad adicional es nula, con motivo; no borra el MP.

Publicación: `historical-demand-ready`, `historical-demand-row` y
`historical-demand-event` en `PublishedQueryData`. La fase `historical_demand`
comparte transacción de publicación y resuelve reutilización independiente.
No se recalculan reglas ni se consulta configuración actual durante lecturas HTTP.

Las 24 tarjetas de las categorías Demanda y Respaldo histórico usan
`GET /analisis/panel/elemento?card=...&calculation_id=...`. `evidence=true` ofrece
eventos de respaldo en páginas de 25; solo se admite para este dominio. Conserva
validación de publicación, búsqueda `*`, sistema vacío exacto y filtros previos a
agrupación/paginación. Familia/padrón limitan destinos, sin recalcular tasas con
solo esos buses. La evidencia familiar usa la ventana efectiva, no el período
global ni el origen de selección del producto. El contexto explicita 12/24 meses.

Horizontes 30/60/90; cantidades por código y unidad y costo conocido parcial.
«Preparar» redondea conteo solo al final de agrupar el subconjunto consultado.
El indicador de demanda histórica cuenta necesidades bus/componente con adicional
positivo; no suma piezas y líquidos. Las unidades previstas se consultan en la
tabla por producto/unidad, separadas del conteo de eventos.
Tasa y mediana por evento solicitan familia/componente/unidad exactos para evitar
mezclar poblaciones. El respaldo insuficiente queda visible como tal.
En las tarjetas de respaldo, «Unidad del respaldo» filtra la unidad histórica
normalizada (por ejemplo L); en productos y cantidades previstas, «Unidad» filtra
la unidad del producto seleccionado (por ejemplo GLN). Ambas se muestran explícitas
en trazabilidad y no se intercambian como filtros exactos.
