# Repeticiones en Datos

Fecha: 2026-11-10. Corte parcial de etapa 6. Copia exclusiva web/API 8002,
PostgreSQL 5434, `allin_analisis`, Compose `appallin-analisis`.

## Entrega

`/app/datos/salidas/repeticiones` muestra una tabla por prioridad con componente,
bus, motivo, severidad y resultado. Páginas de 25 casos. Búsqueda DEC-075, fechas,
componente, padrón y tipo; Más filtros contiene familia, prioridad y orden. Sin
filtros ocultos, indicadores calculados desde la página ni otra bandeja de atención.

La fila completa abre el Modal compartido. Componente y padrón/sistema identifican
el detalle, seguido de motivo/severidad, recorrido o cantidad y referencias publicadas.
La evidencia presenta fecha, OT, descripción principal, código debajo, cantidad,
kilometraje y condición. Se muestran todos los eventos en páginas internas de diez.
No se convierte una salida en una instalación ni se reinterpretan cantidades nulas.
La ventana kilométrica de líquidos no se presenta como consumo del día del caso.

Referencia extensa (ventana, cupo, tolerancia, mediana/muestra, códigos) plegada;
problemas de datos visibles por separado. Enlaces a Flota/Catálogo con regreso seguro.
X, Escape/fondo, foco de fila, recarga, Atrás/Adelante y páginas independientes.

## Lecturas y límites

Panel ampliado de forma aditiva con `calculation_id`, `query`, `sort` e
`include_events`. La vista nueva pide orden `priority` y `include_events=false`,
sin cargar evidencia por cada fila cerrada. El nuevo detalle GET por ID exige una
publicación preventiva válida y carga sus eventos al abrir.

`repeatedCalculation` fija lista, detalle y cobertura. Producto reutilizado mediante
`product_run_id(..., "repeated")`, con origen explícito. Caché por la publicación
solicitada, también para versiones antiguas; no reemplaza un UUID inválido por la
última. Actualizar datos es explícito, conserva filtros y limpia páginas/detalles.

Secuencia de severidades compartida en núcleo: critical, high, medium, review,
desconocidas al final. La API solo ordena el valor publicado antes de paginar; no
calcula severidades ni cambia detección. Desempate fecha/ID descendentes. La variante
clásica conserva 30 filas, orden por fecha y eventos incluidos por defecto.

No cambia `repeated-outputs-v4`, umbrales, conciliación, reglas de condición, políticas,
productos, identidades de Alertas ni sus acciones. Sin dependencias, esquema o migración
nuevos. Datos reales únicamente de lectura; operaciones de pruebas interceptadas o
bases aisladas. No hubo commits, etiquetas, ramas, remotos, cambios de oficina o XLSM.

## Comprobaciones

Línea base: prueba pertinente de API existente y cinco recorridos de Análisis aprobados.
No se detectaron fallos previos en esa selección.

- **46 API/núcleo aprobadas**: `test_repeated_outputs_view.py`,
  `test_repeated_outputs.py`, `test_preventivos.py`, `test_analysis_outputs.py` y
  `test_performance_queries.py`. Incluye A/B, caché de versión fijada, producto reutilizado
  desde otro lote, paginación completa, prioridad/fechas/comodines/filtros antes de
  página, cero/nulo, errores y lectores sin escrituras ni acceso a fuentes importadas.
- **5 recorridos nuevos de navegador aprobados**: prioridad, más de 25 casos,
  evidencia de más de diez salidas, páginas independientes, filtros/fechas/orden,
  limpieza, errores/reintentos, cero/nulo, recarga, foco, fondo/Escape, actualización
  explícita, cobertura, regreso, móvil y variante clásica. Todas las escrituras abortadas.
- Regresión: 18 recorridos de Salidas ERP, Análisis, filtros y cobertura aprobados
  dentro del conjunto ampliado. Los cinco recorridos nuevos completos se ejecutaron
  tras el ajuste final. Adaptadores clásicos: una prueba adicional aprobada.
  Total de cobertura de navegador pertinente: **24 recorridos distintos aprobados**.
- `npm run build`, `npm run format:check`, `uv run ruff check .` y
  `uv run alembic check` correctos; sin operaciones nuevas de migración.
- Verificación real GET/HEAD-only: **48 972 casos**, igual total y desglose por tipo
  que el lector anterior. Evidencia de lista vacía y detalle coherente con publicación;
  el producto proviene de una ejecución anterior correctamente reutilizada. Búsqueda
  `*aceite*total*`: 7 342 casos. Líquidos: 28 061 casos, con cantidad/límite y referencia
  publicados. Regreso desde Catálogo y Flota mantiene caso y consulta.
- Revisión a 1440, 1024, 390 y 320 px sin desbordamiento horizontal de página.
  Ventanas desplazables, cierre alcanzable, márgenes interiores y tablas con scroll
  interno. Capturas privadas en `data/local/reports/repeated-outputs-2026-11-10/`.

Las primeras pruebas nuevas corrigieron su adaptador de búsqueda y el encadenamiento
de interceptores para respetar la sesión simulada. La prueba clásica activa primero
Navegación anterior: con navegación nueva los enlaces antiguos se adaptan por contrato.
Fallos corregidos y comprobaciones finales aprobadas; sin regresión pendiente detectada.

## Pendiente

Kilometraje, Importaciones y el cierre transversal de Datos siguen abiertos. Esta
entrega no añade nuevas reglas de repetición, acciones de atención ni consultas de
la otra instalación. La copia local queda encendida para revisión visual.
