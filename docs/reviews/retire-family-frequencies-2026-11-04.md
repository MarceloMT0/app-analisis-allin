# Retiro de excepciones de frecuencia por familia — 2026-11-04

Solicitud: retirar todas las excepciones antiguas por familia que aparecían en
Frecuencias y generaban avisos de configuración. Decisión vigente: DEC-076.
Trabajo limitado a esta copia, API/web 8002 y PostgreSQL 5434/allin_analisis.

## Cambio aplicado

Se retiraron 16.017 combinaciones familia/código de 139 configuraciones de componente:
14.631 contenían un valor pendiente y 1.386 una frecuencia positiva. El inventario
revisó 964 configuraciones. No había reglas técnicas con condición de familia ni
políticas independientes activas con ese tipo de excepción. En 66 configuraciones
afectadas no había frecuencia general: se conserva esa ausencia y los otros niveles,
sin promover valores retirados ni inventar frecuencias. El respaldo del plan continúa
bajo su contrato anterior.

El núcleo ignora `family_frequencies`, incluidos JSON antiguos. Se retiraron su editor,
su destino `frequencyFamily` y la acción de escritura `family_frequency` (422). Las
excepciones técnicas nuevas no admiten condición `family`. Los ajustes generales,
de variante y de código, consumo, compatibilidad, palabras clave y descartes se
conservan. La adaptación histórica aborta si necesitara recrear esa capa.

## Recuperación y auditoría

Herramienta revisada: `scripts/retire_family_frequency_exceptions.py`. Su modo de
revisión se ejecutó primero y confirmó el alcance sin guardar. La aplicación se hizo
con API/worker detenidos mediante los scripts propios; PostgreSQL siguió encendido.
La herramienta exige destino local exacto y respaldo en `data/local`, usa creación
exclusiva del archivo, compara la instantánea antes de escribir y bloquea las filas.
Vacía solo esa capa, incrementa versiones, audita y encola los cálculos en una
transacción. Una repetición sin excepciones no escribe ni encola de nuevo.

Respaldo privado de todos los campos de las configuraciones afectadas:
`data/local/retire-family-frequencies-20261104/applied/family-frequency-exceptions.before.json`.
SHA-256: `d81051e4187b1545a31922035bb3b3a5761ac68ac6d0602085997b86c990241f`.
Archivo, revisión previa, inventario, logs y capturas están excluidos de Git.

Verificación independiente tras guardar: cero excepciones en las 964 configuraciones,
139 incrementos de versión y 139 auditorías `workspace_family_frequencies_retired`.
Los campos ajenos a ese retiro coinciden exactamente con el respaldo. No se borran
las auditorías anteriores ni las publicaciones históricas. Se conservaron los cambios
previos del árbol de trabajo y no se crearon commits ni referencias Git nuevos.

Recálculos solicitados:

- Preventivos: `c730faed-d7dc-4103-ae36-3a4874c56fef`.
- Compatibilidad: `ae4fbf5d-e630-4df5-b0ac-537981ebb716`.
- Alertas, por la cola existente: `5e858661-31ae-452d-9c89-f1446645f4bf`.

Estado final: todos los trabajos completados sin error, incluida la actualización de
Alertas posterior a Compatibilidad (`6258885f-5d6d-4da5-80ee-6f70c63802d4`). Las tres
publicaciones muestran `updated` y no hay trabajo activo. Publicaciones nuevas:
Preventivos `d9b036ec-db7a-4839-a404-6ace1c593bb9`, Compatibilidad
`d7a0d8eb-934d-45f6-8269-18f5e51ce776` y Alertas
`6094e141-6d71-4505-badb-9b48a7ae19ab`.

## Comprobaciones

- Reglas/API específicas: 30 casos aprobados; retiro, rechazo de familia técnica y
  publicación de reglas: 5 aprobados. El retiro comprueba conservación de campos,
  auditoría, colas, repetición y rechazo de una instantánea obsoleta.
- Suite general Python: 478 aprobados y un fallo del nuevo fixture de retiro, que
  esperaba Alertas sin activarlas. Se corrigió el fixture para activar ese módulo;
  los 5 casos específicos posteriores pasaron. Ese primer proceso había cargado
  el fixture anterior antes de corregirlo. `pytest --lf` volvió a ejecutar ese caso:
  1 aprobado. No quedaron fallos funcionales pendientes.
- Web: 79 casos de Componentes y compatibilidad aprobados. Se repitió el caso de
  excepción técnica incorporando Familia al catálogo simulado: sigue ausente de las
  opciones del editor y guarda las demás características correctamente.
- Build, formato, Ruff y `git diff --check` aprobados. Alembic sin operaciones nuevas;
  esquema `0039_alert_query_indexes`, sin migración.
- Navegador real en 8002: el ejemplo que motivó el cambio hereda la general de
  60.000 km y ya no tiene aviso de frecuencia. Enlaces antiguos se limpian y no abren
  el editor retirado. Escritorio y móvil verificados visualmente, sin desbordamiento,
  errores JavaScript ni escrituras de prueba. Con observaciones pasa de 79 a 48 códigos;
  conserva advertencias vigentes de otros tipos y sigue separado de Por clasificar.

La nueva publicación contiene 309 vehículos. El componente del ejemplo aparece en
308 fichas y todas resuelven 60.000 km. Se comprobó también su lector HTTP de Ficha.
Antes de publicar, las huellas de otras 34 tablas operativas coincidían con la revisión
anterior: solo diferían workspace, auditoría, revisiones de dominio y cola/disparadores.
La comparación privada conserva los nombres y resultados; los campos ajenos al retiro
dentro del workspace también coinciden con el respaldo.

La app permanece encendida con sus scripts propios y el build vigente. No se modificaron
legacy/XLSM, fuentes, planes ni oficina, la otra instalación o repositorios remotos.
Evidencia privada: `data/local/retire-family-frequencies-20261104/`.
