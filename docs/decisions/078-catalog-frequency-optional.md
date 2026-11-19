# DEC-078: Frecuencia opcional en Catálogo sin exigencia por MP

Fecha: 2026-11-04. Estado: aprobada por solicitud del usuario; implementación local.

Pertenecer a un MP o actividad de cambio no obliga a definir una frecuencia en
Catálogo. Las ausencias o contradicciones de frecuencia del plan importado no
crean por sí solas Pendiente ni observaciones de configuración vigente. Esto
completa la separación iniciada en DEC-077 sin cambiar la programación de MP.

Cuando no se conoce ningún valor válido, la frecuencia del catálogo conserva
`null` y su estado es `undefined`. La interfaz muestra «Sin frecuencia definida»
en listas, resúmenes de configuración y el editor de frecuencias del componente.
El estado de clasificación se resuelve por los demás avisos reales. No se asigna
una frecuencia ficticia ni se pide guardar para eliminar el aviso.

Las frecuencias conocidas conservan la precedencia y el respaldo existente. La
revisión de una regla de frecuencia configurada explícitamente para ese código
(general, variante, código, excepciones técnicas o control independiente) conserva
sus avisos de datos faltantes, conflictos o cobertura incompleta. Una regla técnica
se evalúa por su configuración aun cuando no exista pertenencia a un MP. Reglas de
compatibilidad solas no convierten una ausencia de frecuencia en un error.

La lógica reside en `allin_core.component_configuration`, compartida por los
lectores de listas, grupos, detalle y revisión. Los filtros y contadores se aplican
al estado actualizado antes de paginar. Los valores parciales conservan sus rangos
y metadatos; si no hay una frecuencia única, el texto distingue la ausencia del
estado de revisión que corresponda a una regla explícita.

Es una decisión de revisión y presentación de Catálogo: no reescribe importaciones,
frecuencias guardadas, planes, secuencias, cálculo de MP ni publicaciones históricas.
No introduce persistencia, campos nuevos ni migración. Se renuevan las cachés de
la API al reiniciar; no hace falta encolar un recálculo para retirar el aviso.

Ver [comprobaciones locales](../reviews/catalog-optional-frequency-2026-11-04.md).
