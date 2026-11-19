# Ampliación del catálogo del Panel de análisis

Entrega inicial 2026-11-11; actualización de demanda histórica 2026-11-12
([DEC-085](../decisions/085-historical-additional-demand.md)). Ruta: `/app/datos/panel`.

Se conserva la rejilla, el estilo, las seis tarjetas iniciales, los 24 identificadores
anteriores y `allin.analysis.layout.v1`. Se añaden 366 variantes declaradas en un
catálogo compartido de contratos. Resultado: **390 opciones en 16 categorías**,
con clasificación plegable por tipo de visualización. No implica 390 conjuntos
independientes de datos ni 390 consultas iniciales.

**355 opciones disponen de lectores sobre datos publicados** (331 nuevas y las 24
anteriores). **35 opciones requieren productos aún no migrados**. Se identifican
como «Requiere datos no publicados» en la paleta y explican la ausencia al añadirlas.
No se muestran ceros inventados. Por tanto, no se declara completada la migración
de todos los indicadores de los libros Excel.

## Alcance y límites

- Historial: salidas netas clasificadas, costos conocidos, recurrencia ERP e
  intervalos reconocidos. Nuevos y reparados se separan en comparaciones de vida.
- Corte: piezas, flota, próximo MP, paquete e incidencias publicados.
- Horizonte: necesidades del siguiente MP a 30/60/90 días, con cantidades por
  producto/unidad, origen de selección y costo conocido parcial.
- Registros: checklist e intervenciones de la instantánea de operaciones del
  cálculo. No se usan las operaciones actuales para modificar un corte anterior.
- Cruces: identidades exactas; las coincidencias no se rotulan como causalidad.
- Sección 17 del documento: reutiliza esas tarjetas; «Usar resumen ejecutivo»
  propone una distribución compacta en el borrador, sin sobrescribir preferencias.
- Sección 18: controles compartidos, contexto, consulta de datos y CSV de la página
  visible; no se multiplican como tarjetas independientes.

No disponibles: ciclo de engrase (15), overhaul con ingreso/retorno (9), verificación de entregas/física (3), producto
congelado de calidad/clasificación (5), origen/suficiencia de referencia histórica
(1), comparación maestro/plan/referencia (1) y detector de cantidad atípica (1).
Su implementación requiere migrar y publicar esos hechos/contratos; las salidas
de grasa, el checklist y las intervenciones de componente no los sustituyen.

## Contratos y procesamiento

`GET /analisis/panel/elemento` exige `calculation_id` y `card`. Fija el lote y sigue
`product_run_id` para Análisis, Histórico, Repeticiones y Proyección. Admite flota,
fechas inclusivas, identidad componente/sistema exacta (incluido sistema vacío),
condición y filtros locales según dominio, búsqueda DEC-075, producto/OT, tipo MP,
unidad, selección de caso, Top N y página.

Respuestas: disponibilidad/motivo, valor/unidad, observaciones, cobertura de precio,
filas acotadas y advertencias. Tablas y cronologías: 25 filas por página. Rankings:
Top N; matrices/cajas: hasta 30 grupos, matrices hasta 30 columnas; series/dispersión:
hasta 500 puntos. Se indica el recorte. Pareto conserva el denominador completo y
agrega Otros. Meses internos vacíos y meses sin precio son distintos. No se unen
huecos de costo desconocido como si fueran cero.

Cuartiles por interpolación lineal, mediana, histogramas y agrupaciones viven en
`allin_core.dashboard`; no calculan frecuencias ni estados de mantenimiento. Los
lectores consumen resultados derivados/preparados e instantáneas del mismo cálculo.
No leen filas ERP crudas, no consultan un catálogo editable más reciente, no generan
trabajos ni escriben resultados. Caché acotada de hechos compartidos (cuatro ámbitos)
y respuestas por publicación. React carga el módulo visual bajo demanda y difiere
sus consultas hasta acercarse al área visible. La paleta monta los grupos al abrirlos.

El catálogo se genera con `uv run python scripts/generate_dashboard_cards.py`.
JSON de contratos consumido por Python y TypeScript; identificadores estables.
La entrega inicial no añadió dependencias, migraciones ni reglas del worker.
DEC-085 añade ahora la fase de demanda histórica, sin dependencias ni migraciones.

## Verificación

- Línea base antes de esta ampliación: 6 pruebas de panel aprobadas.
- Pruebas de estadística, unidades, fechas, paginación, publicación fija/reutilizada,
  lectura sin escrituras, casos superpuestos y checklist congelado.
- Navegador interceptado: tipos visuales, consultas, filtros `*`, páginas/recarga,
  ausencia de datos, cuatro anchos, geometría, arrastre/teclado y preferencias.
- Muestra real: 132 combinaciones fuente/tipo, todas HTTP 200; datos privados y
  tiempos en `data/local/dashboard-complete/live-readers.json`. Consultas GET;
  valores ausentes explicados, sin crear registros operativos.
- Suite amplia de Python: 34 aprobadas; ampliación final de estadística/lectores:
  22 aprobadas. Navegador: 38 aprobadas, más 17 de revisión final de visualizaciones.
- Build, formato y Ruff aprobados. `alembic check`: sin operaciones nuevas.
- Navegación real a 1440/1024/390/320: sin errores de consola, respuestas fallidas,
  escrituras ni desbordamiento de página. Capturas en la carpeta ignorada citada.
  Los SVG miden su contenedor para mantener etiquetas legibles; no escalan una
  vista de escritorio completa hasta volverla ilegible en un teléfono.

## Matriz de opciones nuevas

Los 24 tipos anteriores se conservan. La tabla identifica las nuevas variantes y
su disponibilidad contractual; una publicación antigua puede carecer de sus
productos, o la tarjeta requerir elegir un padrón/caso, sin mostrar un falso cero.

| Categoría | Nuevas con lector | Requieren migración |
|---|---:|---:|
| Salidas de repuestos | 25 | 0 |
| Costos referenciales | 25 | 0 |
| Recurrencia de salidas ERP | 26 | 0 |
| Vida histórica | 22 | 2 |
| Estado de componentes | 27 | 0 |
| Flota | 25 | 1 |
| Programación de mantenimiento | 24 | 0 |
| Cumplimiento y verificación | 19 | 3 |
| Engrase | 0 | 15 |
| Repeticiones y casos | 28 | 1 |
| Consumo elevado de líquidos | 28 | 0 |
| Demanda de repuestos | 22 | 6 |
| Respaldo histórico de demanda | 0 | 18 |
| Intervenciones y overhaul | 9 | 8 |
| Calidad y cobertura | 14 | 5 |
| Cruces de información | 13 | 0 |

| Identificador | Tarjeta | Tipo | Fuente | Estado |
|---|---|---|---|---|
| `doc_01_quantity` | Cantidad por producto y unidad | table | `outputs` | Lector publicado |
| `doc_01_leader_padron` | Mayor número de salidas · padrón | indicator | `outputs` | Lector publicado |
| `doc_01_leader_component` | Mayor número de salidas · componente | indicator | `outputs` | Lector publicado |
| `doc_01_leader_family` | Mayor número de salidas · familia | indicator | `outputs` | Lector publicado |
| `doc_01_leader_system` | Mayor número de salidas · sistema | indicator | `outputs` | Lector publicado |
| `doc_01_leader_code` | Mayor número de salidas · producto | indicator | `outputs` | Lector publicado |
| `doc_01_leader_month` | Mayor número de salidas · mes | indicator | `outputs` | Lector publicado |
| `doc_01_variation` | Variación de salidas | indicator | `outputs` | Lector publicado |
| `doc_01_condition` | Nuevos y reparados | coverage | `outputs` | Lector publicado |
| `doc_01_outputs_code` | Salidas por producto | bars | `outputs` | Lector publicado |
| `doc_01_comparison` | Salidas frente al período anterior | grouped | `outputs` | Lector publicado |
| `doc_01_evolution_day` | Evolución de salidas · día | columns | `outputs` | Lector publicado |
| `doc_01_evolution_week` | Evolución de salidas · semana | columns | `outputs` | Lector publicado |
| `doc_01_trend_component` | Evolución por componente | line | `outputs` | Lector publicado |
| `doc_01_condition_component` | Nuevos y reparados por componente | stacked | `outputs` | Lector publicado |
| `doc_01_trend_family` | Evolución por familia | line | `outputs` | Lector publicado |
| `doc_01_condition_family` | Nuevos y reparados por familia | stacked | `outputs` | Lector publicado |
| `doc_01_moving_average` | Tendencia y promedio móvil | line | `outputs` | Lector publicado |
| `doc_01_family_system` | Sistemas dentro de cada familia | stacked | `outputs` | Lector publicado |
| `doc_01_pareto_component` | Pareto de salidas · componente | pareto | `outputs` | Lector publicado |
| `doc_01_pareto_padron` | Pareto de salidas · padrón | pareto | `outputs` | Lector publicado |
| `doc_01_matrix_family` | Salidas · familia × sistema | matrix | `outputs` | Lector publicado |
| `doc_01_matrix_month` | Salidas · mes × componente | matrix | `outputs` | Lector publicado |
| `doc_01_matrix_padron` | Salidas · padrón × componente | matrix | `outputs` | Lector publicado |
| `doc_01_movements` | Detalle de salidas | table | `outputs` | Lector publicado |
| `doc_02_leader_padron` | Mayor costo · padrón | indicator | `outputs` | Lector publicado |
| `doc_02_leader_component` | Mayor costo · componente | indicator | `outputs` | Lector publicado |
| `doc_02_leader_family` | Mayor costo · familia | indicator | `outputs` | Lector publicado |
| `doc_02_leader_system` | Mayor costo · sistema | indicator | `outputs` | Lector publicado |
| `doc_02_leader_work_order` | Mayor costo · OT | indicator | `outputs` | Lector publicado |
| `doc_02_leader_month` | Mayor costo · mes | indicator | `outputs` | Lector publicado |
| `doc_02_cost_padron` | Costo conocido por padrón | bars | `outputs` | Lector publicado |
| `doc_02_cost_component` | Costo conocido por componente | bars | `outputs` | Lector publicado |
| `doc_02_cost_family` | Costo conocido por familia | bars | `outputs` | Lector publicado |
| `doc_02_cost_system` | Costo conocido por sistema | bars | `outputs` | Lector publicado |
| `doc_02_cost_code` | Costo conocido por producto | bars | `outputs` | Lector publicado |
| `doc_02_share` | Participación en el costo | coverage | `outputs` | Lector publicado |
| `doc_02_variation` | Variación del costo conocido | indicator | `outputs` | Lector publicado |
| `doc_02_condition` | Costo de nuevos y reparados | bars | `outputs` | Lector publicado |
| `doc_02_monthly` | Evolución del costo conocido | line | `outputs` | Lector publicado |
| `doc_02_series_component` | Evolución de costos por componente | line | `outputs` | Lector publicado |
| `doc_02_waterfall_component` | Aportes a la variación · componente | waterfall | `outputs` | Lector publicado |
| `doc_02_series_family` | Evolución de costos por familia | line | `outputs` | Lector publicado |
| `doc_02_waterfall_family` | Aportes a la variación · familia | waterfall | `outputs` | Lector publicado |
| `doc_02_pareto` | Pareto del costo conocido | pareto | `outputs` | Lector publicado |
| `doc_02_scatter_component` | Salidas frente a costo · componente · Costos referenciales | scatter | `outputs` | Lector publicado |
| `doc_02_scatter_padron` | Salidas frente a costo · padrón · Costos referenciales | scatter | `outputs` | Lector publicado |
| `doc_02_matrix_family` | Costo · familia × sistema | matrix | `outputs` | Lector publicado |
| `doc_02_matrix_component` | Costo · componente × mes | matrix | `outputs` | Lector publicado |
| `doc_02_movements` | Movimientos valorizados | table | `outputs` | Lector publicado |
| `doc_03_count` | Intervalos entre salidas ERP | indicator | `recurrence` | Lector publicado |
| `doc_03_days_mean` | Promedio entre salidas · días | indicator | `recurrence` | Lector publicado |
| `doc_03_days_median` | Mediana entre salidas · días | indicator | `recurrence` | Lector publicado |
| `doc_03_days_min` | Mínimo entre salidas · días | indicator | `recurrence` | Lector publicado |
| `doc_03_days_max` | Máximo entre salidas · días | indicator | `recurrence` | Lector publicado |
| `doc_03_days_padron` | Recurrencia · días por padrón | bars | `recurrence` | Lector publicado |
| `doc_03_days_family` | Recurrencia · días por familia | bars | `recurrence` | Lector publicado |
| `doc_03_days_condition` | Recurrencia · días por condición | bars | `recurrence` | Lector publicado |
| `doc_03_days_hist` | Distribución de intervalos · días | histogram | `recurrence` | Lector publicado |
| `doc_03_days_box` | Dispersión de intervalos · días | box | `recurrence` | Lector publicado |
| `doc_03_box_days_family` | Recurrencia · familia · días | box | `recurrence` | Lector publicado |
| `doc_03_box_days_condition` | Recurrencia · condición · días | box | `recurrence` | Lector publicado |
| `doc_03_distance_mean` | Promedio entre salidas · recorrido | indicator | `recurrence` | Lector publicado |
| `doc_03_distance_median` | Mediana entre salidas · recorrido | indicator | `recurrence` | Lector publicado |
| `doc_03_distance_min` | Mínimo entre salidas · recorrido | indicator | `recurrence` | Lector publicado |
| `doc_03_distance_max` | Máximo entre salidas · recorrido | indicator | `recurrence` | Lector publicado |
| `doc_03_distance_padron` | Recurrencia · recorrido por padrón | bars | `recurrence` | Lector publicado |
| `doc_03_distance_family` | Recurrencia · recorrido por familia | bars | `recurrence` | Lector publicado |
| `doc_03_distance_condition` | Recurrencia · recorrido por condición | bars | `recurrence` | Lector publicado |
| `doc_03_distance_hist` | Distribución de intervalos · recorrido | histogram | `recurrence` | Lector publicado |
| `doc_03_distance_box` | Dispersión de intervalos · recorrido | box | `recurrence` | Lector publicado |
| `doc_03_box_distance_family` | Recurrencia · familia · recorrido | box | `recurrence` | Lector publicado |
| `doc_03_box_distance_condition` | Recurrencia · condición · recorrido | box | `recurrence` | Lector publicado |
| `doc_03_latest` | Última salida por bus y componente | table | `outputs` | Lector publicado |
| `doc_03_timeline` | Secuencia de salidas ERP | timeline | `outputs` | Lector publicado |
| `doc_03_intervals` | Detalle de recurrencia ERP | table | `recurrence` | Lector publicado |
| `doc_04_median` | Vida histórica · Mediana | indicator | `historical` | Lector publicado |
| `doc_04_min` | Vida histórica · Mínimo | indicator | `historical` | Lector publicado |
| `doc_04_max` | Vida histórica · Máximo | indicator | `historical` | Lector publicado |
| `doc_04_q1` | Vida histórica · Primer cuartil | indicator | `historical` | Lector publicado |
| `doc_04_q3` | Vida histórica · Tercer cuartil | indicator | `historical` | Lector publicado |
| `doc_04_spread` | Vida histórica · Rango intercuartílico | indicator | `historical` | Lector publicado |
| `doc_04_life_component` | Vida histórica por componente | bars | `historical` | Lector publicado |
| `doc_04_life_padron` | Vida histórica por padrón | bars | `historical` | Lector publicado |
| `doc_04_life_family` | Vida histórica por familia | bars | `historical` | Lector publicado |
| `doc_04_life_condition` | Vida histórica por condición | bars | `historical` | Lector publicado |
| `doc_04_reference` | Referencias vigentes publicadas | table | `parts` | Lector publicado |
| `doc_04_difference` | Vida histórica y referencia vigente | grouped | `life_reference` | Lector publicado |
| `doc_04_delta` | Diferencia de vida y referencia | table | `life_reference` | Lector publicado |
| `doc_04_support` | Grupos con respaldo histórico | table | `historical` | Lector publicado |
| `doc_04_origin` | Origen de referencia histórica seleccionada | coverage | `unpublished_history` | Requiere migración |
| `doc_04_plan_master` | Plan, maestro y vida histórica | grouped | `unpublished_reference` | Requiere migración |
| `doc_04_life_hist` | Distribución de vida histórica en km | histogram | `historical` | Lector publicado |
| `doc_04_life_box` | Dispersión de vida histórica en km | box | `historical` | Lector publicado |
| `doc_04_box_family` | Vida histórica · familia | box | `historical` | Lector publicado |
| `doc_04_box_condition` | Vida histórica · condición | box | `historical` | Lector publicado |
| `doc_04_scatter` | Vida histórica frente a referencia · Vida histórica | scatter | `life_reference` | Lector publicado |
| `doc_04_dates` | Recorrido de intervalos por fecha | scatter | `historical` | Lector publicado |
| `doc_04_summary` | Resumen de vida histórica | table | `historical` | Lector publicado |
| `doc_04_intervals` | Intervalos de cambio publicados | table | `historical` | Lector publicado |
| `doc_05_state_Vencido` | Posiciones · Vencidas | indicator | `parts` | Lector publicado |
| `doc_05_state_Proximo` | Posiciones · Próximas | indicator | `parts` | Lector publicado |
| `doc_05_state_Vigente` | Posiciones · Vigentes | indicator | `parts` | Lector publicado |
| `doc_05_state_Sin_registro` | Posiciones · Sin último cambio | indicator | `parts` | Lector publicado |
| `doc_05_state_Sin_referencia` | Posiciones · Sin referencia | indicator | `parts` | Lector publicado |
| `doc_05_buses` | Buses con componentes vencidos | indicator | `parts` | Lector publicado |
| `doc_05_overdue_percent` | Posiciones vencidas evaluables | indicator | `parts` | Lector publicado |
| `doc_05_coverage` | Cobertura de evaluación | coverage | `parts` | Lector publicado |
| `doc_05_remaining` | Estado de pieza · kilómetros restantes | table | `parts` | Lector publicado |
| `doc_05_excess` | Estado de pieza · excess | table | `parts` | Lector publicado |
| `doc_05_percent` | Estado de pieza · vida consumida | table | `parts` | Lector publicado |
| `doc_05_overdue_component_component` | Vencimientos por componente | bars | `parts` | Lector publicado |
| `doc_05_leader_component` | Mayor concentración de vencimientos · componente | indicator | `parts` | Lector publicado |
| `doc_05_overdue_padron_padron` | Vencimientos por padrón | bars | `parts` | Lector publicado |
| `doc_05_leader_padron` | Mayor concentración de vencimientos · padrón | indicator | `parts` | Lector publicado |
| `doc_05_overdue_system_system` | Vencimientos por sistema | bars | `parts` | Lector publicado |
| `doc_05_excess_rank` | Mayor exceso de kilometraje | bars | `parts` | Lector publicado |
| `doc_05_stack_family` | Estados por familia | stacked | `parts` | Lector publicado |
| `doc_05_stack_system` | Estados por sistema | stacked | `parts` | Lector publicado |
| `doc_05_stack_component` | Estados por componente | stacked | `parts` | Lector publicado |
| `doc_05_diverging_remaining` | Restante y exceso de recorrido | diverging | `parts` | Lector publicado |
| `doc_05_hist_remaining` | Distribución de kilómetros restantes | histogram | `parts` | Lector publicado |
| `doc_05_hist_percent` | Distribución de vida consumida | histogram | `parts` | Lector publicado |
| `doc_05_matrix_component` | Padrón × componente | matrix | `parts` | Lector publicado |
| `doc_05_matrix_system` | Vencidos · padrón × sistema | matrix | `parts` | Lector publicado |
| `doc_05_priorities` | Prioridades de componentes | table | `parts` | Lector publicado |
| `doc_05_coverage_states` | Estados y cobertura de piezas | coverage | `parts` | Lector publicado |
| `doc_06_odometer` | Kilometraje acumulado del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_reading_date` | Última lectura del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_daily_average` | Recorrido diario de la estimación del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_last_mp` | Último MP del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_maintenance` | Siguiente MP del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_remaining` | Km al siguiente MP del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_days` | Días hasta el siguiente MP del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_date` | Fecha estimada del MP del padrón | indicator | `fleet` | Lector publicado |
| `doc_06_attention` | Componentes vencidos y próximos del bus | coverage | `parts` | Lector publicado |
| `doc_06_fleet_family` | Buses por familia | bars | `fleet` | Lector publicado |
| `doc_06_fleet_state` | Buses por estado | bars | `fleet` | Lector publicado |
| `doc_06_fleet_brand` | Buses por marca | bars | `fleet` | Lector publicado |
| `doc_06_fleet_fuel` | Buses por combustible | bars | `fleet` | Lector publicado |
| `doc_06_fleet_year` | Buses por año | bars | `fleet` | Lector publicado |
| `doc_06_state_family` | Estado operativo por familia | stacked | `fleet` | Lector publicado |
| `doc_06_years` | Buses por año de fabricación | histogram | `fleet` | Lector publicado |
| `doc_06_identity` | Identificación del bus | table | `fleet` | Lector publicado |
| `doc_06_remaining_parts` | Componentes con menor restante | bars | `parts` | Lector publicado |
| `doc_06_states` | Estados de piezas del bus | coverage | `parts` | Lector publicado |
| `doc_06_timeline` | Salidas y mantenimientos del bus | timeline | `bus_timeline` | Lector publicado |
| `doc_06_parts` | Componentes por sistema | table | `parts` | Lector publicado |
| `doc_06_outputs` | Últimas salidas del bus | table | `outputs` | Lector publicado |
| `doc_06_history` | Historial preventivo | table | `maintenance_history` | Lector publicado |
| `doc_06_package` | Paquete del siguiente MP | table | `package` | Lector publicado |
| `doc_06_overhaul` | Historial de overhaul · Flota | table | `overhaul` | Requiere migración |
| `doc_06_evidence` | Evidencia del último cambio | table | `parts` | Lector publicado |
| `doc_07_al_dia` | Buses con MP · Al día | indicator | `preventive` | Lector publicado |
| `doc_07_proximo` | Buses con MP · Próximos | indicator | `preventive` | Lector publicado |
| `doc_07_vencido` | Buses con MP · Vencidos | indicator | `preventive` | Lector publicado |
| `doc_07_revisar` | Buses con MP · Por revisar | indicator | `preventive` | Lector publicado |
| `doc_07_coverage` | MP vencidos entre evaluables | coverage | `preventive` | Lector publicado |
| `doc_07_excessmax` | Atraso de MP · excess · Máximo | indicator | `preventive` | Lector publicado |
| `doc_07_excessmedian` | Atraso de MP · excess · Mediana | indicator | `preventive` | Lector publicado |
| `doc_07_delay_daysmax` | Atraso de MP · delay_days · Máximo | indicator | `preventive` | Lector publicado |
| `doc_07_delay_daysmedian` | Atraso de MP · delay_days · Mediana | indicator | `preventive` | Lector publicado |
| `doc_07_types` | Próximos MP por tipo | bars | `preventive` | Lector publicado |
| `doc_07_date` | Próximo mantenimiento estimado | indicator | `preventive` | Lector publicado |
| `doc_07_no_history` | Buses sin último MP o ancla | indicator | `preventive` | Lector publicado |
| `doc_07_no_plan` | Familias sin plan | indicator | `preventive` | Lector publicado |
| `doc_07_overdue_family` | MP vencidos por familia | bars | `preventive` | Lector publicado |
| `doc_07_delay` | Mayor atraso por padrón | bars | `preventive` | Lector publicado |
| `doc_07_states_family` | Estados preventivos por familia | stacked | `preventive` | Lector publicado |
| `doc_07_dates_week` | Siguientes MP por semana | columns | `preventive` | Lector publicado |
| `doc_07_dates_month` | Siguientes MP por mes | columns | `preventive` | Lector publicado |
| `doc_07_calendar` | Calendario del siguiente MP | calendar | `preventive` | Lector publicado |
| `doc_07_delay_hist` | Distribución de atraso de MP | histogram | `preventive` | Lector publicado |
| `doc_07_delay_box` | Dispersión de atraso de MP | box | `preventive` | Lector publicado |
| `doc_07_matrix` | Familia × siguiente MP | matrix | `preventive` | Lector publicado |
| `doc_07_vehicles` | Programación por bus | table | `preventive` | Lector publicado |
| `doc_07_package` | Repuestos y trabajos del siguiente MP | table | `package` | Lector publicado |
| `doc_08_count` | Preventivos registrados | indicator | `compliance` | Lector publicado |
| `doc_08_evaluated` | Preventivos con checklist | indicator | `compliance` | Lector publicado |
| `doc_08_compliance` | Cumplimiento registrado | indicator | `compliance` | Lector publicado |
| `doc_08_unverifiable` | Mantenimientos sin checklist | indicator | `compliance` | Lector publicado |
| `doc_08_coverage` | Cobertura del checklist | indicator | `compliance` | Lector publicado |
| `doc_08_items` | Resultado de los ítems registrados | coverage | `compliance_items` | Lector publicado |
| `doc_08_rate_family` | Cumplimiento por familia | bars | `compliance` | Lector publicado |
| `doc_08_rate_padron` | Cumplimiento por padrón | bars | `compliance` | Lector publicado |
| `doc_08_rate_maintenance` | Cumplimiento por maintenance | bars | `compliance` | Lector publicado |
| `doc_08_omissions` | Componentes no realizados | bars | `compliance_items` | Lector publicado |
| `doc_08_review` | Registros sin checklist por familia | bars | `compliance` | Lector publicado |
| `doc_08_results` | Ítems por familia | stacked | `compliance_items` | Lector publicado |
| `doc_08_origins` | Origen del checklist | stacked | `compliance` | Lector publicado |
| `doc_08_monthly_compliance` | Evolución de compliance | line | `compliance` | Lector publicado |
| `doc_08_monthly_coverage` | Evolución de coverage | line | `compliance` | Lector publicado |
| `doc_08_matrix_items` | Omisiones · familia × componente | matrix | `compliance_items` | Lector publicado |
| `doc_08_matrix_mp` | Checklist · padrón × MP | matrix | `compliance` | Lector publicado |
| `doc_08_table` | Detalle del checklist registrado | table | `compliance_items` | Lector publicado |
| `doc_08_package` | Paquete y último cambio | table | `package` | Lector publicado |
| `doc_08_ot` | Verificación por OT o fecha | indicator | `verification` | Requiere migración |
| `doc_08_partial` | Ítems parciales y adicionales | indicator | `verification` | Requiere migración |
| `doc_08_physical` | Código esperado frente a entregado | table | `verification` | Requiere migración |
| `doc_09_states` | Estado de engrase | indicator | `grease` | Requiere migración |
| `doc_09_remaining` | Restante y exceso de engrase | table | `grease` | Requiere migración |
| `doc_09_frequency` | Frecuencia de engrase | indicator | `grease` | Requiere migración |
| `doc_09_anchor` | Ancla de engrase | table | `grease` | Requiere migración |
| `doc_09_mp` | Engrase incluido en MP | indicator | `grease` | Requiere migración |
| `doc_09_erp` | Evidencia probable de engrase | indicator | `grease` | Requiere migración |
| `doc_09_review` | Salidas de grasa por revisar | table | `grease` | Requiere migración |
| `doc_09_no_plan` | Familias sin plan de engrase | indicator | `grease` | Requiere migración |
| `doc_09_delay` | Atraso de engrase por padrón | bars | `grease` | Requiere migración |
| `doc_09_family` | Engrase vencido por familia | bars | `grease` | Requiere migración |
| `doc_09_stack` | Estados de engrase por familia | stacked | `grease` | Requiere migración |
| `doc_09_origins` | Origen del ancla por familia | stacked | `grease` | Requiere migración |
| `doc_09_histogram` | Distribución del restante de engrase | histogram | `grease` | Requiere migración |
| `doc_09_table` | Detalle del ciclo de engrase | table | `grease` | Requiere migración |
| `doc_09_labels` | Origen y revisión de engrase | coverage | `grease` | Requiere migración |
| `doc_10_buses` | Padrones afectados · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_components` | Componentes afectados · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_cases_padron` | Casos por padrón · Repeticiones y casos | bars | `cases` | Lector publicado |
| `doc_10_cases_component` | Casos por componente · Repeticiones y casos | bars | `cases` | Lector publicado |
| `doc_10_cases_family` | Casos por familia · Repeticiones y casos | bars | `cases` | Lector publicado |
| `doc_10_cases_severity` | Casos por severidad · Repeticiones y casos | bars | `cases` | Lector publicado |
| `doc_10_cases_case_type` | Casos por tipo de caso · Repeticiones y casos | bars | `cases` | Lector publicado |
| `doc_10_leader_padron` | Más episodios · padrón · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_leader_component` | Más episodios · componente · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_dates_week` | Casos por semana · Repeticiones y casos | columns | `cases` | Lector publicado |
| `doc_10_dates_month` | Casos por mes · Repeticiones y casos | columns | `cases` | Lector publicado |
| `doc_10_timeline` | Eventos de los episodios · Repeticiones y casos | timeline | `cases` | Lector publicado |
| `doc_10_table` | Detalle de casos detectados · Repeticiones y casos | table | `cases` | Lector publicado |
| `doc_10_events` | Movimientos de un caso · Repeticiones y casos | table | `cases` | Lector publicado |
| `doc_10_limits` | Valor observado y límite · Repeticiones y casos | grouped | `cases` | Lector publicado |
| `doc_10_cost` | Costo conocido del caso · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_missing_cost` | Casos con costo incompleto · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_11_buses` | Padrones afectados · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_11_components` | Componentes afectados · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_11_cases_padron` | Casos por padrón · Consumo elevado de líquidos | bars | `liquids` | Lector publicado |
| `doc_11_cases_component` | Casos por componente · Consumo elevado de líquidos | bars | `liquids` | Lector publicado |
| `doc_11_cases_family` | Casos por familia · Consumo elevado de líquidos | bars | `liquids` | Lector publicado |
| `doc_11_cases_severity` | Casos por severidad · Consumo elevado de líquidos | bars | `liquids` | Lector publicado |
| `doc_11_cases_case_type` | Casos por tipo de caso · Consumo elevado de líquidos | bars | `liquids` | Lector publicado |
| `doc_11_leader_padron` | Más episodios · padrón · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_11_leader_component` | Más episodios · componente · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_11_dates_week` | Casos por semana · Consumo elevado de líquidos | columns | `liquids` | Lector publicado |
| `doc_11_dates_month` | Casos por mes · Consumo elevado de líquidos | columns | `liquids` | Lector publicado |
| `doc_11_timeline` | Eventos de los episodios · Consumo elevado de líquidos | timeline | `liquids` | Lector publicado |
| `doc_11_table` | Detalle de casos detectados · Consumo elevado de líquidos | table | `liquids` | Lector publicado |
| `doc_11_events` | Movimientos de un caso · Consumo elevado de líquidos | table | `liquids` | Lector publicado |
| `doc_11_limits` | Valor observado y límite · Consumo elevado de líquidos | grouped | `liquids` | Lector publicado |
| `doc_11_cost` | Costo conocido del caso · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_11_missing_cost` | Casos con costo incompleto · Consumo elevado de líquidos | indicator | `liquids` | Lector publicado |
| `doc_10_count` | Episodios detectados | indicator | `cases` | Lector publicado |
| `doc_10_REPEATED` | Salidas repetidas · Repeticiones y casos | indicator | `cases` | Lector publicado |
| `doc_10_CLOSE_OUTPUT` | Salidas cercanas | indicator | `cases` | Lector publicado |
| `doc_10_QUOTA_EXCEEDED` | Cupo excedido | indicator | `cases` | Lector publicado |
| `doc_10_HIGH_QUANTITY` | Cantidad atípica | indicator | `unpublished_detector` | Requiere migración |
| `doc_10_multiplicity` | Dobles, triples y múltiples | bars | `cases` | Lector publicado |
| `doc_10_days` | Entre eventos · días | indicator | `cases` | Lector publicado |
| `doc_10_hist_days` | Distribución entre eventos · días | histogram | `cases` | Lector publicado |
| `doc_10_distance` | Entre eventos · recorrido | indicator | `cases` | Lector publicado |
| `doc_10_hist_distance` | Distribución entre eventos · recorrido | histogram | `cases` | Lector publicado |
| `doc_10_life` | Vida consumida en los casos | indicator | `cases` | Lector publicado |
| `doc_10_scatter` | Días frente a vida consumida | scatter | `cases` | Lector publicado |
| `doc_11_count` | Casos de consumo elevado | indicator | `liquids` | Lector publicado |
| `doc_11_observed` | Consumo de la ventana | indicator | `liquids` | Lector publicado |
| `doc_11_reference` | Mediana de referencia | indicator | `liquids` | Lector publicado |
| `doc_11_ratio` | Relación con la referencia | indicator | `liquids` | Lector publicado |
| `doc_11_support` | Buses de respaldo | indicator | `liquids` | Lector publicado |
| `doc_11_origin` | Nivel de referencia | indicator | `liquids` | Lector publicado |
| `doc_11_insufficient` | Casos con referencia insuficiente | indicator | `liquids` | Lector publicado |
| `doc_11_excess` | Mayor exceso relativo | bars | `liquids` | Lector publicado |
| `doc_11_dates` | Observado y referencia por fecha | line | `liquids` | Lector publicado |
| `doc_11_hist_ratio` | Distribución del exceso relativo | histogram | `liquids` | Lector publicado |
| `doc_11_ot_cost` | Costo de la OT alertada | indicator | `liquids` | Lector publicado |
| `doc_12_quantity_component` | Cantidad preventiva por componente | bars | `demand` | Lector publicado |
| `doc_12_cost_component` | Costo previsto por componente | bars | `demand` | Lector publicado |
| `doc_12_quantity_family` | Cantidad preventiva por familia | bars | `demand` | Lector publicado |
| `doc_12_cost_family` | Costo previsto por familia | bars | `demand` | Lector publicado |
| `doc_12_quantity_system` | Cantidad preventiva por sistema | bars | `demand` | Lector publicado |
| `doc_12_cost_system` | Costo previsto por sistema | bars | `demand` | Lector publicado |
| `doc_12_quantities` | Cantidades a preparar por producto | table | `demand` | Lector publicado |
| `doc_12_buses` | Padrones involucrados | indicator | `demand` | Lector publicado |
| `doc_12_mps` | MPs previstos por tipo | bars | `demand` | Lector publicado |
| `doc_12_first` | Primera fecha de necesidad | indicator | `demand` | Lector publicado |
| `doc_12_coverage` | Cobertura de precios de demanda | coverage | `demand` | Lector publicado |
| `doc_12_resolved` | Selección de productos | coverage | `demand` | Lector publicado |
| `doc_12_immediate` | Necesidades inmediatas | indicator | `demand` | Lector publicado |
| `doc_12_events_week` | Necesidades por semana | columns | `demand` | Lector publicado |
| `doc_12_events_month` | Necesidades por mes | columns | `demand` | Lector publicado |
| `doc_12_cumulative` | Costo conocido acumulado | line | `demand` | Lector publicado |
| `doc_12_calendar` | Calendario de necesidades | calendar | `demand` | Lector publicado |
| `doc_12_matrix_week` | Componente × semana | matrix | `demand` | Lector publicado |
| `doc_12_matrix_family` | Familia × componente | matrix | `demand` | Lector publicado |
| `doc_12_needs` | Necesidades y origen de selección | table | `demand` | Lector publicado |
| `doc_12_trace` | Código del plan y código seleccionado | table | `demand` | Lector publicado |
| `doc_12_unresolved` | Necesidades por resolver o sin precio | table | `demand` | Lector publicado |
| `doc_12_historical` | Demanda histórica adicional | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_12_total` | Demanda preventiva e histórica total | table | `historical_demand` | Lector publicado · DEC-085 |
| `doc_12_events` | Eventos preventivos e históricos | grouped | `historical_demand` | Lector publicado · DEC-085 |
| `doc_12_cost` | Costo preventivo e histórico | stacked | `historical_demand` | Lector publicado · DEC-085 |
| `doc_12_waterfall` | Composición del costo previsto | waterfall | `historical_demand` | Lector publicado · DEC-085 |
| `doc_12_horizons` | Demanda histórica a 30/60/90 días | grouped | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_events` | Eventos históricos válidos | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_buses` | Buses y familias observados | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_km` | Kilometraje histórico de respaldo | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_window` | Ventana histórica utilizada | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_rate` | Tasa por 100.000 km | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_quantity` | Mediana de cantidad por evento | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_confidence` | Origen y confianza | coverage | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_latest` | Última salida de respaldo | indicator | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_product` | Producto nuevo y precio | table | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_rates` | Tasas por familia y componente | bars | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_events_rank` | Eventos de respaldo | bars | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_km_rank` | Kilómetros de respaldo | bars | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_scatter` | Kilometraje frente a eventos | scatter | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_confidence_groups` | Componentes por confianza | coverage | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_origin_groups` | Componentes por origen | coverage | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_table` | Detalle del respaldo histórico | table | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_associations` | Asociaciones con preventivos | table | `historical_demand` | Lector publicado · DEC-085 |
| `doc_13_quality` | Exclusiones y calidad del respaldo | table | `historical_demand` | Lector publicado · DEC-085 |
| `doc_14_count` | Intervenciones registradas | indicator | `interventions` | Lector publicado |
| `doc_14_buses` | Padrones intervenidos | indicator | `interventions` | Lector publicado |
| `doc_14_interventions_condition` | Intervenciones por condición | bars | `interventions` | Lector publicado |
| `doc_14_interventions_state` | Intervenciones por estado | bars | `interventions` | Lector publicado |
| `doc_14_interventions_padron` | Intervenciones por padrón | bars | `interventions` | Lector publicado |
| `doc_14_interventions_family` | Intervenciones por familia | bars | `interventions` | Lector publicado |
| `doc_14_monthly` | Intervenciones por mes | columns | `interventions` | Lector publicado |
| `doc_14_timeline` | Historial de intervenciones | timeline | `interventions` | Lector publicado |
| `doc_14_table` | Detalle de intervenciones | table | `interventions` | Lector publicado |
| `doc_14_overhaul_returns` | Ingresos y retornos de overhaul | columns | `overhaul` | Requiere migración |
| `doc_14_overhaul_open` | Intervenciones sin retorno | indicator | `overhaul` | Requiere migración |
| `doc_14_overhaul_days` | Días desde ingreso | indicator | `overhaul` | Requiere migración |
| `doc_14_overhaul_duration` | Duración calendario de overhaul | box | `overhaul` | Requiere migración |
| `doc_14_overhaul_min_max` | Duración mínima, mediana y máxima | indicator | `overhaul` | Requiere migración |
| `doc_14_overhaul_place` | Intervenciones por lugar | bars | `overhaul` | Requiere migración |
| `doc_14_overhaul_timeline` | Ingreso y retorno de overhaul | timeline | `overhaul` | Requiere migración |
| `doc_14_overhaul_table` | Historial de overhaul · Intervenciones y overhaul | table | `overhaul` | Requiere migración |
| `doc_15_Sin_registro` | Sin último cambio | indicator | `parts` | Lector publicado |
| `doc_15_Sin_referencia` | Sin referencia utilizable | indicator | `parts` | Lector publicado |
| `doc_15_parts_coverage` | Cobertura de evaluación de piezas | coverage | `parts` | Lector publicado |
| `doc_15_mileage_age` | Antigüedad de lecturas | histogram | `fleet` | Lector publicado |
| `doc_15_no_plan` | Familias sin plan preventivo | indicator | `preventive` | Lector publicado |
| `doc_15_no_package` | MPs sin paquete publicado | indicator | `preventive` | Lector publicado |
| `doc_15_unverifiable` | Registros MP sin checklist | indicator | `compliance` | Lector publicado |
| `doc_15_unresolved` | Productos nuevos sin resolver | indicator | `demand` | Lector publicado |
| `doc_15_unpriced` | Necesidades sin precio | indicator | `demand` | Lector publicado |
| `doc_15_prices` | Cobertura de valorización | coverage | `demand` | Lector publicado |
| `doc_15_issues` | Incidencias preventivas publicadas | bars | `issues` | Lector publicado |
| `doc_15_issue_matrix` | Familia × incidencia | matrix | `issues` | Lector publicado |
| `doc_15_issue_table` | Detalle de incidencias | table | `issues` | Lector publicado |
| `doc_15_dates` | Corte y actualización de fuentes | table | `publication` | Lector publicado |
| `doc_15_codes` | Códigos pendientes de clasificación | indicator | `unpublished_catalog` | Requiere migración |
| `doc_15_movements` | Movimientos sin clasificación | indicator | `unpublished_catalog` | Requiere migración |
| `doc_15_ranking` | Pendientes con más movimientos | bars | `unpublished_catalog` | Requiere migración |
| `doc_15_ambiguous` | Asociaciones ambiguas del catálogo | table | `unpublished_catalog` | Requiere migración |
| `doc_15_validation` | Validación de los libros Excel | table | `unpublished_catalog` | Requiere migración |
| `doc_16_overdue` | Buses con MP y componentes vencidos | indicator | `cross` | Lector publicado |
| `doc_16_family` | Vencimientos y demanda por familia | grouped | `cross` | Lector publicado |
| `doc_16_component` | Demanda y vencimientos por componente | grouped | `cross_parts` | Lector publicado |
| `doc_16_condition` | Casos por condición y familia | stacked | `cases` | Lector publicado |
| `doc_16_observations` | Observaciones que respaldan los cruces | indicator | `cross` | Lector publicado |
| `doc_16_cost_padron` | Salidas frente a costo · padrón · Cruces de información | scatter | `outputs` | Lector publicado |
| `doc_16_cost_component` | Salidas frente a costo · componente · Cruces de información | scatter | `outputs` | Lector publicado |
| `doc_16_life` | Vida histórica frente a referencia · Cruces de información | scatter | `life_reference` | Lector publicado |
| `doc_16_scatter_mp` | Componentes vencidos y atraso del MP | scatter | `cross` | Lector publicado |
| `doc_16_matrix` | Demanda y vencimientos por familia | matrix | `cross_parts` | Lector publicado |
| `doc_16_cost_needs` | Necesidades por costo y cobertura | table | `demand` | Lector publicado |
| `doc_16_buses` | Investigación por padrón | table | `cross` | Lector publicado |
| `doc_16_components` | Investigación por componente | table | `cross_parts` | Lector publicado |
