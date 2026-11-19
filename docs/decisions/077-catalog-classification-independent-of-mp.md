# DEC-077: Clasificación del catálogo independiente de las actividades de MP

Fecha: 2026-11-04. Estado: aprobada por solicitud del usuario; implementación local.

La clasificación de códigos por componente y sistema no se compara con los textos,
nombres de actividad o tipos de MP del plan. Se retira la heurística de coincidencia
de palabras y el aviso `activity_mismatch`. Esas diferencias no crean Pendiente,
observaciones ni contadores de revisión, tanto en la navegación actual como en la
anterior. Las futuras vistas no deben volver a introducir esa comparación.

La autoridad de clasificación sigue siendo la asignación operativa y el maestro.
Los conflictos reales entre clasificaciones del maestro, asociaciones técnicas y
la configuración operativa conservan sus comprobaciones. No se reclasifica ni se
corrige ningún código para quitar el aviso. Los datos y referencias importados
permanecen disponibles bajo los contratos de consulta existentes.

La decisión reduce el protagonismo de los MP en la revisión del catálogo. Cambiar
programación, secuencias, frecuencias de respaldo o ejecución de mantenimiento
requiere definir su cambio concreto; esta entrega retira la comparación de
clasificación con el plan sin reescribir esos cálculos ni resultados históricos.

La regla se elimina en `allin_core.component_management`; API, lectores de
persistencia y worker comparten ese núcleo. Los contratos HTTP y TypeScript dejan
de emitir el tipo de observación retirado. Los enlaces antiguos de revisión
consultan el estado actual y muestran que ese aviso ya no está vigente.
No se introduce una migración ni una limpieza de datos privados: el aviso se
calculaba al leer. Reiniciar la API renueva las cachés locales y aplica los nuevos
estados y contadores, conservando búsqueda y paginación.

Aplicación y comprobaciones: [informe local](../reviews/catalog-ignore-mp-2026-11-04.md).
