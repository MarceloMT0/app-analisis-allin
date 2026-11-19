# Salidas ERP: opción 1

Fecha: 2026-11-10. Corte parcial de etapa 6. Copia exclusiva 8002/5434,
`allin_analisis`, Compose `appallin-analisis`.

## Resultado

Datos → Salidas ERP abre `/app/datos/salidas?view=movimientos`. Tabla a ancho completo,
descripción principal, fecha/OT, padrón y cantidad/unidad; páginas de 25. Filtros con
`*`, fechas inclusivas y componente/padrón múltiples; familia/sistema/orden bajo Más
filtros. La fila completa abre un detalle con descripción, código secundario,
componente/sistema, contexto del bus y kilometraje disponible.

X, Escape o clic fuera cierran y restauran el foco. Consulta, filtros, página y salida
persisten al recargar, navegar Atrás/Adelante o regresar desde Flota/Catálogo. El regreso
solo acepta rutas internas de Salidas ERP. Una sola entrada lateral reúne Movimientos,
Resumen y Por componente; estos dos conservan su presentación y contrato anteriores.

## Alcance y contratos

Se agregan GET `/analisis/movimientos` y `/analisis/movimientos/{identity}` sobre el
producto `analysis` ya calculado. El alcance es **salidas netas clasificadas**, visible
en la interfaz. No incluye filas importadas sin clasificación, no vuelve a conciliar
anulaciones y no afirma instalaciones físicas.

`outputsCalculation` fija el cálculo preventivo válido. El detalle y la cobertura usan
el mismo cálculo. La referencia al producto permite reutilización entre ejecuciones
y lotes; `source_calculation_id` conserva su origen. Un UUID inválido/inexistente/no
publicado/de otro tipo no cae en la versión más reciente. Actualizar datos adopta
explícitamente otra publicación y reinicia página/detalle conservando filtros.

Resumen y Por componente conservan sus consultas independientes de última publicación;
no se etiquetan como resúmenes del cálculo histórico fijado en Movimientos. Los lectores
clásicos no cambian. No se agregan dependencias, esquema, migraciones ni reglas del núcleo.

## Comprobaciones

- API/núcleo: **68 aprobadas** en `test_analysis_outputs.py`, `test_preventivos.py`,
  `test_publication_coverage.py` y `test_text_search.py`. Selección de Preventivos,
  cobertura, búsqueda y los tres nuevos recorridos
  de movimientos. Publicaciones A/B, fuente reutilizada desde otro lote, más de 25 filas,
  filtros antes de paginar, opciones globales, orden estable, fechas, comodines, cero/nulo,
  error de publicación, vacío y ausencia de escrituras o lecturas de fuentes importadas.
- Navegador nuevo y cobertura: 7 recorridos aprobados. Paginación completa, filtros,
  detalle diferido, recarga, Escape/fondo, foco, error/reintento, versión fija/actualización,
  consultas locales independientes y regreso seguro.
- Regresión de Análisis, filtros y piloto: 25 recorridos aprobados.
- `npm run build`, `npm run format:check`, `uv run ruff check .` y
  `uv run alembic check` correctos, sin operaciones nuevas de migración.
- Revisión real GET/HEAD-only: lista y resumen original coinciden en 118 366 movimientos
  y cálculo; segunda página 26–50, detalle idéntico al registro de lista. El producto de
  Análisis se reutiliza desde una ejecución anterior y conserva su origen. Búsqueda
  `*aceite*total*` devuelve 6 716 movimientos. Regreso desde Catálogo y Flota conserva la
  URL, la segunda página y la salida abierta. No se guardó ninguna operación real.
- Revisado a 1440, 1024, 390 y 320 px, sin desbordamiento horizontal de página. Ventana
  con márgenes interiores, cierre alcanzable y desplazamiento propio; tabla desplazable
  dentro de su panel. Capturas en `data/local/reports/data-outputs-2026-11-10/`, ignorado.

La prueba inicial de regreso enviaba una URL absoluta; se corrigió a la ruta interna que
genera la aplicación, conservando el rechazo de destinos externos. La revisión visual
detectó y corrigió falta de margen interior en el detalle. Sin fallos pendientes en las
comprobaciones pertinentes. Un 404 del favicon ya existente no afecta los lectores.

## Pendiente

Ajuste visual posterior solicitado: el detalle adopta la jerarquía de evidencias de
Flota. Componente en cabecera, padrón/sistema debajo, cantidad destacada junto a fecha/OT,
sección Producto registrado con descripción y código secundario, familia/km al pie.
Conserva el lector, publicación fija, regreso y cierre existentes. Cinco pruebas de
Salidas ERP, build y formato aprobados; revisión real de solo lectura a 1440, 1024,
390 y 320 px, sin desbordamiento. Capturas `detail-refined.png` y
`mobile-detail-refined.png` en la misma carpeta privada. Solo presentación web;
sin cambios de API, datos o esquema, por lo que no requiere migración.

El cierre integral de etapa 6, Importaciones, Kilometraje y la reorganización de
Repeticiones requieren otros cortes. No se añaden stock, investigación por OT de la
otra instalación ni escritura ERP. Cambios previos conservados; sin commits, etiquetas,
ramas, remotos, cambios de oficina o escritura legacy/XLSM. La copia queda encendida.
