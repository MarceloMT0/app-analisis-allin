# API del corte local

## Comodín de búsqueda (DEC-075)

Los parámetros de búsqueda `query` de Catálogo, mesa de componentes, Ficha,
Preventivos, Proyección y Alertas, y `padron` de la consulta de intervenciones,
admiten `*` como cero o más caracteres. `0108*` fija el comienzo, `*.N` el final y
`*aceite*motor*` conserva el orden de los fragmentos. `~*` es literal; `%` y `_`
no son comodines SQL. Sin `*`, se conserva el modo anterior, incluido padrón exacto
en Ficha e intervenciones. Los parámetros de selección exacta y las identidades de
las rutas no se reinterpretan. El filtro se aplica antes de total/offset/limit,
manteniendo publicación, otros filtros y paginación. Ver
[DEC-075](../decisions/075-text-search-wildcards.md).

## Consumo de líquidos en Ficha

- `GET /ficha/consumo-liquidos/opciones`: publicación, disponibilidad, cobertura,
  líquidos, unidades y familias; no descarga hechos ni padrones. Admite
  `calculation_id` UUID opcional para fijar una publicación preventiva válida.
  Sin él usa la última del lote actual. Publicación desconocida/no publicada/de
  otro tipo: 404; UUID inválido: 422; sin hechos conserva `available=false`.
- `GET /ficha/consumo-liquidos/ranking`: `calculation_id`, `liquid_id`, `unit`,
  `date_to` (corte de los últimos 15.000 km); `family` repetible,
  `view=comparable|review`, `offset`, `limit` (25 inicial; máximo 100). `query`
  opcional (máximo 100 caracteres) busca padrón/familia con DEC-075 antes de los
  conteos y la página. Conserva posición y referencias calculadas sobre todos
  los pares; no recalcula promedios sobre la selección visual.
  `activity_from` devuelve el inicio del mes anterior a `date_to`. Ranking y
  Por revisar incluyen padrones con recorrido positivo válido entre esas
  fechas. Los puestos del ranking se asignan antes de los filtros visuales.
  `sort=asc` ordena los buses comparables por menor consumo antes de paginar.
  El orden predeterminado es `desc` y las referencias se conservan en ambos.
- `GET /ficha/consumo-liquidos/padrones/{padron}`: misma publicación/identidad/unidad,
  `date_to` y `months=3|6|12` (6 inicial). Cada corte incluye
  `no_distance_in_month` cuando el padrón tiene 0 km en el tramo del mes cubierto
  hasta el corte, sin lecturas inválidas en ese tramo. `consumption` conserva
  la ventana de 15.000 km y sus referencias.
- `GET /ficha/consumo-liquidos/recientes/padrones`: `calculation_id`, `liquid_id`.
  Devuelve padrón y familia de los buses publicados para el líquido.
- `GET /ficha/consumo-liquidos/recientes/ranking`: `calculation_id`, `liquid_id`,
  `days=7|14` (14 inicial), `query` para buscar padrón con DEC-075, y `offset` y
  `limit` (25 inicial, 100 máximo). Ordena por galones netos descendentes y deja
  las cantidades por revisar al final. El puesto es global dentro del período.
- `GET /ficha/consumo-liquidos/recientes/padrones/{padron}`: mismos identificadores,
  `days=7|14` (14 inicial). Devuelve cobertura real y una comparación por día y
  por período en GLN, con referencias de familia y flota y kilómetros del padrón.
  Para las órdenes de un punto, usar la fecha del día como ambos límites de `salidas`.
- `GET /ficha/consumo-liquidos/padrones/{padron}/salidas`: misma publicación/identidad/
  unidad, `date_from`, `date_to`, `offset`, `limit` (máximo 100).

Contratos: `allin_contracts.liquid_consumption`. La tasa usa cantidades y kilómetros
de la ventana completa de 15.000 km, sin extrapolar ventanas parciales. Las respuestas
incluyen `comparison_basis=last_15000_km`, `reference_statistic=mean` y
`window_version=liquid-last-15000-km-mean-v3`. Los días sin registro cuentan como
0 km para las comparaciones. Los registros inválidos y las ventanas con menos de
15.000 km siguen Por revisar. Cada fila conserva `window_start` y
`window_end`; el histórico evalúa ventanas al cierre mensual. La evidencia admite
ventanas mayores a 365 días. `unit` es opcional, admite solo GLN.
Las lecturas incluyen `conversion_version=liquid-volume-us-gallon-v1` y convierten
litros reconocidos a galones US antes de agregar buses y construir referencias.
En los hechos `liquid-consumption-v5-zero-without-outputs`, el alcance se obtiene
de la flota y de los controles de líquidos. Un padrón cubierto por el control y
con ventana completa obtiene 0 GLN cuando falta una salida neta atribuible en
esa ventana. El mínimo se usa para reconocer cambios de mantenimiento.
La evidencia devuelve `original_quantity`, `original_unit` y `quantity` en GLN;
una unidad no convertible produce quantity nula y motivo, sin volumen supuesto.
La referencia familiar exige 4 buses comparables en total. `family_rate.minimum_samples`
indica la cantidad mínima de otros buses para ese padrón y corte, 3 si el padrón es
comparable y 4 si está Por revisar. Flota conserva su mínimo de otros buses configurado.
No se alteran los hechos originales ni otras vistas de Análisis. Los promedios excluyen
el propio bus y se calculan antes de filtrar/paginar. 404: publicación/padrón no
encontrado; 422: identidad, unidad o fechas inválidas; 503: producto pendiente.
Opciones devuelve `available=false` para publicaciones antiguas. La caché acotada
incluye origen inmutable del producto, líquido, unidad y fechas.

## Código exacto en Ficha por componente

`GET /ficha/componentes/detalle` admite `code` opcional, además de componente,
sistema, familias, estados y paginación. Vacío conserva Todos. La respuesta añade
`code_options`, `selected_code`, `code_usage_available` y `items[].code_usage`.
`code_descriptions` relaciona los códigos con sus descripciones ERP del lote de esa
publicación: evidencia resumida de Salidas y, en su ausencia, Maestro. No se consultan
movimientos ERP individuales para mostrar estas etiquetas.
Este último contiene estado (`en_uso`, `reemplazado`, `sin_registro`, `revisar`),
`distance_km`, evidencias `start`/`end` (fecha, OT, km, códigos y procedencia) y `issues`.
Un código no elimina padrones sin antecedente: reciben `sin_registro` sin inventar km.
Estado/familia y los contadores conservan el alcance actual del componente.
Todo procede del mismo `calculation_id`; las lecturas por código son paginadas y no
recorren movimientos originales. Un código ajeno a las opciones publicadas devuelve
422; una publicación anterior sin usos por código devuelve 503 si se solicita `code`.
La consulta sin código sigue disponible para publicaciones anteriores.

## Proposito

Este corte comprueba que appAllin puede leer un lote privado, calcular el estado preventivo, consultar un padron y guardar operaciones sin modificar Excel. La paridad declarada se limita al contrato base de la hoja tecnica `Preventivo`.

## Inicio

Para abrir la aplicacion completa, usar `scripts/start_app.ps1`; ver `../modules/preventivos/interface.md`. Los comandos siguientes son para desarrollo separado de la API.

```powershell
.\scripts\start_local.ps1
uv sync --frozen --all-packages
uv run alembic upgrade head
uv run uvicorn allin_api.main:app --host 127.0.0.1 --port 8002 --reload
```

La documentacion interactiva se abre en `http://127.0.0.1:8002/docs`.

## Importacion

La importacion se ejecuta en el worker porque puede superar el tiempo razonable de una peticion HTTP:

```powershell
uv run allin-worker import-batch .\data\local\sources\batches\<ID_LOTE>
```

El worker valida nombres, tamanos y SHA-256, conserva cada fila con su origen y publica el lote en una unica transaccion. Repetir el comando con un lote ya publicado es idempotente.

El calculo preventivo se publica como una version completa e inmutable:

```powershell
uv run allin-worker calculate-preventivos
```

Cuando la API confirma o anula un MP, agrega un trabajo pendiente. Para procesar el siguiente trabajo:

```powershell
uv run allin-worker run-next
```

El arranque integrado ejecuta `uv run allin-worker work` continuamente. La web consulta el estado de la cola y actualiza los detalles cuando se publica una nueva version del calculo.

## Endpoints disponibles

| Metodo | Ruta | Uso |
|---|---|---|
| `GET` | `/health` | Verifica que la API responda. |
| `GET` | `/preventivos/importaciones` | Lista los lotes y su estado. |
| `GET` | `/preventivos/padrones?query=` | Busca por padron o placa en el ultimo lote publicado. |
| `GET` | `/preventivos/panel` | Lista paginada y filtrada, conteos del lote, familias/estados disponibles y estado de recalculo. |
| `GET` | `/preventivos/padrones/{padron}` | Devuelve flota, estado calculado, kilometraje acumulado e historial Excel/app. |
| `GET` | `/preventivos/padrones/{padron}/plan-mantenimiento` | Devuelve los MP y el paquete activo de la familia para registrar su ejecucion. |
| `POST` | `/preventivos/mantenimientos` | Registra un MP en borrador o confirmado. |
| `PATCH` | `/preventivos/mantenimientos/{id}/estado` | Confirma o anula un MP usando su version vigente. |
| `GET` | `/preventivos/padrones/{padron}/alertas` | Lista alertas calculadas y su ultimo estado operativo. |
| `GET` | `/preventivos/alertas` | Lista todas las alertas del ultimo calculo, incluidas las atendidas. |
| `POST` | `/preventivos/alertas/{id}/acciones` | Registra revision, accion, resolucion o descarte. |
| `GET` | `/preventivos/componentes` | Catalogo, filtros y pendientes con descripcion ERP principal, conteo, ultima fecha y numero de variantes por codigo. |
| `GET` | `/preventivos/componentes/{codigo}` | Evidencia, descripciones observadas en Salidas ERP y correcciones activas de un codigo. |
| `GET` | `/analisis/general` | Indicadores, evolucion, ranking y opciones de filtro sobre movimientos clasificados publicados. |
| `GET` | `/analisis/componentes` | Consumo, cantidades por unidad, evolucion, concentracion y salidas recientes de un Componente Controlado + Sistema. |
| `GET` | `/analisis/vida-historica` | Medianas y muestra publicada por condicion, familia y codigo inicial. |
| `GET` | `/analisis/vida-historica/intervalos` | Evidencia paginada de intervalos validos o excluidos del calculo elegido. |
| `GET` | `/analisis/salidas-repetidas` | Casos publicados, resumen, filtros y detalle de salidas repetidas. |
| `POST` | `/preventivos/componentes/{codigo}/correccion` | Guarda clasificacion, equivalencias y frecuencia familiar opcional. |
| `GET` | `/preventivos/componentes/historial` | Auditoria visible de correcciones. |
| `POST` | `/preventivos/componentes/correcciones/{tipo}/{id}/deshacer` | Desactiva una correccion versionada. |
| `GET` | `/preventivos/componentes/agrupados` | Lista paginada por Componente Controlado. |
| `GET` | `/preventivos/componentes/agrupados/detalle?component=` | Componente, sistema, codigos, evidencia ERP, frecuencias familiares y politica independiente cuando aplica. |
| `POST` | `/preventivos/componentes/agrupados/correccion` | Guarda en una transaccion los datos del componente, sus codigos y la politica fuera del plan. |

## Limite actual

El estado base, el siguiente MP y los kilometros restantes ya tienen paridad con la hoja tecnica `Preventivo`. Las alertas de vencido, corresponde y proximo MP se generan desde ese resultado y conservan sus acciones entre recalculos. Aun faltan cumplimiento, engrase y verificacion de componentes para completar el alcance funcional del piloto.

`/panel` acepta `query`, `family`, `state`, `sort`, `offset` y `limit` (hasta 100). `total` corresponde a los filtros; `fleet_total` y `alert_total` corresponden al lote completo. No se deducen estados desde SQL: se consultan los resultados ya calculados.

### Seleccion multiple en consultas

Los filtros categoricos siguientes aceptan parametros repetidos con el mismo nombre, por
ejemplo `family=FAMILIA%20A&family=FAMILIA%20B`. Una sola entrada sigue siendo compatible.
Se aplica OR dentro de cada parametro y AND entre parametros, antes del conteo y paginacion;
omitir el parametro no restringe esa dimension. Las opciones disponibles mantienen su alcance
previo (lote completo o identidad seleccionada), aunque no haya resultados.

| Consulta | Parametros repetibles |
| --- | --- |
| `/preventivos/panel` | `family`, ademas de `states` y `next_mp` |
| `/preventivos/componentes` | `component`, `system`, `family`, `status` |
| `/preventivos/componentes/agrupados` | `system`, `family` |
| `/ficha/padrones` | `family`, `operational_status` |
| `/ficha/componentes` | `system` |
| `/ficha/componentes/detalle` | `family`, `state` |
| `/ficha/componentes/comparacion` | `family`, `operational_status`, ademas de las identidades y `states` existentes |
| `/analisis/general` | `family`, `system`, `component`, `padron` |
| `/analisis/componentes` | `family`, `padron`, `condition`, `unit` |
| `/analisis/salidas-repetidas` | `family`, `component`, `padron`, `case_type`, `severity` |

Las listas nuevas admiten hasta 500 entradas con el limite previo de longitud por valor;
`status` admite hasta cinco entradas de su catalogo. Los limites existentes de `states`,
`next_mp` e identidades de comparacion se conservan. Valores demasiado largos, listas que
exceden el limite y estados de catalogo invalidos devuelven 422.
Las identidades individuales de ficha o analisis y la familia del plan siguen siendo unicas.
Estos filtros consultan resultados publicados y no requieren migracion ni recalculo.

En la interfaz, Atencion de alertas y Familia de Proyeccion tambien admiten varias opciones;
filtran localmente las respuestas completas de sus consultas actuales. Los desplegables con
mas de diez opciones incluyen busqueda, sin perder las selecciones ocultas por el texto buscado.

### Seleccion multiple de Estado y Proximo MP (DEC-026)

- Nuevos parametros repetibles: `states=vencido&states=proximo&next_mp=MP1&next_mp=MP2`.
- Valores de `states`: `vencido`, `proximo`, `al_dia`, `sin_plan`, `revisar`, `sin_registro`; hasta seis entradas. `next_mp` admite hasta 100 entradas con formato `MP` seguido de digitos. Valores invalidos devuelven 422; MP valido pero ausente devuelve cero resultados, no se ignora.
- OR dentro de cada lista; AND entre ambas y con busqueda/familia. Omitir una lista no restringe esa dimension. Las condiciones se aplican antes del conteo y paginacion.
- `state` conserva su semantica anterior de etiqueta exacta. Combinar `state` con `states` es ambiguo y devuelve 422. Puede combinarse con `next_mp`.
- Respuesta: `state_options` contiene los seis valores/etiquetas; `next_mps` contiene los MP disponibles del calculo completo, sin restringir por los otros filtros y ordenados numericamente. `states` conserva las etiquetas originales por compatibilidad.
- `allin_core/preventive_filters.py` resuelve las categorias sobre las etiquetas publicadas. `Corresponde MP` pertenece al filtro Vencido por decision explicita del usuario. Inoperativo, desconocidos y sin calculo no se reclasifican. Las etiquetas originales de `VehicleSummary` permanecen intactas.

### Orden del panel (DEC-027)

- `sort` admite `padron_asc` (predeterminado), `padron_desc`, `priority`, `remaining_asc` y `remaining_desc`. Un valor desconocido devuelve 422.
- El orden se aplica al resultado filtrado completo antes de `offset` y `limit`; por eso Vencido primero no se limita a la pagina visible. Los kilometros ausentes quedan al final.
- `priority` usa las categorias definidas por el nucleo: Vencido, Proximo, Revisar, Sin registro, Sin plan, Al dia y finalmente valores no clasificados. Dentro de cada grupo ordena por km restantes ascendentes y padron.
- La respuesta incluye `sort_options`, con valores y etiquetas para la interfaz. No hay escrituras, recalculo ni cambio de estados.
- No se recalculan kilometrajes ni estados dentro de HTTP, no cambia el esquema y estas consultas no crean auditoria, trabajos ni operaciones.

Cada elemento del historial devuelve `version` y `allowed_statuses`. En datos Excel esos campos son `null` y `[]`. En registros de la app las transiciones proceden de la politica existente de `allin_core`; la interfaz no las reimplementa.

### Lista de ejecucion al registrar MP (DEC-028)

- `GET /padrones/{padron}/plan-mantenimiento?maintenance_type=MP2` devuelve lote, familia, MP disponibles, todas las filas activas, grupos de repuestos por actividad exacta y trabajos independientes. Sin parametro elige el proximo MP calculado cuando pertenece al plan.
- `POST /mantenimientos` admite `execution_items`, con `source_row`, `completed` y `observation`. Omitir la lista significa aceptar el valor predeterminado de todas las filas realizadas, para compatibilidad.
- `POST /mantenimientos` no recibe kilometraje para registros nuevos y su estado predeterminado es `confirmed`. Guarda la fecha; el worker espera una lectura importada exactamente para ese padron y dia antes de usar el MP como ancla preventiva o cambio de componente.
- El backend reconstruye el paquete desde las filas importadas y rechaza listas incompletas, repetidas, obsoletas o elementos no realizados sin observacion. Nombres, codigos, actividades y cantidades se copian del servidor.
- La respuesta y el historial incluyen la fotografia guardada. La migracion `0005_ejecucion_plan_mp` agrega la tabla operativa y las referencias de lote/familia; `0006_mp_fecha_sin_kilometraje` permite que el kilometraje operativo quede vacio. Ninguna cambia las tablas importadas.
- Al recalcular, `component-progress-v3` puede usar un cambio confirmado/realizado como evidencia `app_confirmation`. Inspecciones, pendientes, no realizados, borradores y anulados no se usan como cambios de componente.

## Ficha tecnica y compatibilidad

Las rutas `/ficha/catalogo-tecnico`, `/ficha/padrones/{padron}/datos-tecnicos` y
`/preventivos/componentes/compatibilidades` incorporan catalogos, correcciones por
atributo, restauracion, declaraciones, guardado atomico por lote y simulacion de un
codigo sin escrituras. Las ediciones usan versiones optimistas y devuelven 409 ante
concurrencia. Las respuestas distinguen configuracion actual y calculo publicado del
lote vigente. Ver rutas, filtros y estados en el
[contrato](../modules/technical-compatibility.md).

## Carga de Excel desde la web

El prefijo `/preventivos/importaciones/excel` implementa creacion de cargas, envio de archivos, revision asincrona, consulta del informe, confirmacion y descarte. Ver [importacion de Excel](../modules/preventivos/excel-imports.md) para contratos, estados y limites. El comando `import-batch` se conserva para soporte; el usuario puede actualizar las fuentes sin terminal.

## Detalle del proximo MP

`GET /preventivos/padrones/{padron}` incluye `next_maintenance_package`: grupos `changes`, `tasks` y `pending`, mensajes, cantidades tipadas y procedencia. Pertenece al mismo calculo publicado del estado preventivo. En ejecuciones antiguas es `null` hasta recalcular. Ver `../modules/preventivos/next-maintenance.md`.
El paquete añade `code_descriptions`, un mapa de códigos previstos y registrados a
sus descripciones, resuelto desde el lote de la publicación solicitada mediante la
misma preferencia ERP/Maestro de Ficha. Un código desconocido se omite del mapa.
Programación consulta las cinco salidas del bus/componente/sistema bajo demanda con
`GET /ficha/padrones/{padron}/ultimas-salidas`, usando el `calculation_id` del paquete,
sin restringir al código previsto del plan.


La ampliacion `component-progress-v2` agrega corte, ultima lectura, grupos de inspecciones y `progress` nullable por repuesto (frecuencia, recorrido, porcentaje, motivo y ultimo registro). La API devuelve el snapshot del worker; no calcula esas reglas en HTTP. Admite snapshots anteriores y evidencia ERP o confirmada en la app. La procedencia permanece interna aunque este bloque visual no la muestre.

`component-progress-v3` y `vehicle-sheet-v3` agregan la condicion compartida de DEC-058:
`.R/.U` Reparado, otros codigos presentes Nuevo y prevalencia Reparado en eventos multicodigo.
Las condiciones nuevas se publican mediante recalculo; snapshots antiguos conservan sus datos.

## Gestion de componentes

La API presenta el catalogo construido por `allin_core` y guarda operaciones separadas.
No interpreta clasificaciones en SQL ni recalcula dentro de HTTP. Una correccion valida
crea un trabajo persistente para que el worker aplique la vista efectiva. Contrato completo
en `../modules/components.md`.

El detalle devuelve `erp_descriptions`, agrupado por `allin_core`: descripcion, cantidad de
movimientos y ultima fecha observada para el codigo en las Salidas ERP del lote publicado.
Es evidencia de consulta y nunca una clasificacion automatica.

`GET /preventivos/componentes/planes` devuelve el contenido del plan por familia. Cada fila
de componente incluye `activity_role`: `change`, `review` u `other`, calculado por
`allin_core`. Cada fila incluye `parts`, con codigo ERP principal del plan y
`associated_codes` como sustitutos propuestos desde el componente efectivo o como sustitutos
guardados para ese codigo. `substitution_version` permite editar con concurrencia optimista.
La web agrupa por actividad y conserva todos sus componentes en el detalle.

`POST /preventivos/componentes/planes/sustitutos` recibe `primary_code`,
`substitute_codes` y `expected_version`. Guarda una lista explicita, incluso vacia, por
codigo principal; valida duplicados y el codigo del plan, versiona y audita. No cambia la
clasificacion general ni solicita un recalculo: el registro aun no interviene en los calculos.

DEC-033 agrega una proyeccion agrupada sobre las mismas reglas efectivas. Su escritura
recibe el conjunto esperado de codigos y versiones para detectar cambios simultaneos,
valida que cada codigo exista, audita las correcciones y crea un solo trabajo de recalculo.
Un codigo quitado queda explicitamente sin clasificar; los payload importados permanecen
inmutables.

DEC-045 amplia esa escritura con `independent_policy` para componentes fuera del plan. El
objeto contiene frecuencia base, banderas de variacion, excepciones de frecuencia y familias
validas por codigo. La API rechaza aplicarlo a un componente que participa en el plan, valida
el conjunto completo, audita el cambio y solicita un recalculo.

DEC-040 agrega dos escrituras operativas para la secuencia: `POST
/preventivos/componentes/planes/secuencia/intervalo` guarda el kilometraje vigente de un
tramo y `POST /preventivos/componentes/planes/secuencia/intervalo/restaurar` vuelve al valor
importado. Ambas validan familia, MP actual, MP siguiente y version, exigen motivo, auditan y
crean un `recalculation_job`; ninguna modifica `import_source_rows` ni los Excel.

## Vida historica de componentes

- `GET /analisis/vida-historica`: selector de componente + sistema y estadísticas
  publicadas por familia/código/condición.
  Omite ambos parámetros para listar opciones. Envía `system=` de forma explícita
  para consultar la identidad de un componente publicado sin sistema.
  Admite `calculation_id` UUID opcional para fijar la publicación preventiva: debe
  estar publicada y ser de tipo `preventive_status` (404 en otro caso; UUID inválido,
  422). Sin el parámetro conserva la última publicación del lote actual. Tanto el
  resumen como los intervalos siguen el origen inmutable del producto `historical`
  si fue reutilizado; la respuesta conserva el UUID de la publicación solicitada.
  Parámetros opcionales: `family`, `code`, `condition`
  (`GLOBAL`, `NUEVO`, `REPARADO`, `GENERAL`, `NO RESUELTA`), `group_by`
  (`family`, `code`, `family_code`; por defecto `family`), `offset` y `limit` (1–100, inicialmente 30).
  Los grupos se ordenan por mayor numero de intervalos validos y solo se listan si tienen
  al menos un intervalo completo, valido o excluido.
  `historical-life-v5` usa Global/Nuevo/Reparado en la interfaz. Los resumenes publican
  `metric_kind` (`observed_life` o `output_interval`) para distinguir vida observada del
  intervalo entre salidas cuando hay familias de liquidos; contratos anteriores usan
  `observed_life` por defecto. `GENERAL` y `NO RESUELTA`
  se mantienen en el contrato para compatibilidad; la ausencia de `.N` ya no es una exclusion.
  Cada dimension recibe una seleccion. Devuelve resumen, comparacion por condicion,
  grupos paginados, opciones, muestra minima, fecha de corte y calculo publicado.
  Cada resumen incluye `quantity_rates` por unidad (`unit`, `total_quantity`,
  `total_distance_km`, `intervals`, `affected_vehicles`, `rate_per_15000_km`) y
  `quantity_missing_intervals`. La tasa es nula con menos de la muestra minima.
  Los snapshots sin cantidades devuelven lista vacia y cero por defecto. Snapshots v4
  conservan su campo original por 1.000 km en persistencia; requieren recalculo para
  publicar `rate_per_15000_km`, cuyo valor por defecto es nulo.
- `GET /analisis/vida-historica/intervalos`: requiere `calculation_id`, `component` y `system`.
  El sistema puede ser una cadena vacía si esa es la identidad publicada.
  Admite familia, codigo, condicion, `valid` y paginacion (1–100, inicialmente 20).
  Devuelve evidencia de ambos eventos, km del intervalo y motivo de exclusion. Un calculo
  no publicado devuelve 404; un calculo anterior publicado sigue siendo consultable para
  conservar el contexto de un detalle abierto.
  `quantity_applicable` indica si es un intervalo de liquido; `start_quantities` conserva
  unidad, cantidad e `issue` de la salida inicial, sin conversiones. Por compatibilidad,
  snapshots anteriores devuelven `false` y lista vacia. Un `issue` de cantidad no invalida
  la mediana del intervalo, pero impide que esa cantidad participe en la tasa.

Ambos son de solo lectura; la API no calcula estadisticas. La ausencia del marcador de
Vida historica en el ultimo calculo devuelve 503. Al desplegar esta version se debe aplicar
`0017_vida_historica` y publicar un recalculo con el worker.

## Proyeccion

- `GET /proyeccion/preventiva`: devuelve la proyección publicada `preventive-projection-v2` del cálculo preventivo solicitado o vigente: siguiente MP, fecha estimada y necesidades con producto seleccionado por historial compatible, evidencia y demanda agregada por código/unidad. El horizonte se conserva en 90 días.

La ruta es de solo lectura. Si todavia no existe un snapshot publicado responde 503. La selección exige código `.N` activo, clasificación inequívoca y compatibilidad confirmada con el padrón destinatario. Si no hay candidato, la necesidad no recupera automáticamente el código del plan. Las cantidades con unidad no verificable permanecen por resolver; los costos conocidos pueden ser parciales.

## Ficha

- `GET /ficha/padrones`: lista paginada de vehiculos, con `query` por padron exacto (ignora espacios exteriores, no busca por placa ni por fragmentos),
  filtros de familia y estado operativo, identidad y cantidad de componentes por atender.
- `GET /ficha/padrones/{padron}`: identidad, estado preventivo publicado y
  `vehicle-sheet-v3` tipado; los snapshots `vehicle-sheet-v1/v2` anteriores siguen siendo legibles.
- `GET /ficha/padrones/{padron}/salidas-bajo-minimo`: exige `calculation_id` publicado
  preventivo y `component`; admite `system`, `offset` y `limit` (10 por defecto, máximo 100).
  Devuelve grupos netos rechazados por cantidad, fecha/OT/código/descripción, unidades,
  mínimo aplicado y filas de origen. Incluye total, lote, publicación y `available`:
  falso en publicaciones anteriores sin evidencia preparada, distinto de cero movimientos.
  No reevalúa reglas operativas actuales ni mezcla publicaciones.
- `GET /ficha/componentes`: lista paginada de Componentes Controlados agrupados por
  sistema, con conteos de padrones, atencion, estados y rango de frecuencias publicadas.
- `GET /ficha/componentes/detalle`: padrones del componente y sistema elegidos, con
  filtros de familia y estado y el progreso publicado de cada vehiculo.
- `GET /ficha/componentes/comparacion`: recibe pares repetidos `component`/`system`,
  situaciones `states`, familia, estado operativo, orden y paginacion; devuelve el ranking
  combinado de padrones y el desglose de los componentes relacionados.

La comparación acepta además `calculation_id` opcional: fija una publicación
preventiva válida o responde 404, conservando el último cálculo como valor
predeterminado al omitirlo. `code_descriptions` añade las descripciones de los
códigos de evidencia de la página, consultadas conjuntamente en el lote fijado.
No se descargan movimientos ERP por bus ni se alteran los criterios del ranking.

Los endpoints son de solo lectura. Salidas bajo mínimo fija la publicación explícita;
las consultas que admiten `calculation_id` conservan su último lote/cálculo como
valor predeterminado cuando se omite. No leen
Excel, no crean auditoria y no reconstruyen estados o recorridos dentro de HTTP. El worker
publica la Ficha mediante `0008_ficha_vehiculo`. Contrato y limites en `../modules/ficha.md`.

La comparacion acepta de uno a veinte pares y exige la misma cantidad de `component` y
`system`. `states` admite `vencido`, `proximo` y `revisar`; al omitirlo usa Vencido.
`sort` admite `priority`, `percent_desc`, `overdue_km_desc` y `padron_asc`. El nucleo
incluye un padron si al menos un componente seleccionado coincide con las situaciones y
ordena el conjunto completo antes de paginar. La ruta no escribe, no consulta Excel y no
crea trabajos.

En `POST /preventivos/componentes/agrupados/correccion`, el campo opcional
`expected_output_quota_versions` es un mapa familia -> version del conjunto completo de
reglas de consumo visto al abrir el formulario. Si no coincide con el conjunto actual,
la operacion devuelve 409, incluidas eliminaciones y altas concurrentes. La nueva
interfaz lo envia tambien cuando modifica codigos o frecuencias, junto a las politicas
de consumo que debe conservar. Omitirlo mantiene compatibilidad con clientes anteriores.


### Variantes de Componentes

El panel `GET /preventivos/componentes/compatibilidades` incluye `variants` con identidad,
nombre, componente/sistema, alternativas, exclusiones del sujeto, estado y versiones.
Las politicas incluyen `variant_id`, `variant_name`, `variant_version`, `inherit_variant`,
`own_alternatives` y `own_active`; alternatives/active son los valores efectivos.

- `POST /preventivos/componentes/compatibilidades/variantes`: crear nombre y regla compartida.
- `PUT /preventivos/componentes/compatibilidades/variantes/{id}`: editar/renombrar con expected_version.
- Ambos aceptan `assignments[{code, expected_version}]` para asociacion explicita atomica.
  Sin assignments, editar la variante no cambia modos ni reglas propias de sus miembros.
- Guardar una declaracion admite variant_id, inherit_variant y variant_expected_version.
  Simular una declaracion heredada usa la variante persistida y comprueba su version.
- La correccion agrupada admite `variant_assignments` con codigo, variant_id,
  variant_expected_version y expected_version de politica. Clasificacion y asignacion
  se guardan juntas; el codigo debe pertenecer al conjunto final.

Version obsoleta: 409. Variante de otro sujeto, nombre duplicado o codigo ajeno: 422.
Toda escritura operativa se audita y solicita publicacion al worker.


### Estado de uso de codigo ERP

`PATCH /preventivos/componentes/{code}/estado` acepta active (booleano), expected_version
(null sin operacion previa) y reason opcional. Devuelve ComponentDetailRead con
item.is_active y item.activity_version. Un codigo desconocido devuelve 404; version
obsoleta, 409. La operacion es auditada e inmediata y no encola calculos. No-op con
version vigente conserva version y auditoria.

`GET /preventivos/componentes` acepta activity=active (predeterminado), inactive o all;
filtra antes de paginar. Los detalles de codigo y componente incluyen inactivos para
conservar su clasificacion al guardar otras propiedades. Historial incorpora code_state.
Los repuestos de planes incluyen is_active e inactive_associated_codes, sin retirar
referencias. El panel de compatibilidad excluye inactivos de candidates, conserva
politicas/resultados y separa estado de uso del estado tecnico de compatibilidad.

El catalogo de GET /preventivos/componentes y su detalle incluye los codigos
exclusivos de Salidas del ultimo lote publicado. Aparecen con status=unclassified
y evidencia ERP, sin componente/sistema inferidos, y aceptan las correcciones y
cambios de estado existentes. No hay que importarlos a Maestro ni dar un alta por HTTP.


### Palabras clave de variante

- PUT /preventivos/componentes/compatibilidades/variantes/{id}/palabras-clave recibe
  patterns y expected_version; devuelve variant_id, patterns normalizados/deduplicados
  y version. Maximo 20 patrones de 200 caracteres; [] desactiva sugerencias. No-op no
  agrega version/auditoria. Configuracion desconocida: 404; version obsoleta: 409.
- GET /preventivos/componentes/compatibilidades/variantes/{id}/sugerencias consulta
  patrones guardados. POST en la misma ruta previsualiza patterns sin escribir.
  Aceptan offset/limit y devuelven items, total, patrones, versiones y batch_key.
  Cada item contiene matches (patron/descripcion/fuente), otras variantes coincidentes,
  classification_version y policy_version. Activos Sin clasificar exclusivamente.
- Las variantes del panel de compatibilidad incluyen keywords, keyword_version y
  suggestion_count. Los conteos se calculan en conjunto con una proyeccion de
  descripciones distintas; no se consultan movimientos completos por variante.
- La correccion agrupada admite require_unclassified_codes y expected_batch_key.
  En ese modo solo se permite anadir esos codigos al mismo componente, sin retirar
  otros, sin renombrar y sin cambiar los sistemas de miembros/sujetos existentes.
  Se exige que sigan sin clasificar y se comprueban sus versiones adicionales. Los
  variant_assignments existentes guardan pertenencia y herencia en la misma transaccion.

Keywords tienen auditoria variant_keywords propia y no solicitan publicaciones. La
asociacion explicita usa el flujo de clasificacion existente y sus trabajos del worker.

### Mesa de Componentes (DEC-067)

Prefijo `/preventivos/componentes/mesa`, registrado antes del detalle generico de codigo:

| Metodo y ruta | Contrato |
| --- | --- |
| GET `/` | component y system identifican el sujeto. view=suggested/all/discarded, query, offset y limit filtran Sin clasificar. Devuelve ajustes versionados, sugerencias unificadas y destinos, frecuencias resueltas y respaldo anterior. |
| PATCH `/configuracion` | Accion keywords, dismiss, frequency o compatibility con expected_version de ajustes. Frecuencia usa alcance componente, variante o codigo; null restaura herencia. |
| POST `/mover` | Codigo, variante destino o null, version de politica y de variante; conserva las excepciones propias del codigo. |
| POST `/variantes/{id}/eliminar` | expected_version de variante y versiones del conjunto de politicas asociadas; devuelve los codigos al componente sin borrar estado ni excepciones propias. |
| PUT `/consumo` | Control general pieces/installed_units/liquid, parametros pertinentes y expected_quota_versions. Conserva ajustes de frecuencia; audita el control general y sus proyecciones por familia. |
| GET `/salidas` | Ultimas salidas reales del componente en el calculo publicado del lote actual. |

Los ajustes se vinculan a la identidad estable del sujeto, con actor, version y auditoria.
La mesa incluye publication para el calculo preventivo; el indicador de la interfaz
combina ese estado con la publicacion independiente de compatibilidad y consulta
periodicamente solo mientras hay trabajo pendiente o en curso.
Version obsoleta devuelve 409. Las mutaciones validan pertenencia y lote; palabras clave
y descartes no solicitan recalculo. Frecuencia y consumo solicitan publicacion preventiva;
compatibilidad usa su trabajo independiente. La simulacion reutiliza el evaluador del worker.

Un codigo que hereda compatibilidad general sin politica materializada puede aparecer en
compatibilidades con version=0, inherited_component=true y component_alternatives. Crear
una excepcion propia envia expected_version=null; 0 no es una version persistida. La
simulacion acepta inherit_component=true para probar la herencia guardada; un borrador
vacio sin ese indicador previsualiza Sin regla definida. La opcion Electrico se representa
por una alternativa de combustible ELECTRICO, sin exclusion automatica.

Las frecuencias actuales se resuelven codigo > variante > componente; los valores anteriores
por familia son respaldo de configuraciones no sustituidas. El editor ERP enlaza a la mesa
con frequencyCode y no escribe una segunda frecuencia por familia desde ese detalle.


## Consultas progresivas y publicaciones (DEC-068)

Lecturas aditivas; los endpoints anteriores conservan su contrato:

- `GET /preventivos/componentes/mesa/configuracion?component=...&system=...`: ajustes,
  frecuencias resueltas, identidad y publicación; no consulta pendientes.
- `GET /preventivos/componentes/mesa/bandeja`: mismo alcance, `query`, `view` con
  suggested/all/discarded, offset/limit (25, máximo 100). No reconstruye el detalle.
- `GET /preventivos/componentes/compatibilidades/configuracion`: declaraciones/variantes.
- `GET /preventivos/componentes/compatibilidades/resultados`: filtros y páginas explicadas.
- `GET /preventivos/componentes/compatibilidades/propuestas`: revisión de aceites bajo demanda.
- `GET /preventivos/publicaciones/estado`: publicaciones, revisiones, importación y actividad.
- `GET /preventivos/publicaciones/{calculation_id}/productos`: firma de entradas y orígenes.
- `GET /proyeccion/preventiva/resumen`: totales globales, familias y cálculo vigente; admite `calculation_id` para fijar la publicación.
- `GET /proyeccion/preventiva/vehiculos?calculation_id=...`: páginas sin líneas, `view`
  upcoming/review, `family` repetible, `query`, offset/limit (25, máximo 100).
- `GET /proyeccion/preventiva/vehiculos/{padron}?calculation_id=...`: vehículo y página de
  repuestos (50, máximo 100), conservando orden original.
- `GET /proyeccion/preventiva/demanda?calculation_id=...&period_days=30|60|90`: demanda global paginada (50/100), agrupada después de filtrar necesidades por período.
- `GET /proyeccion/preventiva/demanda/necesidades?calculation_id=...&period_days=...&code=...&unit=...`: desglose paginado de necesidades y evidencia de selección.
- `GET /proyeccion/preventiva/demanda/por-resolver?calculation_id=...&period_days=...`: necesidades sin candidato o con cantidad/unidad sin resolver.

Los endpoints de demanda aceptan períodos 30/60/90 dentro del horizonte publicado de 90 días. Las páginas de Proyección requieren el cálculo explícito. Otro cálculo publicado
permanece consultable; uno inexistente/no publicado devuelve 404. Los filtros de
vehículos no alteran indicadores ni demanda global. La configuración guardada mantiene
su versión optimista independiente de las páginas y del cálculo publicado.

Respuestas HTTP incorporan X-Request-ID y Server-Timing. GET utiliza un límite SQL local
por transacción de 15 s; el cliente combina cancelación y timeout de 20 s. El worker
mantiene sus propios límites. Se conserva la ausencia de reintentos de escrituras.

### Mínimos de cambio

- `GET /preventivos/componentes/mesa/cantidades-minimas?component=...&system=...`: lote
  e ítems por código, cantidad efectiva/importadas, unidades, origen, valor heredado,
  variante actual y versión. Añade `general`, `variants` y `settings_version`.
- `PUT /preventivos/componentes/mesa/cantidades-minimas`: componente/sistema, `scope`
  component/variant/code (code predeterminado), `quantity`, `expected_version`,
  `expected_batch_key` y motivo opcional. code requiere código; variant requiere
  `variant_id` y `variant_expected_version`. La versión esperada corresponde al ajuste
  propio del código o a settings_version para general/variante. Cantidad null quita
  únicamente ese ajuste y vuelve a heredar. 409 por lote/asociación/versión obsoletos.
  Devuelve la misma lectura; conservar clientes anteriores con scope code.

Las operaciones se auditan como component_minimum_quantity y encolan solo preventive_status.

### Excepciones técnicas de frecuencia (DEC-071 y DEC-091)

GET /preventivos/componentes/mesa/configuracion incluye `settings.frequency_exceptions`,
un diccionario con reglas `{id, conditions, frequency_km}` agrupadas bajo `component`
para la frecuencia general o bajo el ID de cada variante.
conditions usa los atributos/IDs del catálogo técnico de compatibilidad.

PATCH /preventivos/componentes/mesa/configuracion acepta action=frequency_exceptions,
scope=component o variant, componente/sistema, expected_version y frequency_exceptions.
Enviar la lista completa del alcance elegido o una lista vacía para retirarlas. El
alcance de variante exige variant_id y variant_expected_version. Cada regla exige UUID,
1–15 condiciones técnicas con atributos distintos,
kilometraje positivo hasta 10.000.000; máximo 100 reglas. Valida pertenencia, catálogo y
solapamientos, audita y encola en una transacción. 409 por versión obsoleta; 422 por
configuración inválida. No modifica las frecuencias de otros niveles.

POST /preventivos/componentes/mesa/frecuencias/simular acepta los mismos datos más
code, offset y limit (25, máximo 100). Devuelve items con padrón, km/origen/motivo,
total, paginación, lote y versión, sin guardar. Exige asociación vigente del código.
La configuración sin perfil describe la base; simulación/publicación v5 resuelven
la excepción por vehículo.

### Plan del componente por familia y MP (DEC-091)

GET `/preventivos/componentes/mesa/plan` requiere `component` y `system`. Los parámetros
`family` y `maintenance_type` permiten consultar otro alcance. La respuesta incluye los
MP y sus versiones de la familia, las actividades disponibles y las filas del MP
seleccionado con su origen y estado de inclusión.

PUT en la misma ruta pide `component`, `system`, `family`, `maintenance_type`, `included`,
`expected_batch_key` y `expected_version`. Sin `items`, cambia la inclusión de ese MP.
Para asociar actividades, `items` contiene `activity`, `activity_type`, `activity_source`
(`existing` o `new`), `code`, `quantity` para cambios y `unit` opcional. Se pueden enviar
MP adicionales de la misma familia en `additional_mp_versions`. Un conflicto de lote o
versión devuelve 409 y deja toda la operación pendiente de revisión. El guardado audita
cada MP y encola el recálculo una vez.
# Acceso en oficina (DEC-072)

Con ALLIN_AUTH_ENABLED=true, las consultas requieren sesion. POST `/auth/login`,
POST `/auth/logout`, GET `/auth/me` y POST `/auth/password` administran la sesion;
las escrituras llevan Origin y X-Allin-CSRF. El rol viewer recibe 403 en todas
las escrituras de negocio, incluidas llamadas HTTP directas. El actor autenticado
se conserva en auditoria. La administracion de cuentas se realiza localmente.

1.1.1 admite el HTTP existente solo con ALLIN_ALLOW_OFFICE_HTTP=true, origen HTTP
y cookie no Secure, manteniendo autenticación, origen y CSRF. Las instalaciones
nuevas mantienen HTTPS/cookie Secure y la excepción está desactivada por defecto.

GET `/system/version` y `/system/sources` informan version y frescura sin rutas ni
secretos. GET `/system/ingestions`, GET `/system/capacity` y POST
`/system/ingestions/{capture_id}/retry` requieren administrador. Reintentar carga
no vuelve a ejecutar extracciones ni correos; un lote listo con advertencias se
revisa en el flujo existente de importaciones. Los contratos de negocio se conservan.


### Intervenciones y campañas (DEC-073)

`GET /ficha/intervenciones/opciones` conserva `vehicles` y `components` con el par
exacto componente/sistema. `codes` contiene solo códigos activos y el campo aditivo
`products` aporta `{code, description}` de esos mismos códigos. Las descripciones
proceden de la evidencia ERP preparada o Maestro del mismo lote, en lectura agrupada.
No se elimina un componente por no tener productos activos: el código instalado es
opcional. El guardado de trabajo/campaña y su ejecución rechazan un código retirado
con 422; el historial y los reintentos idempotentes guardados conservan su contenido.

Base `/ficha/intervenciones`: GET opciones, GET referencias/{padron}, GET/POST campanas,
PUT campanas/{id}, GET historial (padron/offset/limit), POST ejecución y
POST {id}/anular. Contratos: `allin_contracts.interventions`. Ejecución atómica con
request_id UUID idempotente, campaign_version, vehicles (padrón/fecha/km), items
(condición new/repair, código opcional, vida opcional, notas). Nuevo 100 %, reparación
50 % por defecto, sin vida válida devuelve 422. Conflictos de versión/petición, 409.
Anular exige expected_version y motivo. Escribe auditoría y encola preventive_status;
no crea salidas ERP ni materializa cálculos dentro de HTTP.

El historial admite también `query` (búsqueda DEC-075 sobre padrón, componente,
sistema, código, observaciones y campaña), `component`/`system` exactos,
`condition=new|repair`, `status=all|active|voided` y `date_from`/`date_to` inclusivas.
Sin filtros nuevos conserva el alcance anterior. Devuelve además `total`, `offset`,
`limit` y opciones globales `components` por par componente/sistema. Todos los filtros
se aplican antes del conteo/página. Fechas invertidas o enums inválidos devuelven 422.
`GET /ficha/intervenciones/registros/{uuid}` lee un trabajo actual con su versión,
incluidos anulados: UUID inválido 422 y registro inexistente 404. Ambos lectores son
de solo lectura y no dependen de la publicación preventiva visible.

Lectores aditivos de Campañas, bajo `/ficha/intervenciones`:

- `GET /campanas/lista?query=&offset=0&limit=25`: nombre/observaciones con DEC-075,
  conteo antes de paginar, componentes de la plantilla, buses distintos con historia,
  cantidad de registros activos y fecha del último registro (incluye anulados).
- `GET /campanas/{uuid}`: plantilla actual, conteos y descripciones agrupadas de
  códigos de la definición. No modifica las descripciones de trabajos históricos.
- `GET /campanas/{uuid}/buses?query=&offset=0&limit=25`: solo buses con registros,
  busca padrón con `*`; compara presencia de componentes/sistema/condición de la
  definición actual frente a registros activos mediante `allin_core.campaigns`.
- `GET /campanas/{uuid}/buses/{padron}`: mismo resumen y cobertura con último
  registro vigente de cada trabajo. Sin historia en esa campaña: 404.
- El GET del historial admite `campaign_id` UUID exacto, antes de filtrar/paginar.
  UUID inválido: 422; campaña inexistente: 404. Sin parámetro conserva su alcance.

Los límites de página son 1–100; desplazamientos negativos devuelven 422. El lector
clásico `GET /campanas` conserva su array. No se escribe, audita ni encola al consultar.
La cobertura indica presencia, no cumplimiento de cantidades ni asignación de buses.

DEC-076 retira `WorkspaceChange.action=family_frequency`: se rechaza con 422 sin
escrituras. Los lectores conservan `settings.family_frequencies={}` por compatibilidad
y el núcleo ignora contenidos antiguos de esa capa. Las excepciones técnicas nuevas
rechazan condiciones con `attribute=family`; no cambia la compatibilidad. Los ajustes
actuales usan `frequency` para componente, variante o código, y `frequency_exceptions`
para características técnicas distintas de familia.


`GET /ficha/intervenciones/frecuencias` recibe component y system, code opcional y hasta
100 parámetros padron. Devuelve base_frequency_km, new_km y repair_km por padrón y
calculation_id. No escribe ni encola trabajos; comparte contexto/resolutor con POST de
registro y agrupa la lectura de fichas. Una frecuencia desconocida conserva valores null.
El sistema puede ser vacío cuando el catálogo identifica así al componente; se valida
el par exacto contra el catálogo tanto en previsualización como al guardar.

Los ítems de campañas/intervenciones admiten quantity (entero de 1 a 1.000.000,
predeterminado 1). Se conserva por trabajo y padrón, en auditoría e historial,
independiente de life_km y de cantidades ERP. La migración 0036 añade la columna
tipada con restricción y valor 1 para operaciones anteriores. Se mantienen los
reintentos idempotentes de solicitudes anteriores que no incluían quantity.

`GET /ficha/intervenciones/kilometraje?padron=...&performed_on=YYYY-MM-DD`
devuelve batch_key, padron, performed_on, odometer_km, reading_date y exact_date.
Agrega recorridos de import_odometer_readings hasta la fecha inclusiva con el
índice por lote/padrón/fecha. El núcleo valida la referencia, sin extrapolar ni
tomar lecturas futuras. Sin lectura válida devuelve valores null, no cero.
Es solo lectura; el valor elegido o editado se guarda con la intervención.

El catálogo efectivo de `/preventivos/componentes` interpreta la etiqueta reservada
«PENDIENTE DE CLASIFICAR» como Sin clasificar, conservando imported_component e
imported_system. La misma resolución alimenta agrupados y bandejas. La colección
observa todos los códigos no vacíos del histórico de Salidas del lote publicado,
mediante resumen ERP o respaldo de códigos distintos; no aplica filtro de último año.
Un lote nuevo invalida la clave de caché y añade los códigos sin asignación a Sin
clasificar automáticamente, sin cambiar clasificaciones operativas existentes.

`GET /ficha/componentes/comparacion` admite scope=manual (predeterminado, conserva
hasta 20 pares component/system) o scope=preventive_plan (sin pares explícitos).
Este último selecciona todos los pares del índice publicado con padrones en plan;
el núcleo deduplica identidades y mantiene el cálculo y orden de comparación.
selection_count refleja el total seleccionado y los filtros de buses no cambian
esa selección. Publicaciones antiguas usan el índice construido de sus propias
fichas. La lectura preparada recupera las fichas de todos los componentes en una
consulta por rangos, sin una consulta adicional por componente.

`GET /preventivos/componentes` y su detalle revisan estado/avisos con configuración
operativa actual. Añaden frequency_state (uniform, variable, missing, undefined),
frequency_min_km y frequency_max_km. El detalle incluye current_configuration:
frecuencia y procedencia, variante, alternativas/exclusiones con etiquetas, versiones
de declaración/variante, conteos de compatibilidad y frecuencias por familia, batch_key
y revisiones de catálogo/frecuencia/compatibilidad/técnica. No es una publicación del
worker: usa las correcciones vigentes de la app. `plan_usages` conserva su evidencia
de origen y no determina un pendiente si la frecuencia actual ya lo resuelve.
La caché se invalida ante cambios de esos cuatro dominios; un cambio concurrente
durante la preparación devuelve 409. No se modifican contratos históricos de Ficha.


## Alertas severas

GET `/alertas/resumen` devuelve publicación, contadores, cobertura y opciones.
Admite `calculation_id` opcional para una publicación fija de tipo
`operational_alerts`: UUID mal formado devuelve 422 y publicación inexistente,
no publicada o de otro tipo devuelve 404, sin sustituirla por la última.
Sin parámetro conserva la resolución vigente por último lote publicado. Los
contadores siguen correspondiendo a los casos por atender de toda esa publicación,
incluyendo el estado operativo actual de atención. GET
`/alertas` exige calculation_id y admite view=active|attended|history, kind, subject_id,
query, target=mp|component, offset y limit (25 inicial, máximo 100). GET `/alertas/{id}`
y `/alertas/{id}/evidencia` fijan la misma publicación. La evidencia pagina 50 elementos.
POST `/alertas/{id}/acciones` exige expected_version, calculation_id, status y motivo
para resolved/dismissed; una versión/publicación obsoleta devuelve 409 sin reintento.

GET/PUT `/alertas/configuracion` y PUT `/alertas/configuracion/componentes/{id}` usan
expected_version y simulation_id. thresholds=null restaura solo el componente.
POST `/alertas/configuracion/simular` devuelve 202 e id; GET
`/alertas/configuracion/simular/{id}` devuelve pending/completed/failed y conteos,
altas y bajas previstas. La simulación debe corresponder al mismo actor, borrador,
publicación y revisiones al guardar. Reglas y activación: `modules/alerts.md`.


### Sistema en la clasificación individual de Código ERP (2026-11-04)

`GET /preventivos/componentes` añade `component_systems`, un mapa de nombre de
componente a sus sistemas efectivos no vacíos. Se calcula antes de búsqueda,
filtros y paginación; `activity=all&limit=1` incluye también asociaciones de códigos
inactivos. Los componentes sin sistema tienen una lista vacía.
`POST /preventivos/componentes/{codigo}/correccion` acepta `system` vacío u omitido:
si el componente tiene un sistema se completa; si no tiene sistemas se conserva
vacío; si tiene varios, devuelve 422 hasta recibir una elección. Los sistemas
explícitos, equivalencias, concurrencia, auditoría y recálculo conservan su contrato.


### Variante opcional al clasificar un código (2026-11-04)

`GET /preventivos/componentes/{codigo}/clasificacion-variantes` recibe `component`
y `system` exactos, y devuelve `variants: [{id, name, version}]` activos del destino,
`current_variant_id` y `policy_version` del código. No carga resultados ni crea datos.
`POST /preventivos/componentes/{codigo}/correccion` acepta opcionalmente
`variant_assignment: {variant_id, variant_expected_version, expected_version}`.
Omitirlo conserva asociaciones; `variant_id: null` retira explícitamente una
asociación existente. Valida destino y estado activo, versiones de variante y política,
y usa la misma transacción que la clasificación: 409 ante versión cambiada, 422 ante
variante inactiva/inexistente o ajena al destino. Conserva declaraciones propias,
actividad, auditoría y el recálculo existentes. Sin migración de esquema.


### Paginación del historial de Catálogo (2026-11-04)

`GET /preventivos/componentes/historial` mantiene la respuesta `ComponentHistoryRead[]`
y `limit` predeterminado 100 (máximo 200). Añade `offset >= 0`, predeterminado 0,
y orden estable `occurred_at DESC, id DESC`, también para marcas de tiempo iguales.
La web general y contextual consulta bloques de 51 desde offsets 0, 50, 100, etc.;
muestra 50 y usa la fila adicional para habilitar Mostrar más cambios. No modifica
operaciones, auditorías ni acciones de deshacer.


### Observaciones del catálogo y destinos de revisión (2026-11-04)

`GET /preventivos/componentes` añade `observations_only` (false por defecto), que selecciona
códigos con componente y advertencias actuales antes de filtros/paginación; no incluye
sin clasificar. `observation_total` cuenta esos códigos bajo el alcance de actividad.
Cada item y detalle conserva `issues` y añade `observations`, con `kind`, `message`, `family`,
`activity`, `source_row` y `padrons`. Los tipos identifican clasificación, advertencia del
plan, frecuencia vigente, asociación/regla técnica o datos de vehículos. La configuración
actual superpone su propia lista tipada y mantiene excluidas las advertencias de respaldo
obsoletas, igual que `issues`. No se derivan destinos mediante coincidencias de texto en UI.
El núcleo conserva estados y precedencia existentes; únicamente añade metadatos de revisión.


DEC-077 retira el tipo `activity_mismatch` de `ComponentCatalogObservationRead`.
Los lectores de códigos, grupos, pendientes y detalles dejan de generar esa
observación o el estado Pendiente por diferencias de texto con las actividades
MP. Búsqueda, paginación y contadores se aplican al catálogo actualizado. No se
modifican endpoints de escritura ni las asignaciones de componente/sistema.


DEC-078: en Catálogo, la pertenencia a MP no produce `frequency_current_missing`
por sí sola. Sin valores positivos conocidos, `frequency_km=null` y
`frequency_state=undefined`; la UI muestra «Sin frecuencia definida». Los avisos de
reglas técnicas de frecuencia vigentes conservan su alcance. Frecuencias conocidas,
contratos de escritura, parámetros, contadores y paginación se conservan.


## Estado de piezas: índice por código y publicación fija (DEC-079)

`GET /ficha/componentes` admite `search_codes=true` y `calculation_id` UUID opcionales.
Con búsqueda de códigos activa, los campos consultables son componente, sistema y
cada código publicado. Admite DEC-075, filtros exactos `system` repetidos, `offset`
y `limit` (25 predeterminado, máximo 100); el filtro precede al conteo y paginación.
Agrega `matched_codes` a cada resumen y `code_search_available` al panel. Sin la opción
se mantiene el lector anterior. La caché acotada solo prepara metadatos inmutables;
una representación que termina de prepararse renueva su clave de disponibilidad.

`GET /ficha/componentes/detalle` admite el mismo `calculation_id` opcional. Conserva
componente/sistema exactos, código, familia/estado repetidos y paginación; sistema vacío
válido. Fijar un UUID exige resultado `published` de tipo `preventive_status` (404 si
no está disponible); la omisión conserva el último cálculo del lote vigente. No se
recalculan vidas, no se infieren intervalos ni se escriben operaciones en HTTP.

`GET /ficha/padrones/{padron}/ultimas-salidas` exige `calculation_id` (publicación
preventiva), `component` exacto y `system` exacto opcional/vacío. Valida el padrón en
ese lote. Devuelve como máximo cinco movimientos netos publicados de ese
componente/sistema y bus, sin filtro por código, ordenados por fecha descendente e
ID descendente para desempatar. El límite es fijo; no calcula totales ni recorre
fuentes importadas. Usa el origen inmutable del producto `analysis` de la publicación
solicitada, incluido su adaptador anterior sin referencias explícitas.
`items` incluye `id`, `date`, `work_order`, `code`, `description`, `quantity` y `unit`;
los metadatos incluyen `batch_key`, `calculation_id`, `source_calculation_id` y
`calculated_at`. Sin movimientos devuelve `items=[]`. Publicación inexistente,
no publicada/de otro tipo o padrón ajeno devuelven 404; UUID requerido/entrada inválida,
422. Es una consulta de evidencia, no confirma cambios ni reinicia recorridos.

## Fechas de los registros publicados

`GET /preventivos/publicaciones/cobertura` devuelve `calculation_id`, `batch_key`,
`salidas_through` y `kilometraje_through` (fechas o null). Admite `calculation_id`
UUID opcional: debe identificar una publicación preventiva o de Alertas válida
(404 en otro caso; UUID inválido, 422). Por defecto usa la última publicación
preventiva del lote actual. Para Alertas sigue `preventive_run_id` de la instantánea
capturada, exige origen preventivo publicado del mismo lote y conserva en la
respuesta el identificador solicitado. Si falta el origen, responde 404; nunca
sustituye una versión antigua por la última. El icono ⓘ admite `alertsCalculation`.

Salidas usa `analysis-options.max_date`, siguiendo el origen del producto si fue
reutilizado. Kilometraje usa la mayor `sheet.last_reading_date` de las fichas
preparadas de esa publicación. Solo consulta resultados publicados, sin recorrer
fuentes ERP ni escribir operaciones. Si faltan metadatos, devuelve null: no
sustituye la fecha de los registros por la fecha de cálculo o publicación.
Estas fechas identifican los últimos registros disponibles; no certifican que
todos los vehículos tengan registros hasta ese día.

## Ficha canónica del bus (DEC-080)

`GET /ficha/padrones/{padron}` admite `calculation_id` UUID opcional. Si se fija,
exige publicación preventiva válida y busca el vehículo en su lote; si se omite,
conserva el lector de la última publicación del lote actual. Agrega `code_descriptions`
para los códigos relacionados y del último registro, obtenidas conjuntamente del
resumen ERP. Conserva `vehicle`, `component_sheet`, `preventive_status` y metadatos.

`GET /ficha/padrones/{padron}/salidas` exige `calculation_id`. Devuelve movimientos
netos del producto `analysis` de esa publicación, solo de ese padrón y lote.
Admite `query` (hasta 100 caracteres, DEC-075 sobre descripción/código/OT/componente/
sistema), `offset` no negativo y `limit` de 1 a 100 (25 por defecto). Filtra antes
de contar y paginar; orden descendente por fecha e ID. Reutiliza el formato de
`ultimas-salidas`, agregando `component`, `system` y `odometer_km` a cada elemento,
y `total`, `offset`, `limit` al panel. Los metadatos conservan el origen publicado.
Padrón ajeno o publicación inválida devuelve 404; parámetros inválidos, 422. No
descarga fuentes ERP, no interpreta salidas como cambios y no escribe operaciones.


## Alternativas compatibles en Programación

`GET /preventivos/padrones/{padron}/repuestos-compatibles` requiere `calculation_id`
(publicación preventiva), `component` y `system` (opcional, vacío es identidad exacta).
Valida el padrón dentro del lote seleccionado. Devuelve todos los códigos activos del
Catálogo con resultado publicado `compatible` para ese bus y componente/sistema, sin
limitarse al código previsto del MP ni a una primera página. No infiere compatibilidad
por pertenecer al plan, por familia o por movimientos anteriores.

`items` contiene `code` y `description`. `calculation_id` fija el contexto preventivo;
`compatibility_calculation_id` identifica la última publicación de compatibilidad del
mismo lote. Las descripciones proceden de ERP/Maestro de ese lote. La disponibilidad
actual del código y su clasificación se verifican de nuevo antes de devolverlo.
Si falta el cálculo o cambiaron clasificación, compatibilidad o datos técnicos desde
su captura, devuelve `status=pending`, mensaje e `items=[]`. `status=ready` con lista
vacía significa que no hay alternativas confirmadas. No escribe ni calcula compatibilidad
en HTTP. Publicación inválida o padrón ajeno: 404; parámetros inválidos: 422; cambios
concurrentes durante la lectura: 409.

## Movimientos de Salidas ERP

Lectores aditivos de solo lectura sobre `derived_analysis_movements`:

- `GET /analisis/movimientos`: `calculation_id` UUID opcional; `query` hasta 200
  caracteres con DEC-075 sobre descripción/código/componente/sistema/padrón/OT;
  `date_from`/`date_to` inclusivas; `component`, `padron`, `family`, `system`
  múltiples exactos; `sort=date_desc|date_asc`; `offset>=0`; `limit=1..100`, 25 inicial.
- `GET /analisis/movimientos/{identity}`: ID entero positivo y `calculation_id`
  obligatorio; devuelve solo el registro perteneciente al producto de esa publicación.

La lista devuelve `items`, `total`, `offset`, `limit` y opciones globales de filtro.
Cada registro contiene ID, fecha, OT, padrón, familia, código, descripción, cantidad,
unidad, componente, sistema, condición y kilometraje disponible. Cero y nulo se
conservan. El detalle devuelve `item`. Ambos incluyen `batch_key`, `calculation_id`,
`source_calculation_id` y `calculated_at`.

El cálculo solicitado debe estar publicado, ser `preventive_status` y tener fecha de
publicación. UUID/parámetros inválidos: 422; publicación inexistente, no publicada o de
otro tipo: 404; registro ajeno al producto: 404. Sin UUID se resuelve la última publicación
preventiva del lote publicado actual; ausencia de lote/cálculo: 503. No se sustituye un
UUID solicitado inválido por el último. La resolución está en `published_context.py`.

Se sigue la referencia explícita al producto `analysis`, también cuando se reutilizó
desde otro lote. Conteo, opciones, filtros, orden estable fecha/ID y página comparten ese
origen. Las opciones usan la consulta preparada existente, con respaldo sobre resultados
derivados. No hay consulta por fila, descarga de fuentes ERP ni escrituras. El alcance
es salidas netas clasificadas; no representa todas las líneas del archivo ERP.

## Investigación de Repeticiones en Datos

`GET /analisis/salidas-repetidas` conserva filtros y contrato previos y añade:

- `calculation_id` UUID opcional: publicación preventiva publicada y válida.
- `query`, máximo 200 caracteres, DEC-075 sobre componente/sistema/padrón/familia,
  códigos y evidencia JSON publicada (descripciones y OT incluidas).
- `sort=priority|date_desc`, por defecto `date_desc` para conservar el acceso clásico.
- `include_events`, por defecto `true`. En `false`, cada caso devuelve `events=[]`
  sin cargar esa columna en cada fila. No hace consultas adicionales por caso.
- `source_calculation_id` en la respuesta identifica el origen del producto `repeated`.

Prioridad ordena severidades publicadas usando la secuencia compartida del núcleo,
sin determinar de nuevo la severidad: critical, high, medium, review, desconocidas;
desempate por fin de caso e ID descendentes. Filtros, conteos y orden se aplican antes
de paginar. `date_from`/`date_to` conservan la intersección del intervalo del caso.
Opciones siguen siendo globales de esa publicación. La vista nueva pide 25 filas;
el valor por defecto de 30 y el máximo de 100 se conservan.

`GET /analisis/salidas-repetidas/{identity}` requiere ID positivo y `calculation_id`.
Devuelve `item` completo con todas sus evidencias, cálculo solicitado, cálculo origen,
lote y fecha de publicación. No confirma instalación ni crea/atiende alertas.

Ambos lectores siguen `product_run_id(..., "repeated")`, incluyendo productos
reutilizados desde otro lote. UUID/parámetros inválidos: 422; publicación inexistente,
no publicada/de otro tipo o caso ajeno al producto: 404. Una publicación explícita
inválida no cae en la última. Sin UUID conserva la resolución anterior. Sin cálculo:
503. Solo resultados derivados, sin leer archivos ERP ni escribir operaciones.

## Kilometraje

`GET /analisis/kilometraje` devuelve los padrones del lote de la publicación
preventiva indicada por `calculation_id`, o de la vigente si se omite. Incluye
`latest_reading_date` para el conjunto de la flota, familias y total filtrado.
Acepta `query` con DEC-075, `family` repetible, `date_from` y `date_to` inclusivas
sobre la fecha de última lectura, `offset` y `limit` de 1 a 100 con 25 por defecto.
Los filtros se aplican antes de paginar. El índice existente de lote, padrón y
fecha permite ubicar el último día. El acumulado se agrega para los buses de la página.

`observation` admite `missing`, `negative`, `behind` y `current` en ese orden de
precedencia. `missing` indica ausencia de lecturas. `negative` indica suma negativa
del recorrido en el último día del bus. `behind` indica que esa fecha es anterior
a la última fecha importada entre los buses del lote. `current` cubre el resto.
Una lectura de cero conserva su valor y el recorrido del día suma las filas importadas
de esa fecha con su signo. Estas observaciones describen la consulta de Kilometraje.

`GET /analisis/kilometraje/{padron}` requiere el mismo `calculation_id`. Devuelve
el acumulado y la fecha más reciente, y pagina el historial diario de más reciente
a más antiguo con `offset` y `limit` de 1 a 50, con 10 por defecto. El acumulado
de cada fecha incluye las anteriores al inicio de la página. La procedencia incluye
archivo, tabla, lote, número de fila y recorrido de cada fila importada de los días
de la página. Los lectores consultan las filas normalizadas de un solo lote y son
de solo lectura. Un padrón sin lecturas devuelve historial vacío y acumulado nulo.
Una publicación inválida o un padrón ajeno al lote devuelve 404 y los parámetros
mal formados devuelven 422.

## Panel de análisis personalizable

`GET /analisis/panel/opciones` resuelve la publicación preventiva y devuelve lote,
fechas, familias y parejas exactas de componente/sistema. Admite `calculation_id`
opcional; los lectores `/analisis/panel/resumen` y `/analisis/panel/ranking` lo exigen.
Aceptan fechas inclusivas, familias repetidas y `component_scope` JSON de dos cadenas.
El resumen devuelve movimientos, costo conocido y cobertura por período y mes;
el ranking admite dimensiones `component`/`padron`, métricas `outputs`/`cost` y diez
grupos. Los filtros preceden a agrupación y límite; no descargan fuentes ERP.

`component_scope` se añade también a Movimientos y Salidas repetidas sin cambiar
su comportamiento al omitirlo. Sistema vacío es exacto, nunca todos los sistemas.
Publicación inválida no se sustituye por la última: UUID mal formado, fechas
invertidas y alcance inválido producen 422; publicación no disponible, 404.
Los lectores siguen `product_run_id`, incluidos productos reutilizados, y no escriben.
Ver el contrato de Análisis y DEC-082.

## Stock y cobertura

Lectores preparados bajo `/stock`: `opciones`, `resumen`, `productos`, `por-revisar`,
`detalle` y `detalle/{necesidades,posiciones,alternativas}`. Salvo opciones requieren
`calculation_id` de tipo `stock_coverage`; horizonte 30/60/90 y alcance exacto.
Importación independiente mediante los pasos Excel existentes con
`selected_files=["stock.xlsx"]` y `stock_metadata`. `GET .../excel?kind=stock`
lista solo sus capturas. `POST /stock/reintentar?job_id=...` reintenta un trabajo
fallido de stock, con auditoría y permisos existentes.
Ver [contrato completo](../modules/stock.md).


## Sede histórica (DEC-088)

- `GET /analisis/sedes`: exige `calculation_id`; devuelve las opciones `sites`,
  `sites_available` y la versión del producto de atribución disponible.
- Panel (`resumen`, `ranking`, `tarjeta`, `elemento`), Movimientos, Por componente,
  Repeticiones, Vida histórica e Intervalos admiten `site` repetida según capacidad.
- Ranking e histórico de Líquidos seleccionan ventanas completas por participación.
  La evidencia devuelve `site`/`site_raw` cuando estaban en la fuente preparada.
- Historial y últimas salidas del bus, e historial contextual de Catálogo, admiten
  `site`; sus lectores permanecen de solo lectura.
- `/stock` admite Sede única y mantiene demanda global; las correspondencias
  proceden del manifiesto fijado, con validación de Depósito/Sector.

Sin parámetros nuevos se conserva el contrato anterior. Filtrar una publicación
sin atribución devuelve 409; un identificador inválido/inexistente mantiene 422/404.
No se consulta ERP original ni se enriquece una publicación durante una lectura.
