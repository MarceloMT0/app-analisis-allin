# API del corte local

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

## Carga de Excel desde la web

El prefijo `/preventivos/importaciones/excel` implementa creacion de cargas, envio de archivos, revision asincrona, consulta del informe, confirmacion y descarte. Ver [importacion de Excel](../modules/preventivos/excel-imports.md) para contratos, estados y limites. El comando `import-batch` se conserva para soporte; el usuario puede actualizar las fuentes sin terminal.

## Detalle del proximo MP

`GET /preventivos/padrones/{padron}` incluye `next_maintenance_package`: grupos `changes`, `tasks` y `pending`, mensajes, cantidades tipadas y procedencia. Pertenece al mismo calculo publicado del estado preventivo. En ejecuciones antiguas es `null` hasta recalcular. Ver `../modules/preventivos/next-maintenance.md`.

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

- `GET /analisis/vida-historica`: selector de componente + sistema y estadisticas publicadas
  por familia/codigo/condicion. Parametros opcionales: `family`, `code`, `condition`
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

- `GET /proyeccion/preventiva`: devuelve el snapshot publicado `preventive-projection-v1` del ultimo lote y calculo, con corte, horizonte de 90 dias, proximo MP por padron, lineas del paquete y demanda agregada por codigo y unidad.

La ruta es de solo lectura. Si todavia no existe un snapshot publicado responde 503. Los codigos nuevos sin resolver conservan su cantidad bajo el codigo original y se identifican para revision; el costo conocido es parcial cuando falta precio.

## Ficha

- `GET /ficha/padrones`: lista paginada de vehiculos, con `query` por padron exacto (ignora espacios exteriores, no busca por placa ni por fragmentos),
  filtros de familia y estado operativo, identidad y cantidad de componentes por atender.
- `GET /ficha/padrones/{padron}`: identidad, estado preventivo publicado y
  `vehicle-sheet-v3` tipado; los snapshots `vehicle-sheet-v1/v2` anteriores siguen siendo legibles.
- `GET /ficha/componentes`: lista paginada de Componentes Controlados agrupados por
  sistema, con conteos de padrones, atencion, estados y rango de frecuencias publicadas.
- `GET /ficha/componentes/detalle`: padrones del componente y sistema elegidos, con
  filtros de familia y estado y el progreso publicado de cada vehiculo.
- `GET /ficha/componentes/comparacion`: recibe pares repetidos `component`/`system`,
  situaciones `states`, familia, estado operativo, orden y paginacion; devuelve el ranking
  combinado de padrones y el desglose de los componentes relacionados.

Los cinco endpoints son de solo lectura. Consultan el ultimo lote y calculo publicados; no leen
Excel, no crean auditoria y no reconstruyen estados o recorridos dentro de HTTP. El worker
publica la Ficha mediante `0008_ficha_vehiculo`. Contrato y limites en `../modules/ficha.md`.

La comparacion acepta de uno a veinte pares y exige la misma cantidad de `component` y
`system`. `states` admite `vencido`, `proximo` y `revisar`; al omitirlo usa Vencido.
`sort` admite `priority`, `percent_desc`, `overdue_km_desc` y `padron_asc`. El nucleo
incluye un padron si al menos un componente seleccionado coincide con las situaciones y
ordena el conjunto completo antes de paginar. La ruta no escribe, no consulta Excel y no
crea trabajos.
