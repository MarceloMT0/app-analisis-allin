# Arquitectura actual de appAllin

appAllin es una aplicacion web local con una interfaz React, una API FastAPI, un worker Python y PostgreSQL. Ficha, Analisis, Preventivos, Proyeccion y la seccion transversal Componentes comparten el mismo despliegue y los mismos datos. Alertas agrega una bandeja transversal de casos severos con publicación propia.

La única presentación es la navegación por áreas (DEC-083). Los nombres anteriores
se mantienen como contratos internos y adaptadores de URL, sin otra interfaz montable.
React carga las pantallas por demanda y comparte un único observador de publicación.
Las listas HTTP extraen solo sus columnas/campos JSON necesarios; fichas y paquetes
se consultan por separado al abrir su detalle.

## Flujo de datos

```text
XLSX originales (solo lectura)
  -> copias privadas por lote en data/local
  -> allin_imports: validacion y lectura
  -> PostgreSQL: importaciones y filas de origen
  -> allin_core: reglas deterministas
  -> worker: resultados versionados y publicacion transaccional
  -> API: consultas y operaciones auditadas
  -> React: presentacion e interaccion

Cambio operativo o confirmacion de una importacion
  -> trabajo persistente en PostgreSQL
  -> worker separado
  -> nuevo resultado publicado; el anterior sigue disponible hasta entonces
```

Los XLSM vigentes siguen operando en paralelo. La fotografia de codigo en `legacy/` y la ubicacion indicada por `ALLIN_LEGACY_ROOT` son referencias de solo lectura. La equivalencia se valida por contrato y lote; el alcance de cada comparacion esta en [docs/reference/excel-equivalence.md](docs/reference/excel-equivalence.md).

## Componentes del repositorio

| Ruta | Responsabilidad actual |
| --- | --- |
| `apps/web` | Interfaz React 19 y TypeScript, compilada con Vite. TanStack Query consulta la API; la presentacion no calcula reglas del dominio. |
| `apps/api` | FastAPI: consulta el ultimo resultado publicado, valida operaciones, registra auditoria y solicita trabajos. Sirve la web compilada en el mismo origen local. |
| `apps/worker` | Importa lotes, procesa la cola persistente y publica calculos de Preventivos, Ficha, Analisis y Proyeccion. |
| `packages/allin_core` | Reglas deterministas de estado preventivo, componentes, eventos ERP, fichas, analisis y proyeccion preventiva. |
| `packages/allin_contracts` | Contratos Pydantic compartidos entre servicios. |
| `packages/allin_imports` | Lectura, manifiestos y validacion de fuentes XLSX. |
| `packages/allin_persistence` | Modelos SQLAlchemy y sesiones compartidas por API y worker. |
| `migrations` | Evolucion del esquema mediante Alembic; la cadena actual llega a `0039_alert_query_indexes`. |
| `infra/compose.yaml` | PostgreSQL 17 local, con puerto ligado a `127.0.0.1` y volumen persistente. |

`apps/api/src/allin_api/main.py` registra las rutas de Preventivos, importaciones, Componentes, Ficha, Analisis y Proyeccion. `apps/worker/src/allin_worker/main.py` ofrece `import-batch`, `calculate-preventivos`, `run-next` y `work`. `apps/web/src/App.tsx` contiene la navegacion principal.

La interfaz usa rutas bajo `/app` mediante la History API y el estado compartido en
`apps/web/src/navigation.ts`. Inicio selecciona modulo y cada espacio muestra su navegacion
local. Los filtros se representan en la URL y el regreso recuerda la consulta por vista
durante la sesion. FastAPI sirve el documento de entrada para `/app` y sus descendientes
sin extender esa respuesta a las rutas API ni a archivos inexistentes. Ver
[contrato de navegacion](docs/reference/navigation.md).

## Modulos y estado

- **Preventivos:** panel por padron, detalle y paquete del proximo MP, registro de ejecucion, alertas e importaciones XLSX. Cumplimiento completo, ciclo de engrase y verificacion fisica por componentes siguen pendientes.
- **Componentes:** mesa de clasificacion con variantes opcionales, frecuencia general y excepciones por variante/codigo, controles de Salidas Repetidas y recorridos entre MP. Los valores anteriores por familia se conservan como respaldo y evidencia; el editor actual no configura frecuencias por familia. Los cambios se auditan y los que afectan calculos solicitan recalculo.
- **Ficha:** consultas por vehiculo, por componente y comparacion critica sobre snapshots publicados, con datos tecnicos editables y compatibilidad actual por codigo. No cubre aun toda la Ficha XLSM.
- **Analisis:** General, Por componente, Vida historica y Salidas Repetidas. El worker publica hechos, estadisticas exactas por condicion/familia/codigo e intervalos trazables; la API selecciona y pagina. El costo es referencial.
- **Proyeccion:** primer corte preventivo de solo lectura: siguiente MP real por padron, fecha estimada y demanda de componentes en 90 dias. La demanda historica externa y la paridad completa con el XLSM siguen pendientes.

Los contratos y limites de cada area estan en [docs/modules/](docs/modules/) y los endpoints en [docs/reference/api.md](docs/reference/api.md).

## Persistencia y publicacion

La ficha tecnica por padron y las declaraciones de compatibilidad reutilizan las fuentes
de Flota y catalogos normalizados, con correcciones y auditoria separadas de Excel.
`allin_persistence.compatibility` adapta los datos al evaluador puro de `allin_core`.
El trabajo `component_compatibility` tiene su propio tipo de `CalculationRun`, captura
entradas consistentes y publica perfiles/resultados atomicamente. No dispara calculos
preventivos ni historicos; una importacion publicada encola su nueva compatibilidad.
Las consultas distinguen configuracion guardada y ultimo resultado publicado del mismo
lote. Ver [contrato tecnico y compatibilidad](docs/modules/technical-compatibility.md).

El esquema separa lotes y filas importadas, resultados derivados, operaciones editables, trabajos persistentes y eventos de auditoria. Las operaciones de MP, alertas, clasificacion, frecuencia y politicas no reescriben los XLSX. La API conserva el ultimo resultado valido mientras el worker calcula otro; una publicacion fallida no sustituye el lote vigente.

El worker consume trabajos fuera de las peticiones HTTP. Un bloqueo asesor de PostgreSQL serializa el procesamiento local y permite recuperar trabajos interrumpidos. Los resultados calculados conservan lote, version de reglas y fecha de publicacion. Cada cambio de esquema se aplica mediante Alembic.

En desarrollo local se conserva el actor del piloto sin login, con API/web en
`127.0.0.1:8002` y sin CORS permisivo. El candidato de oficina incorpora cuentas
locales y HTTPS LAN segun DEC-072; no utilizar el modo de desarrollo para publicar
en la red.

## Desarrollo y pruebas

`scripts/start_app.ps1` inicia PostgreSQL, instala las dependencias bloqueadas, aplica migraciones, compila la web y supervisa API y worker separados. `scripts/stop_app.ps1` detiene la aplicacion y deja PostgreSQL encendido. Los comandos de desarrollo y verificacion estan en [README.md](README.md).

Las pruebas Python estan en `tests/` y las de interfaz en `apps/web/tests/`. Los comparadores de paridad estan en `scripts/check_*_parity.py`. Los smoke tests con datos locales reales son de consulta y sus capturas permanecen fuera de Git.

La autenticacion OIDC y una topologia externa siguen fuera de esta entrega. El
despliegue de oficina aprobado es nativo Windows con cuentas locales (DEC-072).

El estado Activo/Inactivo por codigo ERP vive en `operation_component_code_states`,
independiente del lote, clasificacion y compatibilidad. Es una operacion inmediata
y auditada de disponibilidad; no solicita recalculos ni altera snapshots o planes.

El catalogo operativo une Maestro/Plan con codigos distintos observados en Salidas del
lote publicado. El adaptador proyecta identidades, el nucleo deduplica y aplica reglas
existentes; las referencias ERP nuevas quedan Sin clasificar. No se materializa otra
copia de Maestro ni se alteran los calculos historicos por esta ampliacion de consulta.

Las palabras clave de variantes viven en operation_variant_keywords (FK, version y
actor propios), separadas de las reglas de compatibilidad. allin_core.variant_keywords
resuelve patrones Excel y explica coincidencias; el adaptador proyecta descripciones
unicas de codigos activos sin clasificar. Solo una asociacion explicita cambia su
clasificacion y herencia mediante la operacion existente, con auditoria y publicacion.

DEC-067 traslada la distribucion e interacciones del HTML aprobado a la app conservando
su paleta. `operation_component_workspace` tiene FK al sujeto estable y conserva palabras
clave del componente, descartes, compatibilidad general, frecuencias actuales y control
general de consumo. Las reglas por variante/codigo se validan contra identidades actuales
y comparten version optimista; eliminar una variante quita su frecuencia, nunca las
excepciones propias de sus codigos. El evaluador puro en `allin_core.component_workspace`
resuelve codigo > variante > componente > valor anterior univoco. El worker incorpora
estas frecuencias al progreso actual (`component-progress-v4`) y a los criterios de
Salidas Repetidas; no altera secuencias MP ni evidencia historica. Los controles generales
de consumo tambien cubren familias de flota incorporadas despues. La compatibilidad
actual (`component-compatibility-v3`) puede heredarse del componente sin crear politicas
propias artificiales por cada codigo.

DEC-091 guarda la edición de actividades en `operation_component_plan_settings`, con
identidad por componente, sistema, familia y MP. El núcleo aplica el ajuste a las filas
efectivas del plan para el catálogo, las listas de ejecución y el worker. Los códigos,
las cantidades y el orden de los demás MP se conservan. El worker congela los ajustes
antes de construir paquetes y proyección. La misma decisión añade excepciones técnicas
a la frecuencia general mediante el diccionario versionado del workspace.


## Consultas y rendimiento (DEC-068)

El worker prepara `query_erp_codes` y `query_erp_descriptions` por lote, y
`published_query_data` por cálculo. Un marcador activa las representaciones completas.
La API separa la bandeja de Componentes de sus ajustes; Proyección solicita páginas
sin repuestos y detalle bajo demanda, siempre fijando `calculation_id`. Las consultas
anteriores siguen disponibles. Ficha consulta resúmenes y filas de componentes, y las
comparaciones reciben solo los componentes seleccionados.

`operation_domain_revisions` cambia en la misma transacción que las operaciones ORM.
Las cachés de catálogo y agregaciones publicadas están acotadas y no usan auditoría global.
El detalle ERP comparte la instantánea efectiva, conservando la procedencia de sus
equivalentes. Mínimos importados y catálogos de paquetes usan preparación acotada por
conexión/lote y, para paquetes, revisiones de catálogo y frecuencia. Los ajustes editables
se consultan aparte. Salidas Repetidas comparte la caché de respuestas inmutables por
publicación/filtros. Ver [mediciones de optimización](docs/reviews/full-app-optimization-2026-11-02.md).
`calculation_input_snapshots` registra entradas consistentes; `calculation_phase_artifacts`
conserva JSON tipado comprimido, y `calculation_product_references` identifica el origen
inmutable de cada producto reutilizado. Los adaptadores resuelven explícitamente esas
referencias para Análisis, Histórico, Salidas Repetidas y Proyección. Los resultados
anteriores conservan su lectura original.

La cola agrupa solicitudes pendientes por tipo/destino y conserva `recalculation_triggers`.
Registra lote solicitado/efectivo y distingue destino vigente de importación fijada a lote.
Los engines de sondeo se reutilizan; el bloqueo asesor continúa serializando los trabajos.
Compatibilidad nueva comparte declaraciones en `compatibility_policy_snapshots` y
perfiles en la tabla publicada existente, expandiendo la misma explicación en la API.

La web carga módulos bajo demanda y utiliza ilustraciones WebP responsivas. Publicaciones
se consulta mediante un estado pequeño: 3 s con trabajos, 30 s en reposo y pausa oculta.
La API integrada aplica gzip y Server-Timing; recursos con hash son immutable, HTML
revalida y datos operativos usan private/no-store. Las métricas no registran parámetros.
`pg_stat_statements` solo está habilitado en el PostgreSQL de esta copia local.

DEC-069 / 0028 agrega mínimos operativos por código exacto en Consumo. El núcleo
aplica las correcciones a Maestro efectivo y el worker las captura en la instantánea
consistente; cambiar el mínimo invalida las fases que consumen esa evidencia. Lectura
separada bajo demanda, revisión propia y restauración auditada al Maestro vigente.

DEC-070 / 0029 amplía los mínimos con `operation_component_minimum_settings`, ligada por
PK/FK al sujeto estable de componente y sistema, con cantidad general decimal y ajustes
por ID de variante. Los códigos mantienen su tabla de 0028. El núcleo resuelve
código > variante > componente > Excel; el worker captura ambas tablas y la asociación
actual en su instantánea. Mover un código recalcula si modifica el mínimo heredado;
eliminar una variante limpia su ajuste, conservando excepciones propias de los códigos.

Ficha conserva el identificador histórico `Sin registro` y presenta «Sin cambio registrado».
Las consultas `ficha-small-output` y su marcador en `published_query_data` conservan los
grupos netos inferiores al mínimo del cálculo. Se insertan atómicamente con su publicación
desde `ComponentContext`, fuera de HTTP; el detalle los pagina por publicación, padrón y
componente/sistema. Los backfills genéricos no eliminan ni reinterpretan esa evidencia.

DEC-071 / 0030 añade excepciones técnicas de frecuencia por ID estable de variante en
el workspace, sin otra clasificación. El núcleo resuelve condiciones del catálogo;
el adaptador congela bases por código y resultados por (padrón, código). Progreso v5,
paquetes, Proyección y controles actuales consumen esa selección. El manifiesto captura
perfiles/frecuencias y las firmas distinguen los productos afectados. Corregir datos
técnicos solicita también cálculo preventivo cuando hay excepciones. La simulación
paginada comparte evaluador. Productos y uso concentra la estructura; Frecuencias
replica el HTML v12 con general, variantes y excepciones. Los ajustes antiguos por código
siguen consultables/restaurables como transición; no se crean otros en la nueva UI.
# Consumo de líquidos en Ficha

Ficha incorpora el producto reutilizable `liquid_consumption` (0034), con cantidades
y kilómetros diarios tipados y evidencia ERP. Su origen se resuelve mediante
`CalculationProductReference`; metadatos y hechos se publican en la transacción
preventiva existente. El núcleo compara ventanas de 15.000 km y promedios, distinto de las tasas
de intervalos de Vida histórica. HTTP agrega representaciones preparadas, sin
normalizar importaciones ni reevaluar operaciones actuales para un histórico.

# Despliegue de oficina (DEC-072)

Desde 1.2.0 existe una transferencia explícita de datos elegida por el usuario:
restaurar la BD de desarrollo en otra BD local de oficina, reubicar fuentes y
conservar las cuentas de oficina. El cambio de conexión se hace con servicios en
mantenimiento y mantiene la BD anterior. Una política común de puente/worker limita
la automatización a kilometraje/salidas sin modificar las otras cinco fuentes.
Ver docs/deployment/ACTUALIZAR-1.2.0.md. Las actualizaciones ordinarias de código
siguen conservando su BD existente.

El candidato Windows usa PostgreSQL 17, API y worker Python 3.12 con WinSW,
y Caddy HTTPS en LAN. Versiones y entornos se separan de shared; active.json
selecciona el codigo. Las cuentas y sesiones locales se agregan en 0031,
el seguimiento de capturas en 0032 y el stock historico independiente en 0033.
Stock y cobertura añade un producto de cálculo independiente y lectores preparados
sobre esas tablas, sin migración. Fija captura y publicación preventiva y conserva
las reglas en el núcleo; ver [DEC-087](docs/decisions/087-stock-coverage.md).
El puente interactivo consume recibos sin reejecutar extracciones. La publicacion
automatica reutiliza la revision, validaciones y bloqueo actuales del worker.
Ver [DEC-072](docs/decisions/072-oficina-windows.md) y
[manual](docs/deployment/LEEME-OFICINA.md). Instalacion operativa requiere aceptacion
real de servicios, LAN, fuentes y recuperacion en oficina.

1.1.1 conserva además la excepción HTTP explícita de instalaciones existentes
(`ALLIN_ALLOW_OFFICE_HTTP`, desactivada por defecto), sin cambiar automáticamente
el acceso ni quitar autenticación/CSRF/roles. La instalación nueva mantiene HTTPS.
La configuración candidata se comprueba antes del mantenimiento; ver DEC-072.


## Intervenciones externas y campañas (DEC-073)

Migración 0035 añade operaciones de campaña/intervención y family_frequencies al
workspace. Core calcula vida nueva/reparada y arbitra evidencia, API registra/anula con
versiones y auditoría, worker captura operaciones MVCC y publica Ficha/paquetes/códigos.
No se crean movimientos ERP ni cantidades de consumo. Adaptación de frecuencias es una
operación separada e idempotente con prueba de equivalencia; preserva configuraciones
conocidas y referencias históricas. Ver DEC-073 y contratos de Ficha/Componentes.
Migración 0036 añade cantidad entera positiva por intervención; las plantillas la
guardan por ítem y las ejecuciones conservan su valor sin alterar consumo ni vida.

## Alertas severas (DEC-074)

0037–0038 amplían casos/ocurrencias existentes, configuración y referencias temporales;
0039 añade índices de consulta por componente y referencia.
El trabajo operational_alerts consume productos publicados con revisiones consistentes;
los umbrales y atención no recalculan vida histórica. Las simulaciones son asíncronas.
El lector compartido de ventanas líquidas vive en persistencia y usa el núcleo de Ficha.
Ver [contrato de Alertas](docs/modules/alerts.md).


## Atribución histórica por sede

DEC-088 añade `derived_analysis_sites` y `derived_site_memberships` (migración 0040).
El worker conserva contribuciones netas y pertenencia a observaciones, separadas
de las identidades operativas. El registro compartido de contratos versiona nombres,
alias, depósitos y capacidades; las publicaciones congelan su correspondencia.
HTTP consulta resultados preparados y resuelve `product_run_id`. No existe una
asignación de sede vigente por vehículo ni una nueva regla de mantenimiento.
