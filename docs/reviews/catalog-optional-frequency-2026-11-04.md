# Frecuencia opcional en Catálogo — 2026-11-04

El usuario pidió quitar la exigencia de frecuencia derivada de pertenecer a un MP
y mostrar «Sin frecuencia definida» cuando no exista un valor. DEC-078 registra
la regla y su continuidad en futuras vistas.

## Resultado

El núcleo deja de deducir que la frecuencia es obligatoria a partir de las actividades
de cambio del plan. Las ausencias y contradicciones de ese respaldo no crean por sí
solas observaciones de configuración actual. Se conserva la resolución de valores
conocidos. Las reglas de frecuencia realmente configuradas para el código mantienen
su revisión técnica y de cobertura, incluso fuera de un MP.

Sin ningún valor positivo conocido, el catálogo conserva `frequency_km=null` y
`frequency_state=undefined`. Las listas y el detalle de Frecuencias muestran
«Sin frecuencia definida». Clasificación, filtros, contadores y paginación comparten
el estado del núcleo. No se asigna ningún valor para retirar el aviso.

En la comprobación se detectó una lectura bloqueada de configuración para componentes
sin sistema: la consulta estaba deshabilitada por el texto vacío y dejaba Frecuencias
cargando. Se habilita la lectura de esa identidad exacta cuando el grupo carece de
sistemas; los grupos ambiguos y los controles de edición conservan sus validaciones.
La regresión comprueba que puede leerse el valor ausente sin habilitar escrituras.

## Verificación

- 60 pruebas Python aprobadas: configuración actual, API de catálogo, reglas técnicas
  de frecuencia y compatibilidad. Incluyen plan sin frecuencia con/sin flota,
  contradicciones del respaldo, compatibilidad sin control de frecuencia, valores
  conocidos, cobertura incompleta de una regla explícita fuera de MP, datos técnicos
  faltantes, filtros previos a paginación y lecturas sin escrituras.
- 68 pruebas web aprobadas. Incluyen ambos menús, etiqueta neutral con estado Correcto,
  conservación del aviso de una regla técnica incompleta, grupos ambiguos, lectura
  del componente sin sistema y ausencia de escrituras.
- Build, formato, Ruff y `git diff --check` aprobados.
- Alembic sin diferencias: `0039_alert_query_indexes`, sin migración.
- API y navegador reales en 8002: el ejemplo queda Correcto, conserva frecuencia null,
  asignaciones y referencias del plan. Código y componente muestran la etiqueta exacta,
  también tras recargar; escritorio y móvil comprobados visualmente. Sin errores
  JavaScript ni escrituras en la comprobación final. El favicon devuelve el 404 ajeno
  a este cambio observado en verificaciones anteriores.
- Con observaciones pasa de 10 a 0 códigos en esta copia. Las pruebas conservan los
  avisos reales de reglas técnicas explícitas; no se vacía la cola desde React.
- Huellas de 39 tablas operativas y secuencias idénticas antes/después. No cambian
  frecuencias guardadas, clasificaciones, datos importados, planes ni publicaciones.
  No se encolan recálculos: esta revisión se resuelve al leer. La API se reinició con
  el núcleo nuevo y la app queda encendida con el build y la preparación vigentes.

Documentados AGENTS.md, requisitos, módulo, API, traspaso, decisión y seguimiento del
plan. Las etapas restantes conservan su estado. Sin cambios en legacy/XLSM, oficina,
la otra instalación ni remotos; solo 8002 y PostgreSQL 5434/allin_analisis. Se conservó
el trabajo previo y no se crearon commits ni referencias nuevas.

Evidencia privada ignorada: `data/local/catalog-optional-frequency-20261104/`.
