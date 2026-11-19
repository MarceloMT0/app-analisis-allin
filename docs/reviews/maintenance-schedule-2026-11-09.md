# Programación y previsión de Mantenimiento

Entrega local del primer corte de `/app/mantenimiento/programacion` y
`/app/mantenimiento/programacion/prevision`.

## Incluido

- Programación con Por atender inicial (Vencido, Próximo y Revisar), Todos,
  filtros actuales, prioridad, páginas de 25, resumen global y filas abribles.
- Parámetro `scheduleCalculation` para fijar el panel y el detalle preventivo.
- API de panel preventivo y detalle por padrón aceptan `calculation_id`; la API de
  resumen de Proyección acepta también el identificador. El contador global
  `attention_total` usa las categorías del núcleo.
- El detalle actual es el `VehicleDetail` compartido; su consulta ahora transmite
  la publicación solicitada y puede cerrarse al hacer clic fuera.
- El detalle organiza Próximo MP, Historial y Alertas en pestañas; las alertas se
  consultan al abrir su pestaña.
- El detalle de repuestos reutiliza `PartEvidenceView`, la presentación compartida
  con Estado de piezas. Conserva el progreso y la evidencia publicados por el MP,
  con frecuencia identificada como del plan y datos secundarios plegados; no
  sustituye esos valores por el cálculo de Flota.
- Proyección conserva sus contratos, obtiene la publicación compartida, y ofrece
  pestañas visuales Próximos MP/Demanda. Se añade cobertura `scheduleCalculation`
  al icono de fechas de fuentes.

## Límites de este corte

Previsión aún reutiliza la composición existente de Proyección; las dos secciones
se ocultan visualmente con pestañas, pero sus lectores no son todavía consultas
bajo demanda separadas. En el detalle preventivo siguen pendientes el regreso a
Flota con todos los parámetros, la persistencia de pestañas en URL y toda la
protección de borradores y diálogos anidados.
La ruta nueva comparte parte de los parámetros genéricos del estado de navegación;
la separación completa de claves por ruta queda pendiente. La cobertura completa del recorrido de Programación continúa pendiente; el ajuste
del detalle descrito abajo incorpora pruebas específicas de sus lecturas y presentación.

No se modificaron reglas, escrituras operativas, datos ni esquema.

## Verificación

- `uv run pytest -q tests/api/test_preventivos.py tests/api/test_performance_queries.py tests/core/test_preventive_filters.py tests/core/test_maintenance.py tests/core/test_maintenance_execution.py tests/core/test_maintenance_package.py tests/core/test_projection.py`: 70 aprobadas.
- `uv run ruff check` en las tres rutas API modificadas: aprobado.
- `uv run alembic check`: sin operaciones de migración.
- `npm run build`: aprobado.
- `npm run format:check`: aprobado.
- `npm test -- tests/projection.spec.ts tests/pilot.spec.ts tests/filters.spec.ts tests/data-freshness.spec.ts`: 20 aprobadas; cubren las vistas clásicas y no prueban aún el nuevo recorrido integrado.

## Ajuste del detalle de repuesto

Comprobados build y formato del frontend. Cinco pruebas interceptadas de Próximo MP
y evidencia de Estado de piezas aprobadas: cierre anidado con Escape, foco al
regresar, datos del plan y evidencias ausentes, múltiples y manuales en móvil.
Sin modificaciones de esquema ni escrituras de datos operativos.

Las filas de repuestos del próximo MP muestran el componente controlado como
nombre principal; la descripción ERP se reserva al detalle. Una asignación vacía
se identifica como «Sin componente asignado».

Los repuestos se ordenan por el porcentaje publicado de recorrido/frecuencia,
de mayor a menor; valores no calculables al final y orden original en empates.
El orden visual no crea estados ni modifica las prioridades operativas del plan.

## Integración de descripción registrada y últimas salidas

- `MaintenancePackageRead.code_descriptions` es aditivo y se completa en la lectura
  de Preventivos desde el lote seleccionado, para todos los códigos del paquete y
  de sus evidencias. Reutiliza `preferred_descriptions`; no realiza consultas por fila
  ni cambia el JSON calculado almacenado.
- `RecentComponentOutputs.tsx` comparte la consulta y la presentación existentes de
  Estado de piezas con Programación. Se monta únicamente al abrir un repuesto y usa
  bus, componente y sistema exactos con la publicación del paquete. Las cinco salidas
  incluyen otros códigos; el lector conserva `product_run_id` para productos reutilizados.
- Se preserva por separado el producto previsto cuando difiere del último registrado.
  Fallos de salidas tienen reintento propio y no bloquean el detalle; vacío exitoso
  oculta la sección y no se consulta sin componente identificado.
- Verificación: 33 pruebas API (`test_preventivos.py` y `test_fleet_parts.py`) aprobadas;
  nueva prueba de descripciones por lote repetida tras simplificar la lectura, aprobada.
  Ocho pruebas existentes de evidencia/Próximo MP y dos nuevas de Programación aprobadas.
  Las nuevas cubren carga bajo demanda, código registrado distinto al plan, cinco
  salidas, publicación, error/reintento, vacío y cierre anidado sin escrituras reales.
- Build, formato, Ruff y `alembic check` aprobados. Sin cambio de esquema.
- Reiniciada únicamente la copia 8002/5434. Lecturas reales del padrón 814 confirman
  descripción registrada, cinco salidas con otros códigos y publicación coincidente.


## Alternativas compatibles vigentes

- Nueva lectura contextual `repuestos-compatibles`, sin límite de primera página:
  códigos activos del Catálogo con resultado publicado compatible para bus/componente/
  sistema exactos. Descripciones del lote; retiro y clasificación actuales verificados.
- Compatibilidad usa su última publicación del mismo lote preventivo, con identificador
  independiente y revisión de clasificación, compatibilidad y datos técnicos. Sin captura
  verificable o con cambios pendientes no se presentan resultados antiguos como vigentes.
- Lista bajo demanda con carga, vacío, pendiente y error/reintento. La referencia del plan
  y sus avisos quedan en el desplegable secundario. No modifica MP, registro ni evidencia.
- 28 pruebas API aprobadas (25 Preventivos y 3 del nuevo lector), incluidas más de 100
  alternativas, códigos retirados, estados no compatibles, vigencia, lote y ausencia de
  escrituras. Cinco pruebas interceptadas de Programación/Próximo MP aprobadas; carga
  bajo demanda, 105 productos, contexto, pendiente/vacío/error/reintento y cierre.
- Build, formato y Ruff aprobados. Sin cambio de esquema. Verificación GET real del
  padrón 814 / ACEITE MOTOR: diez alternativas con descripción y contexto del mismo lote.


## Programación unificada y selección por historial compatible

- DEC-081 consolida la entrada en `/app/mantenimiento/programacion`: pestañas Buses
  y Demanda de repuestos; Previsión clásica conserva compatibilidad por adaptación.
- Buses añade fecha estimada publicada, orden ascendente con fecha nula al final y
  accesos rápidos Por atender/30/60/90/Todos. Demanda pagina productos, necesidades,
  evidencia de salida y casos por resolver con periodos independientes de los filtros
  de Buses. Las cantidades se agrupan tras filtrar el periodo.
- `preventive-projection-v2` busca salida elegible `.N` por componente/sistema exactos,
  compatible confirmado con el padrón destino: historial del padrón y luego flota.
  Código inactivo, ambiguo, incompatible, movimiento no utilizable, posterior al corte
  o `.R` no es candidato. Sin salida válida no se usa el código del plan como sustituto.
  Unidades no verificables quedan por resolver. Precio incoherente/desconocido no
  elimina la cantidad, pero deja el costo como incompleto.
- Worker congela catálogo, actividad, perfiles y políticas en la entrada de cálculo.
  Las ediciones de perfil/compatibilidad ahora solicitan `preventive_status`. Se mantiene
  el cálculo de siguiente MP, fecha y paquete operativo de ejecución.
- Verificación: `128 passed` en pruebas API/core pertinentes; `5 passed` en worker y
  invalidación API. `ruff check` dirigido, `npm run build`, `npm run format:check` y
  `uv run alembic check` aprobados (sin operaciones DDL). El conjunto backend ampliado
  quedó en `131 passed`; Playwright en `94 passed`, ejecutado con 4 workers después de
  actualizar las expectativas afectadas. Build y formato aprobados.
- El recálculo `723b06b7-0f68-49f7-82ae-d204d7b898ac` se publicó con 309 buses y 280
  alertas. Las lecturas GET de resumen, vehículos, demanda, casos por resolver y detalle
  devolvieron el mismo cálculo. La muestra publicada incluyó 10,342 necesidades: 166 con
  selección por historial del padrón, 81 por historial de flota y 10,095 sin candidato;
  242 tienen unidad por resolver. La demanda agrupada contiene 3 productos. Estos
  resultados reflejan la regla conservadora de compatibilidad y requieren revisión de
  negocio antes de ampliar su elegibilidad.
- Capturas GET-only a 1440, 1024, 390 y 320 px no mostraron desbordamiento horizontal ni
  errores de navegador. No se escribieron registros operativos ni se modificó el esquema,
  ramas, etiquetas o remotos.
- La copia volvió a iniciarse tras la solicitud del usuario; API health devolvió
  `analisis-base`, la ruta de Programación respondió 200 y PostgreSQL propio quedó
  saludable en 5434. Las capturas se conservan bajo
  `data/local/reports/maintenance-schedule-2026-11-09/`.

## Alineación del corte con las fuentes, 2026-11-10

- El usuario pidió usar la última fecha con al menos 20 filas de Salidas y 20 lecturas
  de Kilometraje. El worker ahora encuentra la fecha común más reciente y aplica
  `FECHA_CORTE` como límite superior, conservando cualquier fecha manual anterior.
  Si no hay una fecha común que cumpla el mínimo, el cálculo falla sin publicar una
  versión parcial.
- En el lote vigente, el último día que alcanza el mínimo en ambas fuentes es el
  28 oct. 2026: 263 Salidas y 309 lecturas de Kilometraje asociadas a padrones de la
  flota. El cálculo solicitado inicialmente para el 10 nov. quedó limitado a esa fecha.
- Se publicó `d77374bc-683d-46cd-b6f9-b58a929b4cd5` (`preventive-status-v3`), 309 buses,
  290 en Próximo MP y 13 por revisar. El resumen GET de la API devolvió corte 2026-10-28.
- 12 pruebas de `test_preventive_status.py` y Ruff dirigido aprobados. Sin cambio de
  esquema ni escrituras operativas. La comparación previa de días posteriores al 28 oct.
  con el corte del cálculo no representa huecos dentro de la cobertura importada.

## Distribución compacta de Buses y Demanda, 2026-11-10

Por elección del mockup 2, se unen ambas secciones al mismo panel con pestañas de
igual ancho, icono pequeño, fondo suave y borde naranja de selección. La cabecera,
títulos y divisiones son más pequeños que en el mockup. Los contadores globales
se integran en la cabecera de Buses y se retira la franja genérica duplicada de lote,
alertas y publicación. La consulta genérica antigua no se ejecuta en esta ruta;
las lecturas y operaciones de cada sección conservan sus contratos.

Se conserva navegación, búsqueda, filtros, detalle y formularios. La prueba existente
del recorrido integrado se amplía para comprobar un título, ausencia de duplicados,
selección y altura compacta de las pestañas, y ambas secciones a 1440/1024/390/320.
17 pruebas de Programación/Proyección, build y formato aprobados. La comprobación
GET-only real confirma pestañas de 55 px en escritorio y 60.375 px en móvil, sin
desbordamiento horizontal de página en ambas secciones a los cuatro anchos.
Sin cambios de esquema ni datos operativos. Capturas
GET-only en `data/local/reports/schedule-layout-2026-11-10/`.
