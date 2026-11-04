# DEC-069: mínimo de cambio editable por código ERP

Fecha: 2026-10-23. Estado: implementada.

DEC-070 amplía posteriormente la edición con herencia de componente y variante, manteniendo
las correcciones por código y la evidencia histórica descritas aquí.

## Decisión

Componentes → Consumo incorpora «Cantidad mínima para reconocer un cambio», con
consulta y edición en el mismo lugar por código ERP exacto. Es independiente de las
alertas de salidas repetidas, su ventana, cupo y margen; no tiene herencia por familia,
variante o componente. No se infieren equivalencias entre códigos.

El valor importado procede de Maestro → Cantidad Minima Cambio. Se conserva la regla
existente: vacío/cero usa 1. Una corrección activa por código prevalece sobre futuros
Excel; «Usar dato de Excel» la desactiva, conserva su versión/auditoría y usa el Maestro
del lote actual. Valores importados contradictorios quedan visibles para revisión.

La cantidad se compara con la salida agrupada según las reglas ERP actuales. La unidad
visible procede de movimientos publicados o, en su ausencia, del plan. No se convierten
unidades ni se reemplaza la unidad del movimiento con la del control de consumo.
Cantidades operativas deben ser positivas, finitas, de hasta 1.000.000 y seis decimales.

## Persistencia y publicación

0028 agrega operation_component_minimum_quantities: identidad por código, cantidad decimal,
actividad, versión, actor, fecha y motivo. No se modifica ninguna fila importada. Las
escrituras validan lote, componente/sistema y versión (HTTP 409); se auditan e incrementan
una revisión específica dentro de la misma transacción.

El núcleo aplica los mínimos a una copia efectiva de Maestro después de clasificaciones.
El worker captura las correcciones en su instantánea y las incluye mediante Maestro en
las firmas de eventos/fases consumidoras. Guardar/restaurar encola solo el cálculo
preventivo: no altera compatibilidad, frecuencias ni planes. Las publicaciones anteriores
permanecen inmutables; Ficha cambia únicamente cuando el worker termina y publica.

Las estadísticas de salida de líquidos que omiten el umbral de cambio siguen incluyéndolas.
Una salida inferior al mínimo puede seguir siendo consumo; no se convierte en evidencia
de cambio completo. No se modifican automáticamente los mínimos vigentes al entregar la UI.

## Verificación

Ampliación del 24/10: Ficha presenta «Sin cambio registrado» y muestra las salidas netas
rechazadas por cantidad en un apartado paginado del detalle. El identificador histórico
de estado sigue siendo `Sin registro`. La evidencia se captura en el mismo evaluador y
se publica con el cálculo; no se aplican mínimos actuales a publicaciones anteriores.
No cambia qué salida cuenta como cambio. Ver el contrato de Ficha y la nueva lectura API.

Pruebas de núcleo, API y worker cubren umbral, restauración, importación posterior,
concurrencia, auditoría e inmutabilidad de resultados anteriores. Playwright cubre edición,
unidad visible, restauración, móvil y borrador retenido ante 409 sin reintentar escrituras.

Validación local: 273 pruebas Python, 69 web con cuatro workers, Ruff, formato, build,
migración 0028 y Alembic check. Smoke real de HIDROLINA en escritorio/390 px: nueve
códigos, edición/cancelación y unidad GLN visibles, sin escrituras operativas. Evidencia
privada excluida de Git en data/local/minimum-change-20261023. Mínimos vigentes intactos.

Ampliación del 24/10 validada con 276 pruebas Python y 71 web, Ruff, build, formato y
Alembic check sin cambios de esquema. Smoke real de Ficha en 1440/390 px: HIDROLINA
del padrón 2001 muestra 16 grupos netos bajo el mínimo, con paginación y sin errores
de navegador. Última salida: 03/10/2026, OT 186877, 1 GLN frente a 2 GLN de mínimo.
No se editaron mínimos, fuentes ni publicaciones anteriores. El nuevo cálculo usa corte
24/10 frente al 22/10 anterior: Análisis, intervalos y casos repetidos coinciden; estado,
resúmenes históricos y Proyección coinciden excluyendo sus fechas derivadas del corte.
La evidencia privada queda en data/local/ficha-small-outputs-20261024.
