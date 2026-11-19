# Etapa 1: inventario, destinos y recorridos de Allin

Fecha: 2026-11-04. Fuente inspeccionada: `36164fb5d0eaaf13f56232c979013d03e8e263d6`,
rama `codex/reorganizacion-app`, sobre el cierre de etapa 0.

Este documento especifica la reorganización. Las rutas nuevas descritas aquí **no
están implementadas**. Se conserva la aplicación vigente: web/API 8002 y PostgreSQL
5434/allin_analisis; no se inician servicios, migraciones ni recálculos.

Entregables relacionados: [plan](app-reorganization.md),
[inventario estructurado](app-reorganization-stage1.json) y
[prototipo conectado](app-reorganization-stage1.html), que abre directamente como
archivo HTML y no depende de librerías externas, API ni datos privados. La
automatización lo sirve temporalmente por HTTP en loopback solo desde esta carpeta
documental, sin iniciar la app. Es un prototipo estructural; no reproduce formularios
completos ni valida operaciones.
La [navegación vigente](../../reference/navigation.md) sigue siendo el contrato implementado.

## 1. Alcance y autoridades

Se inventarían pantallas, pestañas, detalles, formularios, menús, filtros, acciones,
enlaces, estados y utilidades alcanzables en el código actual. Un registro agrupa
las acciones de una superficie con un mismo contrato; no cuenta cada botón repetido
como una función independiente. Hay 76 superficies, 26
casos de adaptación, 31 destinos (incluida la utilidad de cuenta)
y 7 recorridos. Los destinos nuevos no se cuentan como funciones ya implementadas.

La persona de consulta localiza vehículos, evidencia y publicaciones; el administrador
realiza correcciones, mantenimiento e importaciones. No se crean productos o menús por
perfil. La versión local sin autenticación conserva su actor; el modo con cuentas
mantiene los controles existentes del backend, incluidas simulaciones POST.

Una entidad tiene un editor responsable y varios accesos. El inventario identifica el
componente reutilizado; no autoriza copiar páginas, migrar reglas a React o renombrar
identidades. Las cifras del prototipo son inexistentes: usa identificadores sintéticos
visibles y no calcula indicadores, vida ni compatibilidad.

### Permisos usados en el inventario

| Clave | Contrato |
| --- | --- |
| R | Consulta: admin y viewer autenticados; actor local en analisis-base sin autenticación. |
| W | Escritura: admin autenticado o actor local autorizado. También simulaciones POST y reintentos. El backend conserva CSRF/origen/versiones. |
| RW | Lectura R; cambios y simulaciones W. Ocultar controles no sustituye autorización del backend. |
| SELF | Cuenta propia autenticada: contraseña y cierre; login público. No trasladar administración CLI de cuentas a la web. |
| ADMIN | Seguimiento detallado y reintento de ingestas: administrador, solo donde la función de oficina ya esté habilitada. |

En algunas pantallas antiguas la presencia de un botón no refleja todavía el perfil:
la autoridad sigue siendo el middleware de `apps/api/src/allin_api/auth.py`. La etapa 2
debe mantener esa autorización y alinear las acciones visibles; el selector de rol del
prototipo solo ensaya presentación, no acredita seguridad del backend.

### Mapa principal y enlaces entre áreas

```mermaid
flowchart TD
  I[Inicio] --> A[Alertas]
  I --> F[Flota]
  I --> M[Mantenimiento]
  I --> C[Catálogo]
  I --> D[Datos]
  A --> AB[Bandeja y caso con evidencia]
  A --> AC[Criterios de severidad]
  F --> FV[Vehículos y ficha por padrón]
  F --> FP[Estado de piezas: código y críticos]
  FP --> FH[Histórico por intervalos]
  F --> FL[Consumo de líquidos]
  M --> MP[Programación: actual y previsión]
  M --> MT[Trabajos]
  M --> MC[Campañas]
  M --> MPL[Planes preventivos]
  C --> CC[Componentes y códigos]
  C --> CP[Por clasificar]
  C --> CT[Catálogos técnicos]
  CC --> CE[Productos y uso / Frecuencias / Control de salidas]
  D --> DS[Salidas ERP y repeticiones]
  D --> DK[Kilometraje: lector pendiente]
  D --> DI[Importaciones e historial]
  AB --> FV
  AB --> CE
  AB --> DS
  FP --> CE
  FV --> MT
  MC --> MT
  MPL --> CE
```

Predomina una jerarquía por tarea, con enlaces contextuales entre las mismas entidades.
El menú global conserva las seis entradas, desplegado por defecto en escritorio, y
el control móvil existente. La navegación secundaria muestra las vistas del área;
ficha, código, trabajo, campaña y revisión de carga se abren desde sus consultas.
Cuenta y estado pequeño de actualización son utilidades, no un séptimo módulo.
Los ancestros identifican el lugar semántico; «Volver a la consulta» recupera el origen
real cuando es diferente. Un destino pendiente de lector no se activa vacío en la app.

## 2. Destinos canónicos previstos

Los nombres y URL cierran la especificación de esta etapa; requieren sus adaptadores
y pruebas al implementarse. Minúsculas y guiones, sin barra final salvo alias de
Inicio. Los valores exactos se codifican con `encodeURIComponent`/`URLSearchParams`.
No se incrusta una etiqueta de componente en un slug ni se renombra un endpoint.
Los detalles con `entity_component`/`entity_system` mantienen el par, incluido sistema
vacío explícito cuando el lector actual admite ese caso.

| ID | Destino | URL prevista | Tratamiento / dependencia |
| --- | --- | --- | --- |
| home | Inicio → Inicio | `/app` | resumen nuevo. No es un editor ni una publicación común artificial. |
| alerts | Alertas → Bandeja | `/app/alertas/bandeja` | reutilizar.  |
| criteria | Alertas → Criterios de severidad | `/app/alertas/criterios` | reutilizar.  |
| vehicles | Flota → Vehículos | `/app/flota/vehiculos?lista=1` | reutilizar.  |
| vehicle | Flota → Ficha del vehículo | `/app/flota/vehiculos/:padron` | reutilizar.  |
| pieces | Flota → Estado de piezas | `/app/flota/estado-piezas` | reutilizar.  |
| piece | Flota → Pieza en la flota | `/app/flota/estado-piezas/detalle?entity_component=:component&entity_system=:system` | reutilizar.  |
| critics | Flota → Comparar críticos | `/app/flota/estado-piezas/criticos` | reutilizar.  |
| historical | Flota → Histórico por intervalos | `/app/flota/estado-piezas/historico` | reutilizar.  |
| liquids | Flota → Consumo de líquidos | `/app/flota/consumo-liquidos` | reutilizar.  |
| schedule | Mantenimiento → Programación | `/app/mantenimiento/programacion` | reutilizar.  |
| forecast | Mantenimiento → Previsión y demanda | `/app/mantenimiento/programacion/prevision` | reutilizar.  |
| works | Mantenimiento → Trabajos | `/app/mantenimiento/trabajos` | reutilizar. Lista existente de intervenciones; MP global requiere GAP02. MP por bus conserva su lector actual. |
| work | Mantenimiento → Trabajo registrado | `/app/mantenimiento/trabajos/:workId` | lector de detalle pendiente. No inventar un GET por ID ni buscar un ID recorriendo todas las páginas. |
| campaigns | Mantenimiento → Campañas | `/app/mantenimiento/campanas` | reutilizar.  |
| campaign | Mantenimiento → Campaña | `/app/mantenimiento/campanas/:campaignId` | lectura contextual pendiente. Plantilla existente; participantes/ejecuciones paginados requieren GAP01. |
| plans | Mantenimiento → Planes preventivos | `/app/mantenimiento/planes` | reutilizar.  |
| catalog | Catálogo → Componentes | `/app/catalogo/componentes` | reutilizar.  |
| catalogDetail | Catálogo → Gestión del componente | `/app/catalogo/componentes/detalle?entity_component=:component&entity_system=:system` | calificar identidad. Un único workspace; no resolver homónimos solo por nombre. |
| codes | Catálogo → Códigos ERP | `/app/catalogo/codigos` | reutilizar.  |
| code | Catálogo → Código ERP | `/app/catalogo/codigos/:code` | reutilizar.  |
| unclassified | Catálogo → Por clasificar | `/app/catalogo/por-clasificar` | consulta acotada nueva. Exclusivamente status=unclassified; no equivale al antiguo Pendientes. |
| catalogHistory | Catálogo → Historial del catálogo | `/app/catalogo/historial` | reutilizar.  |
| technicalCatalog | Catálogo → Catálogos técnicos | `/app/catalogo/tecnico` | extraer editor existente. Valores y alias compartidos; corrección de un bus permanece en su ficha. |
| erp | Datos → Salidas ERP | `/app/datos/salidas?view=resumen` | reutilizar.  |
| repeat | Datos → Repeticiones | `/app/datos/salidas/repeticiones` | reutilizar.  |
| odometer | Datos → Kilometraje | `/app/datos/kilometraje` | lector pendiente. GAP03; las previsualizaciones por bus/fecha no son un listado global. |
| imports | Datos → Importaciones | `/app/datos/importaciones` | reutilizar.  |
| importJob | Datos → Revisión de importación | `/app/datos/importaciones/:jobId` | selección de trabajo pendiente. GET por ID existente; la UI actual trabaja con el último job. |
| dataStatus | Datos → Actualización de datos | `/app/datos/actualizacion` | extraer utilidad existente. Solo capacidades ya habilitadas; no activar ingesta de oficina en esta copia. |
| account | Utilidades → Mi cuenta | `utilidad sin ruta nueva` | conservar. Conservar estado y controles de sesión fuera del menú operativo. |

La entrada nueva Flota → Vehículos usa `lista=1`; el alias antiguo sin ese parámetro
conserva la apertura automática de último/primer padrón. La ficha por padrón es única.
El detalle de mantenimiento es «Próximo MP», no una segunda ficha general.

Catálogo tiene dos consultas (Componentes y Códigos ERP) sobre la misma gestión.
El workspace actual agrupa por nombre: no se activa un detalle por componente/sistema
si el lector no puede resolver ese par inequívocamente (GAP04). Sin identidad suficiente
se conserva el grupo actual o se solicita selección; nunca se asigna un sistema arbitrario.

«Por clasificar» usa exclusivamente `unclassified`. La vista anterior Pendientes reúne
`pending`, `conflict` y `unclassified`: mantiene una composición de revisión del catálogo
con el mismo alcance, sin esconder conflictos o frecuencias faltantes bajo la etiqueta nueva.

## 3. Fuentes y editor responsable

Los endpoints siguientes son **los existentes**, no una propuesta de renombrado.
`api()` añade `/preventivos`; `appApi()` recibe la ruta completa. Cada fila de
inventario apunta a esta evidencia; las reglas permanecen en `allin_core` y las
publicaciones/preparaciones en el worker.

| Fuente | Implementación web inspeccionada | HTTP actual | Autoridad |
| --- | --- | --- | --- |
| nav | [App.tsx](../../../apps/web/src/App.tsx) · `App` L78<br>[navigation.ts](../../../apps/web/src/navigation.ts) · `resolveRoute` L81<br>[navigation.ts](../../../apps/web/src/navigation.ts) · `navigate` L139<br>[AutoSidebar.tsx](../../../apps/web/src/AutoSidebar.tsx) · `AutoSidebar` L6<br>[ModuleHome.tsx](../../../apps/web/src/ModuleHome.tsx) · `ModuleHome` L14 | Sin lectura de negocio propia. | Presentación y estado de navegación; no permisos. |
| pv | [App.tsx](../../../apps/web/src/App.tsx) · `App` L78<br>[VehicleDetail.tsx](../../../apps/web/src/VehicleDetail.tsx) · `VehicleDetail` L19 | `GET /preventivos/panel`<br>`GET /preventivos/padrones/{padron}`<br>`GET /preventivos/padrones/{padron}/alertas` | Publicación preventiva y operaciones MP; no cálculo en React. |
| mp | [Operations.tsx](../../../apps/web/src/Operations.tsx) · `MaintenanceForm` L24<br>[Operations.tsx](../../../apps/web/src/Operations.tsx) · `MaintenanceTransition` L410<br>[NextMaintenancePackage.tsx](../../../apps/web/src/NextMaintenancePackage.tsx) · `NextMaintenancePackage` L297 | `GET /preventivos/padrones/{padron}/plan-mantenimiento`<br>`POST /preventivos/mantenimientos`<br>`PATCH /preventivos/mantenimientos/{record_id}/estado` | Operations es el único editor MP; estado y ejecución auditados. |
| ficha | [Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `FichaVehicles` L154<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `FichaVehicle` L1500<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `FichaComponents` L397<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `FichaComponent` L1073<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `FichaCriticalComponents` L598<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `ComponentSheetDetail` L1803<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `CodeUsageDetail` L1419<br>[Ficha.tsx](../../../apps/web/src/Ficha.tsx) · `InsufficientOutputs` L1945<br>[VehicleModules.tsx](../../../apps/web/src/VehicleModules.tsx) · `VehicleModules` L39 | `GET /ficha/padrones`<br>`GET /ficha/padrones/{padron}`<br>`GET /ficha/componentes`<br>`GET /ficha/componentes/detalle`<br>`GET /ficha/componentes/comparacion`<br>`GET /ficha/padrones/{padron}/salidas-bajo-minimo` | Resultados publicados de Ficha; evidencia y últimos usos conservan cálculo y código exacto. |
| tech | [TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `VehicleTechnicalPanel` L62<br>[TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `TechnicalFieldEditor` L134<br>[TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `CatalogTools` L339 | `GET /ficha/catalogo-tecnico`<br>`POST /ficha/catalogo-tecnico`<br>`POST /ficha/catalogo-tecnico/alias`<br>`GET /ficha/padrones/{padron}/datos-tecnicos`<br>`PATCH /ficha/padrones/{padron}/datos-tecnicos`<br>`POST /ficha/padrones/{padron}/datos-tecnicos/restaurar` | Corrección por padrón en Flota; valores/alias compartidos en Catálogo. Fuentes Excel no se reescriben. |
| catalog | [Components.tsx](../../../apps/web/src/Components.tsx) · `Components` L125<br>[Components.tsx](../../../apps/web/src/Components.tsx) · `ComponentEditor` L1488<br>`CodeActivityDialog` en `CodeActivity.tsx` (referencia histórica) | `GET /preventivos/componentes`<br>`GET /preventivos/componentes/agrupados`<br>`GET /preventivos/componentes/agrupados/detalle`<br>`GET /preventivos/componentes/{code}`<br>`POST /preventivos/componentes/{code}/correccion`<br>`POST /preventivos/componentes/agrupados/correccion`<br>`PATCH /preventivos/componentes/{code}/estado` | Catálogo operativo sobre Maestro/Plan y códigos observados en Salidas; equivalencias/clasificación y disponibilidad independientes. |
| workspace | [ComponentWorkspace.tsx](../../../apps/web/src/ComponentWorkspace.tsx) · `ComponentWorkspace` L29<br>[WorkspaceDialogs.tsx](../../../apps/web/src/WorkspaceDialogs.tsx) · `WorkspaceDialogs` L14<br>[ComponentLegacyEditor.tsx](../../../apps/web/src/ComponentLegacyEditor.tsx) · `WorkspaceEditor` L48 | `GET /preventivos/componentes/mesa/configuracion`<br>`GET /preventivos/componentes/mesa/bandeja`<br>`PATCH /preventivos/componentes/mesa/configuracion`<br>`POST /preventivos/componentes/mesa/mover`<br>`POST /preventivos/componentes/mesa/variantes/{identity}/eliminar`<br>`POST /preventivos/componentes/compatibilidades/variantes`<br>`PUT /preventivos/componentes/compatibilidades/variantes/{identity}` | Productos y uso es la autoridad de estructura. Arrastrar y Mover a comparten operación. |
| compat | [TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `CodeCompatibilityDialog` L498<br>[TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `VariantCompatibilityDialog` L590<br>[TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `ComponentRuleDialog` L1212<br>[TechnicalCompatibility.tsx](../../../apps/web/src/TechnicalCompatibility.tsx) · `CompatibilityResults` L1467<br>[OilProposals.tsx](../../../apps/web/src/OilProposals.tsx) · `OilProposals` L6 | `GET /preventivos/componentes/compatibilidades/configuracion`<br>`GET /preventivos/componentes/compatibilidades/resultados`<br>`GET /preventivos/componentes/compatibilidades/propuestas`<br>`POST /preventivos/componentes/compatibilidades/lote`<br>`POST /preventivos/componentes/compatibilidades/simular` | Declaraciones explícitas actuales, simulación y publicación independiente de compatibilidad. |
| keywords | [WorkspaceDialogs.tsx](../../../apps/web/src/WorkspaceDialogs.tsx) · `WorkspaceDialogs` L14<br>[ComponentWorkspace.tsx](../../../apps/web/src/ComponentWorkspace.tsx) · `ComponentWorkspace` L29 | `PATCH /preventivos/componentes/mesa/configuracion`<br>`GET /preventivos/componentes/mesa/bandeja`<br>`PUT /preventivos/componentes/compatibilidades/variantes/{identity}/palabras-clave` | Patrones/sugerencias sin clasificar; guardar patrones no clasifica ni cambia reglas técnicas. |
| freq | [WorkspaceFrequencies.tsx](../../../apps/web/src/WorkspaceFrequencies.tsx) · `WorkspaceFrequencies` L10<br>[WorkspaceFrequencyException.tsx](../../../apps/web/src/WorkspaceFrequencyException.tsx) · `WorkspaceFrequencyException` L25<br>[ComponentWorkspace.tsx](../../../apps/web/src/ComponentWorkspace.tsx) · `ComponentWorkspace` L29 | `POST /preventivos/componentes/mesa/frecuencias/simular`<br>`PATCH /preventivos/componentes/mesa/configuracion` | Frecuencia general/variante/excepción técnica en workspace; datos heredados conservados como transición. |
| minimum | [MinimumChange.tsx](../../../apps/web/src/MinimumChange.tsx) · `MinimumChange` L42 | `GET /preventivos/componentes/mesa/cantidades-minimas`<br>`PUT /preventivos/componentes/mesa/cantidades-minimas` | Mínimo código > variante > componente > Excel; editor separado, con versiones. |
| consumption | [WorkspaceConsumption.tsx](../../../apps/web/src/WorkspaceConsumption.tsx) · `WorkspaceConsumption` L113 | `GET /preventivos/componentes/mesa/salidas`<br>`PUT /preventivos/componentes/mesa/consumo` | Tipo de control, capacidad/cupo/unidad y ventana existentes; no umbrales de severidad. |
| plans | [Components.tsx](../../../apps/web/src/Components.tsx) · `FamilyPlanView` L618<br>[Components.tsx](../../../apps/web/src/Components.tsx) · `PlanSubstituteEditor` L502<br>[Components.tsx](../../../apps/web/src/Components.tsx) · `SequenceIntervalEditor` L957 | `GET /preventivos/componentes/planes`<br>`POST /preventivos/componentes/planes/sustitutos`<br>`POST /preventivos/componentes/planes/secuencia/intervalo`<br>`POST /preventivos/componentes/planes/secuencia/intervalo/restaurar` | Plan por familia y secuencia MP. No duplicar aquí editor de frecuencia del producto. |
| history | [Components.tsx](../../../apps/web/src/Components.tsx) · `ComponentHistoryView` L1905<br>[WorkspaceDialogs.tsx](../../../apps/web/src/WorkspaceDialogs.tsx) · `WorkspaceDialogs` L14 | `GET /preventivos/componentes/historial`<br>`POST /preventivos/componentes/correcciones/{kind}/{correction_id}/deshacer` | Auditoría y deshacer con motivo/versión; historial contextual reutiliza el mismo lector. |
| analysis | [Analysis.tsx](../../../apps/web/src/Analysis.tsx) · `AnalysisGeneralView` L138<br>[AnalysisComponent.tsx](../../../apps/web/src/AnalysisComponent.tsx) · `AnalysisComponentView` L85 | `GET /analisis/general`<br>`GET /analisis/componentes` | Movimientos y resúmenes publicados de Salidas; costes referenciales, no contables. |
| repeat | [Analysis.tsx](../../../apps/web/src/Analysis.tsx) · `RepeatedOutputsView` L590<br>[Analysis.tsx](../../../apps/web/src/Analysis.tsx) · `RepeatedCaseDetail` L479 | `GET /analisis/salidas-repetidas` | Investigación histórica por reglas publicadas; distinta de atención de Alertas. |
| historical | [HistoricalLife.tsx](../../../apps/web/src/HistoricalLife.tsx) · `HistoricalLifeView` L284<br>[HistoricalLife.tsx](../../../apps/web/src/HistoricalLife.tsx) · `IntervalDetail` L119 | `GET /analisis/vida-historica`<br>`GET /analisis/vida-historica/intervalos` | Intervalos históricos, exclusiones y tasas históricas; no ventana actual de líquidos. |
| liquid | [LiquidConsumption.tsx](../../../apps/web/src/LiquidConsumption.tsx) · `LiquidConsumption` L78<br>[LiquidConsumption.tsx](../../../apps/web/src/LiquidConsumption.tsx) · `LiquidDetail` L312 | `GET /ficha/consumo-liquidos/opciones`<br>`GET /ficha/consumo-liquidos/ranking`<br>`GET /ficha/consumo-liquidos/padrones/{padron}`<br>`GET /ficha/consumo-liquidos/padrones/{padron}/salidas` | Hechos diarios publicados, 15.000 km, GLN US y referencia familiar/flota excluyendo propio bus. |
| projection | [Projection.tsx](../../../apps/web/src/Projection.tsx) · `Projection` L168<br>[Projection.tsx](../../../apps/web/src/Projection.tsx) · `VehicleLines` L106 | `GET /proyeccion/preventiva/resumen`<br>`GET /proyeccion/preventiva/vehiculos`<br>`GET /proyeccion/preventiva/demanda`<br>`GET /proyeccion/preventiva/vehiculos/{padron}` | Proyección preventiva publicada, páginas y demanda global; no stock ni demanda histórica externa. |
| alerts | [OperationalAlerts.tsx](../../../apps/web/src/OperationalAlerts.tsx) · `OperationalAlerts` L32<br>[OperationalAlerts.tsx](../../../apps/web/src/OperationalAlerts.tsx) · `AlertDetail` L250 | `GET /alertas/resumen`<br>`GET /alertas`<br>`GET /alertas/{alert_id}`<br>`GET /alertas/{alert_id}/evidencia`<br>`POST /alertas/{alert_id}/acciones` | Casos, episodios y atención únicos; temporalidad y publicación de Alertas. |
| criteria | [AlertConfiguration.tsx](../../../apps/web/src/AlertConfiguration.tsx) · `AlertConfiguration` L15<br>[AlertConfiguration.tsx](../../../apps/web/src/AlertConfiguration.tsx) · `SettingsEditor` L59 | `GET /alertas/configuracion`<br>`POST /alertas/configuracion/simular`<br>`GET /alertas/configuracion/simular/{simulation_id}`<br>`PUT /alertas/configuracion`<br>`PUT /alertas/configuracion/componentes/{subject_id}` | Criterios globales o por sujeto componente/sistema; simulación del borrador antes de guardar. |
| intervention | [Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `Interventions` L560<br>[Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `InterventionForm` L285<br>[Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `InterventionVehicleFields` L60<br>[Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `InterventionLife` L160 | `GET /ficha/intervenciones`<br>`GET /ficha/intervenciones/opciones`<br>`GET /ficha/intervenciones/kilometraje`<br>`GET /ficha/intervenciones/frecuencias`<br>`POST /ficha/intervenciones`<br>`POST /ficha/intervenciones/{identity}/anular` | Registro externo, vida asignada, cantidad, idempotencia y anulación versionada; no salidas ERP. |
| campaign | [Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `Interventions` L560<br>[Interventions.tsx](../../../apps/web/src/Interventions.tsx) · `InterventionForm` L285 | `GET /ficha/intervenciones/campanas`<br>`POST /ficha/intervenciones/campanas`<br>`PUT /ficha/intervenciones/campanas/{identity}`<br>`POST /ficha/intervenciones` | La plantilla y su ejecución son operaciones distintas; reutilizar InterventionForm sin copiarlo. |
| import | [ExcelImport.tsx](../../../apps/web/src/ExcelImport.tsx) · `ExcelImport` L47<br>[views.tsx](../../../apps/web/src/views.tsx) · `BatchList` L125 | `GET /preventivos/importaciones`<br>`GET /preventivos/importaciones/excel`<br>`POST /preventivos/importaciones/excel`<br>`GET /preventivos/importaciones/excel/{job_id}`<br>`PUT /preventivos/importaciones/excel/{job_id}/archivos/{file_name}`<br>`POST /preventivos/importaciones/excel/{job_id}/validar`<br>`POST /preventivos/importaciones/excel/{job_id}/confirmar`<br>`POST /preventivos/importaciones/excel/{job_id}/descartar` | Carga, revisión, confirmación y worker existentes. Mantener catálogo real de archivos admitidos. |
| publication | [publicationState.ts](../../../apps/web/src/publicationState.ts) · `usePublicationObserver` L32 | `GET /preventivos/publicaciones/estado` | Estado pequeño; no recalcular ni descargar todos los módulos al navegar. |
| legacyAlerts | [views.tsx](../../../apps/web/src/views.tsx) · `AlertList` L9<br>[Operations.tsx](../../../apps/web/src/Operations.tsx) · `AlertActionForm` L487<br>[VehicleDetail.tsx](../../../apps/web/src/VehicleDetail.tsx) · `VehicleDetail` L19 | `GET /preventivos/alertas`<br>`GET /preventivos/padrones/{padron}/alertas`<br>`POST /preventivos/alertas/{alert_id}/acciones` | Identidades legacy y acciones existentes. Acceso principal de Preventivos ya redirige a Alertas severas. |
| session | [session.tsx](../../../apps/web/src/session.tsx) · `SessionBoundary` L123<br>[session.tsx](../../../apps/web/src/session.tsx) · `Freshness` L55 | `POST /auth/login`<br>`GET /auth/me`<br>`POST /auth/logout`<br>`POST /auth/password`<br>`GET /system/sources`<br>`GET /system/ingestions`<br>`POST /system/ingestions/{capture_id}/retry` | Sesión y estado de fuentes existentes; no configurar oficina ni exponer herramientas de cuentas CLI. |

## 4. Inventario de superficies y acciones

Decisiones: **conservar** mantiene función/contrato; **trasladar** cambia su ubicación;
**unificar** reúne accesos sobre una implementación; **sustituir** reemplaza la superficie
preservando las funciones asignadas. El área de destino es dueña del editor. Fuente y
perfil se consultan en las secciones 3 y 5. Una acción de apertura sigue llevando a
su editor único aunque se ofrezca desde otra área.

### Inicio

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| U01 · Inicio: selector actual (pantalla) | sustituir → Inicio | `nav` · NAV · **R** | Consulta: Elegir módulo; Ir a Inicio | Resumen operativo futuro sin duplicar lectores ni editores. |
| U02 · Navegación global, local, móvil y ancestros (navegación) | unificar → Inicio | `nav` · NAV · **R** | Consulta: Cambiar módulo; Plegar/desplegar; Menú móvil; Ancestro; Atrás/Adelante; Enlace directo | Seis áreas; barra desplegada por defecto. Mismos permisos en ambas distribuciones. |
| U03 · Actualizar vista, avisos y recuperación de carga (estado) | conservar → Inicio | `publication` · NAV · **R** | Consulta: Actualizar consulta; Reintentar lectura; Cerrar aviso; Recuperar módulo; Consultar estado pequeño | Mantener última publicación válida; no disparar cálculo por navegar. |
| U04 · Página no encontrada (estado) | conservar → Inicio | `nav` · NAV · **R** | Consulta: Volver a Inicio | No aceptar cualquier URL desconocida ni transformar un identificador inválido en primer registro. |

### Utilidades de sesión

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| U05 · Acceso, contraseña y sesión (formulario) | conservar → Mi cuenta | `session` · SESSION · **SELF** | Consulta: Consultar perfil; Cerrar sesión. Escritura: Ingresar; Cambiar contraseña |  |

### Alertas

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| A01 · Bandeja severa y resúmenes (pantalla) | conservar → Bandeja | `alerts` · ALERT · **R** | Consulta: Filtrar tipo/estado/sujeto/texto; Paginar; Abrir caso; Actualizar publicación |  |
| A02 · Caso severo, evidencia e historial (diálogo) | conservar → Bandeja | `alerts` · ALERT · **R** | Consulta: Ver hechos y episodio; Paginar evidencia; Ver acciones; Abrir vehículo; Abrir catálogo; Abrir investigación | Caso/episodio únicos; enlaces de líquidos y repeticiones conservan publicación, periodo y retorno. |
| A03 · Atención del caso severo (formulario) | conservar → Bandeja | `alerts` · ALERT · **RW** | Consulta: Revisar estado actual. Escritura: Guardar atención con motivo y versión | 409 conserva borrador; no crear acciones ficticias al abrir o navegar. |
| A04 · Criterios globales y por componente/sistema (pantalla) | conservar → Criterios de severidad | `criteria` · CRITERIA · **RW** | Consulta: Elegir alcance; Consultar umbrales y vigencias. Escritura: Editar umbrales |  |
| A05 · Simular criterios, guardar o usar general (formulario) | conservar → Criterios de severidad | `criteria` · CRITERIA · **RW** | Consulta: Consultar simulación y publicación. Escritura: Simular borrador; Guardar con motivo y versión; Restaurar a general con simulación vigente | No reutilizar simulación de otro borrador, revisión o publicación. |

### Flota

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| F01 · Lista y selección automática de vehículos (pantalla) | trasladar → Vehículos | `ficha` · FV · **R** | Consulta: Buscar padrón exacto; Filtrar familia/estado operativo; Paginar; Abrir ficha; Ver lista; Recordar último padrón |  |
| F02 · Ficha por padrón y sistemas (pantalla) | unificar → Ficha del vehículo | `ficha` · BUS · **R** | Consulta: Cambiar padrón; Ver estado de piezas; Abrir sistema; Todos los sistemas; Buscar pieza; Filtrar estados; Ver procedencia y corte | Única ficha canónica; no confundir componente/sistema con identidad del código. |
| F03 · Detalle de pieza del bus y salidas bajo mínimo (diálogo) | conservar → Ficha del vehículo | `ficha` · BUS · **R** | Consulta: Consultar progreso y evidencia; Paginar salidas inferiores al mínimo; Abrir compatibilidad en Catálogo; Ir a trabajos; Abrir registro de intervención |  |
| F04 · Datos técnicos efectivos del bus (pantalla) | conservar → Ficha del vehículo | `tech` · BUS, TECH · **R** | Consulta: Consultar valor, procedencia y discrepancia |  |
| F05 · Corrección/restauración técnica por atributo (formulario) | conservar → Ficha del vehículo | `tech` · BUS, TECH · **RW** | Consulta: Consultar opciones y corrección previa. Escritura: Guardar atributo verificado; Restaurar dato importado con motivo/versión | No trasladar este editor a Catálogo técnico compartido. |
| F06 · Componentes en toda la flota (pantalla) | trasladar → Estado de piezas | `ficha` · PIECES · **R** | Consulta: Buscar componente; Filtrar sistemas; Paginar; Abrir identidad componente/sistema |  |
| F07 · Estado de pieza por código y bus (pantalla) | trasladar → Pieza en la flota | `ficha` · PIECE · **R** | Consulta: Elegir Todos/código exacto; Filtrar familia/estado; Paginar padrones; Abrir bus; Consultar análisis; Abrir gestión del producto |  |
| F08 · Último uso del código en un bus (diálogo) | conservar → Pieza en la flota | `ficha` · PIECE · **R** | Consulta: Consultar uso abierto/cerrado; Ver código, descripción y evidencia | No afirmar instalación física ni reabrir uso cerrado por cambio de otro código. |
| F09 · Selección y comparación de críticos (pantalla) | trasladar → Comparar críticos | `ficha` · CRIT · **R** | Consulta: Elegir alcance manual/plan; Buscar/seleccionar componentes; Quitar selección; Filtrar familias/estados; Ordenar; Paginar; Desplegar padrón y pieza |  |
| F10 · Histórico por intervalos (pantalla) | trasladar → Histórico por intervalos | `historical` · HL · **R** | Consulta: Seleccionar componente/sistema; Elegir familia/código/condición únicos; Agrupar; Paginar; Abrir intervalos |  |
| F11 · Detalle de intervalos válidos/excluidos (diálogo) | conservar → Histórico por intervalos | `historical` · HL · **R** | Consulta: Cambiar válido/excluido/todos; Paginar; Consultar evidencia y cantidades | Fijar cálculo del panel; no reevaluar con reglas actuales. |
| F12 · Ranking de consumo de líquidos (pantalla) | trasladar → Consumo de líquidos | `liquid` · LIQ · **R** | Consulta: Seleccionar líquido y corte; Filtrar familia/comparables; Paginar; Abrir padrón; Actualizar publicación |  |
| F13 · Histórico mensual de consumo (diálogo) | conservar → Consumo de líquidos | `liquid` · LIQ · **R** | Consulta: Elegir 3/6/12 meses; Consultar tasa/referencia; Abrir evidencia del mes; Cerrar y recuperar foco |  |
| F14 · Evidencia ERP del consumo (detalle) | conservar → Consumo de líquidos | `liquid` · LIQ · **R** | Consulta: Elegir periodo mensual; Paginar salidas; Consultar código/OT/unidad original | No confundir sus tasas con Vida histórica ni el detector de repeticiones. |

### Mantenimiento

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| M01 · Estado preventivo por padrón (pantalla) | trasladar → Programación | `pv` · PV · **R** | Consulta: Buscar placa/padrón; Filtrar familia/estado/próximo MP; Ordenar; Paginar; Abrir próximo MP |  |
| M02 · Detalle preventivo y procedencia (diálogo) | unificar → Programación | `pv` · PV · **R** | Consulta: Consultar anclas/km/estado; Ver incidencias; Abrir ficha canónica de Flota | Extraer detalle de mantenimiento de VehicleDetail; no crear otra ficha general. |
| M03 · Paquete del próximo MP (detalle) | conservar → Programación | `mp` · PV · **R** | Consulta: Consultar cambios/tareas/pendientes; Pestañas del paquete; Abrir repuesto, frecuencia, compatibilidad y evidencia |  |
| M04 · Detalle de producto del paquete MP (diálogo) | conservar → Programación | `mp` · PV · **R** | Consulta: Ver código/alternativas/evidencia; Abrir gestión única de Catálogo |  |
| M05 · Registro de ejecución MP (formulario) | unificar → Programación | `mp` · PV · **RW** | Consulta: Consultar plan vigente. Escritura: Registrar padrón/MP/fecha/OT/notas/estado; Marcar actividades y observación por no realizadas | Único MaintenanceForm desde programación, bus y atajos. Mantener bloqueo ante resultado de escritura incierto. |
| M06 · Historial MP por bus (detalle) | unificar → Trabajos | `pv` · PV · **R** | Consulta: Consultar origen/estado/observaciones/checklist; Abrir confirmación o anulación | Lector actual por bus. Listado global MP pendiente GAP02; no escanear todos los buses. |
| M07 · Confirmar/anular MP registrado (formulario) | conservar → Trabajos | `mp` · PV · **RW** | Consulta: Consultar registro y elegibilidad. Escritura: Confirmar pendiente; Anular con motivo/versión | No editar ni anular fuentes Excel; conservar ventanas y reglas existentes. |
| M08 · Previsión de próximos MP (pantalla) | trasladar → Previsión y demanda | `projection` · PROJ · **R** | Consulta: Filtrar vehículos por familia/texto; Paginar; Expandir repuestos; Actualizar publicación |  |
| M09 · Demanda global y repuestos paginados (detalle) | conservar → Previsión y demanda | `projection` · PROJ · **R** | Consulta: Cambiar próximos MP/demanda; Paginar demanda; Paginar repuestos de padrón; Ver costes parciales | Demanda no se filtra por búsqueda/familia de vehículos; conservar horizonte contractual. |
| M10 · Lista de intervenciones externas (pantalla) | trasladar → Trabajos | `intervention` · INT · **R** | Consulta: Buscar padrón; Paginar; Ver campaña, cantidad, vida, fecha/km y estado |  |
| M11 · Registrar reparación/reemplazo externo (formulario) | unificar → Trabajos | `intervention` · INT · **RW** | Consulta: Previsualizar km por bus/fecha; Consultar frecuencia y vida efectiva. Escritura: Añadir/quitar padrones; Registrar componentes, cantidad, condición, vida, código opcional y observaciones | Mismo InterventionForm desde pieza, trabajos y campañas; no inventa consumo ERP. |
| M12 · Anular intervención externa (formulario) | conservar → Trabajo registrado | `intervention` · INT · **RW** | Consulta: Consultar registro. Escritura: Anular con motivo/versión | Detalle por ID pendiente; mantener acción en fila existente hasta tener lector GAP02. |
| M13 · Campañas existentes (pantalla) | trasladar → Campañas | `campaign` · INT · **R** | Consulta: Consultar plantillas y componentes; Abrir campaña; Añadir padrones |  |
| M14 · Crear/editar plantilla de campaña (formulario) | unificar → Campaña | `campaign` · INT · **RW** | Consulta: Consultar plantilla y versión. Escritura: Guardar nombre/notas/componentes/condición/cantidad/vida; Editar plantilla existente | Guardar plantilla no registra ejecución. Versiones y cantidades conservadas. |
| M15 · Aplicar campaña a padrones (formulario) | unificar → Campaña | `campaign` · INT · **RW** | Consulta: Consultar plantilla; Previsualizar vida/km por bus. Escritura: Añadir/quitar padrones con fechas/km; Registrar ejecución idempotente | Se reutiliza InterventionForm con campaign; detalle de participantes/ejecuciones requiere GAP01. |
| M16 · Planes por familia y MP (pantalla) | trasladar → Planes preventivos | `plans` · PLAN · **R** | Consulta: Elegir familia/MP; Consultar secuencia ordinaria/extraordinaria; Filtrar/buscar actividades; Abrir detalle |  |
| M17 · Editar/restaurar recorrido entre MP (formulario) | conservar → Planes preventivos | `plans` · PLAN · **RW** | Consulta: Consultar transición y buses afectados. Escritura: Guardar intervalo versionado; Restaurar intervalo con motivo |  |
| M18 · Sustitutos de código del plan (formulario) | conservar → Planes preventivos | `plans` · PLAN · **RW** | Consulta: Consultar repuesto y sustitutos. Escritura: Añadir/quitar sustitutos permitidos; Guardar con versión | No es equivalencia de producto ni otro editor de frecuencias. |
| L01 · Atención legacy por padrón (formulario) | conservar → Programación | `legacyAlerts` · LEGACY_ALERT, PV · **RW** | Consulta: Consultar alertas y acciones existentes; Filtrar atención/página en lector legacy. Escritura: Registrar acción legacy con motivo/versión | Solo acceso contextual existente; no genera segunda bandeja severa ni migra acciones a otra identidad. |

### Catálogo

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| C01 · Componentes controlados (pantalla) | trasladar → Componentes | `catalog` · CAT · **R** | Consulta: Buscar componente/código; Filtrar sistema/familia; Ordenar; Paginar; Abrir gestión |  |
| C02 · Catálogo de códigos ERP (pantalla) | unificar → Códigos ERP | `catalog` · CAT · **R** | Consulta: Buscar código/descripción; Filtrar componente/sistema/familia/estado/actividad; Ordenar; Paginar; Abrir código | Vista del mismo catálogo, sin editor duplicado. |
| C03 · Pendientes actuales: pending/conflict/unclassified (pantalla) | conservar → Códigos ERP | `catalog` · CAT · **R** | Consulta: Consultar problemas; Filtrar estados de revisión; Paginar 30; Abrir código | Composición de revisión conservada; solo unclassified alimenta Por clasificar. |
| C04 · Código ERP: Datos y procedencia (diálogo) | conservar → Código ERP | `catalog` · CAT · **RW** | Consulta: Consultar Maestro/Plan/descripciones ERP; Ver equivalentes; Ver disponibilidad. Escritura: Corregir componente/sistema y equivalencias explícitas con versión |  |
| C05 · Código ERP: Uso y Frecuencia (detalle) | unificar → Código ERP | `catalog` · CAT, CW · **R** | Consulta: Ver uso heredado/propio; Abrir regla; Ver frecuencia actual y procedencia; Ir al editor único | Frecuencia enlaza al workspace; no crear otra implementación de jerarquía. |
| C06 · Dejar de usar/reactivar código (formulario) | unificar → Código ERP | `catalog` · CAT · **RW** | Consulta: Consultar estado y versión. Escritura: Guardar disponibilidad con motivo/versión | Casilla de mesa y diálogo del código comparten PATCH de estado; no desclasifica ni solicita recálculo. |
| C07 · Gestión del componente: tres secciones (diálogo) | trasladar → Gestión del componente | `workspace` · CAT, CW · **R** | Consulta: Productos y uso; Frecuencias; Control de salidas; Buscar código/producto; Consultar publicación | Convertir en página de gestión; mantener formularios breves en diálogo y misma lógica. |
| C08 · Nombre y sistema del componente (formulario) | conservar → Gestión del componente | `workspace` · CAT, CW · **RW** | Consulta: Consultar identidad actual. Escritura: Editar nombre/sistema con concurrencia; Definir sistema faltante | La mudanza no ejecuta renombrados ni adapta identidades guardadas. |
| C09 · Añadir, desasociar o mover código (formulario) | unificar → Gestión del componente | `workspace` · CAT, CW · **RW** | Consulta: Elegir destino explícito; Buscar código sin clasificar. Escritura: Asociar código; Desasociar; Arrastrar; Mover a variante/directo/componente | Una operación agrupada atómica; mantener expected_batch_key/versiones, sin selección múltiple nueva. |
| C10 · Crear/renombrar/eliminar variante (formulario) | conservar → Gestión del componente | `workspace` · CAT, CW · **RW** | Consulta: Consultar variantes. Escritura: Crear nombre; Renombrar; Eliminar con confirmación | Eliminar conserva códigos en componente y excepciones propias; no crea subvariantes. |
| C11 · Regla de compatibilidad general (formulario) | conservar → Gestión del componente | `compat` · CW · **RW** | Consulta: Consultar alternativas y perfiles. Escritura: Editar condiciones OR/AND; Simular; Guardar regla general |  |
| C12 · Compatibilidad compartida de variante (formulario) | conservar → Gestión del componente | `compat` · CW · **RW** | Consulta: Consultar herencia y excepciones. Escritura: Editar regla compartida; Simular; Guardar sin cambiar excepciones propias |  |
| C13 · Regla propia o heredada de código (formulario) | unificar → Gestión del componente | `compat` · CW · **RW** | Consulta: Ver regla y vehículos; Paginar resultados; Filtrar estado/perfil. Escritura: Definir excepción; Usar compartida; Simular; Guardar borrador vigente | Accesos desde código, mesa y ficha usan el mismo CodeCompatibilityDialog. |
| C14 · Palabras clave de componente/variante (formulario) | conservar → Gestión del componente | `keywords` · CW · **RW** | Consulta: Consultar patrones y coincidencias. Escritura: Añadir/quitar/guardar patrones | WorkspaceDialogs es el editor alcanzable; VariantKeywordsDialog queda como código auxiliar sin acceso actual. |
| C15 · Bandeja y sugerencias Sin clasificar (detalle) | unificar → Por clasificar | `keywords` · CW, CAT · **RW** | Consulta: Buscar; Elegir sugeridas/todas/descartadas; Paginar; Ver ambigüedad y destino sugerido. Escritura: Asociar explícitamente; Descartar; Restaurar sugerencia | Vista general y bandeja contextual comparten consulta/acción; no deducir compatibilidad desde palabras. |
| C16 · Frecuencia general y por variante (formulario) | conservar → Gestión del componente | `freq` · CW · **RW** | Consulta: Consultar frecuencia efectiva/origen; Consultar simulación. Escritura: Editar general/variante; Usar herencia; Simular antes de guardar | No cambiar secuencia MP ni crear frecuencias ficticias desde el prototipo. |
| C17 · Excepciones técnicas por variante (formulario) | conservar → Gestión del componente | `freq` · CW, TECH · **RW** | Consulta: Consultar condiciones y perfiles afectados. Escritura: Crear/editar excepción; Eliminar con confirmación; Guardar con versión y simulación |  |
| C18 · Transición de frecuencias y restricciones previas (formulario) | conservar → Gestión del componente | `workspace` · CW · **RW** | Consulta: Consultar frecuencias heredadas por código/familia; Revisar familias permitidas previas. Escritura: Restaurar ajuste previo o restricción mediante operación existente | No reintroducir en navegación principal editores nuevos por familia/código retirados; preservar accesos transitorios existentes. |
| C19 · Cantidad mínima por general/variante/código (formulario) | conservar → Gestión del componente | `minimum` · CW · **RW** | Consulta: Desplegar valores y procedencia. Escritura: Editar excepción o general; Restaurar herencia/Excel con versiones |  |
| C20 · Control de salidas: piezas, varias unidades, líquidos (formulario) | conservar → Gestión del componente | `consumption` · CW · **RW** | Consulta: Consultar política y diferencias; Ver salidas recientes. Escritura: Editar tipo/unidad/cupo/capacidad/ventana existentes; Guardar o cancelar | Etiqueta nueva Control de salidas; mantiene reglas históricas y controles independientes de severidad. |
| C21 · Propuestas de aceite (diálogo) | conservar → Gestión del componente | `compat` · CW · **R** | Consulta: Consultar propuestas y códigos por revisar | Acceso contextual actual de ACEITE MOTOR; no aplicar inicializaciones al reorganizar. |
| C22 · Historial contextual y global del catálogo (pantalla) | unificar → Historial del catálogo | `history` · HISTORY · **R** | Consulta: Consultar antes/después, actor, motivo y entidad; Abrir historial contextual | Un lector; filtrar por identidad/códigos sin mezclar homónimos. Global conserva todo historial existente. |
| C23 · Deshacer corrección de catálogo (formulario) | conservar → Historial del catálogo | `history` · HISTORY · **RW** | Consulta: Consultar corrección seleccionada. Escritura: Deshacer con motivo/versión y conflicto |  |
| C24 · Valores y alias técnicos compartidos (formulario) | trasladar → Catálogos técnicos | `tech` · TECH · **RW** | Consulta: Elegir atributo; Consultar valores/alias. Escritura: Crear valor; Declarar/actualizar alias con versión | Traslado implementado el 2026-11-11 en `/app/catalogo/tecnicos`, reutilizando CatalogTools y dejando enlace/regreso desde la ficha. |

### Datos

| ID / superficie | Decisión y destino | Fuente / estado / permiso | Consultas y acciones | Límite |
| --- | --- | --- | --- | --- |
| U06 · Estado de fuentes y publicaciones (utilidad) | unificar → Actualización de datos | `session` · SESSION · **R** | Consulta: Consultar estado por fuente; Último día correcto | La utilidad global abre el mismo seguimiento de Datos; stock solo conserva estado/archivo, no crea módulo operativo nuevo. |
| U07 · Seguimiento y reintento de ingestas (formulario) | trasladar → Actualización de datos | `session` · SESSION · **ADMIN** | Consulta: Consultar intentos y errores. Escritura: Reintentar captura | Conservar capacidad de oficina ya habilitada; no configurarla ni activarla aquí. |
| D01 · Resumen de salidas ERP (pantalla) | unificar → Salidas ERP | `analysis` · AG · **R** | Consulta: Filtrar fechas/familias/sistemas/componentes/padrones; Cambiar ranking y métrica; Cambiar evolución; Limpiar filtros |  |
| D02 · Salidas por componente/sistema (pantalla) | unificar → Salidas ERP | `analysis` · AC · **R** | Consulta: Seleccionar identidad; Filtrar periodo/familia/padrón/condición/unidad; Cambiar ranking; Ver movimientos; Abrir Histórico | El lector actual devuelve resúmenes/movimientos; consulta ERP detallada paginada transversal depende de GAP05. |
| D03 · Investigación de repeticiones (pantalla) | trasladar → Repeticiones | `repeat` · REPEAT · **R** | Consulta: Filtrar familia/componente/padrón/tipo/severidad; Paginar; Abrir caso |  |
| D04 · Evidencia del caso histórico repetido (diálogo) | conservar → Repeticiones | `repeat` · REPEAT · **R** | Consulta: Consultar eventos/OTs/códigos/km/cupo/referencia; Cerrar al mismo caso/lista | No ofrece nuevo editor de atención. Enlace a Alertas solo si existe identidad de episodio relacionada. |
| D05 · Carga y revisión de archivos Excel (formulario) | trasladar → Importaciones | `import` · IMPORT · **RW** | Consulta: Ver archivos admitidos y límites; Consultar estado de carga. Escritura: Elegir fuentes completas; Crear carga; Subir archivos; Validar; Reintentar misma carga; Descartar |  |
| D06 · Confirmación y resultado de importación (formulario) | conservar → Revisión de importación | `import` · IMPORT · **RW** | Consulta: Ver tablas/filas/fechas/errores/advertencias; Consultar trabajo y publicación. Escritura: Aceptar revisión y confirmar una vez; Descartar; Revalidar según estado | Idempotencia existente; no automatizar aceptación de advertencias ni inventar importaciones de prueba. |
| D07 · Historial de lotes e importaciones (pantalla) | unificar → Importaciones | `import` · IMPORT · **R** | Consulta: Consultar lotes, estados, conteos y errores; Recuperar trabajo por ID | Selección por ID requiere conectar GET ya existente; hoy la UI se centra en último job y BatchList. |

### Código auxiliar y funciones fuera del alcance

- VariantKeywordsDialog conserva código sin importación actual; editor alcanzable de patrones = WorkspaceDialogs.
- ComponentLegacyEditor contiene tipos antiguos no ofrecidos en todos los recorridos; conservar transiciones alcanzables sin reactivar editores retirados.
- Endpoints de capacidad/version/productos/referencias y scripts CLI no crean pantallas por sí solos.
- Stock no tiene sección operativa en esta copia; solo seguimiento de fuente ya existente.
- Funciones XLSM aún pendientes no se incorporan al inventario como implementadas.

No se añaden funciones pendientes del XLSM (engrases completos, overhaul, demanda
histórica externa, etc.), una pantalla de Stock ni administración libre de PostgreSQL.
Los endpoints sin entrada web independiente conservan su contrato sin inventarles menús.
`retained_api_only` en el JSON enumera esos contratos de compatibilidad/servicio,
incluidos lectores alternativos y utilidades sin pantalla propia.

## 5. Filtros, selección y publicación

La primera columna enumera parámetros que el código **ya** guarda en URL. La segunda
expone el estado actualmente local: recargar no lo reconstruye necesariamente.
La columna futura es el contrato a implementar y verificar, no una garantía actual.
El inventario conserva las diferencias deliberadas entre parámetros homónimos.

| Perfil | URL actual | Estado local actual | Contrato futuro / límite |
| --- | --- | --- | --- |
| NAV | Ninguno. | Selector de módulos, plegado escritorio/móvil, foco. |  Conservar preferencia allin.navigation.sidebar.v1; módulos no son roles. |
| PV | `query`, `family`, `states`, `nextMps`, `sort`, `offset`, `vehicle` | Registro MP y borrador; cálculo seleccionado por panel. | calculation_id para enlace fijado; contexto de retorno. 25 vehículos por página; arrays repetidos y vacíos explícitos. |
| FV | `query`, `family`, `operationalStatus`, `offset`, `lista` | Último padrón allin.ficha.last-padron. |  Entrada nueva de menú usa lista=1; alias antiguo sin lista conserva autoapertura actual. |
| BUS | `vehicleSection`, `componentQuery`, `system`, `state`, `focusedSystem` | Componente abierto y borrador técnico. | component_detail, entity_component/entity_system solo para apertura enlazable. vehicleSection=compatibility ya cae a components; no reactivar pestaña retirada. |
| PIECES | `query`, `system`, `offset` | Sin selección local adicional inventariada. |  La identidad del detalle está en entity_component y entity_system. |
| PIECE | `entity_component`, `entity_system`, `family`, `state`, `code`, `offset` | Detalle de uso de código y bus abierto. | calculation_id y use_detail solo cuando haya resolución publicada por identidad. code vacío = Todos; no convertirlo en cualquier código nuevo. |
| CRIT | `criticalScope`, `query`, `system`, `critical`, `states`, `family`, `operationalStatus`, `sort`, `offset` | Filas desplegadas y detalle. | calculation_id. critical es JSON repetido {component,system}; mantener selección y scope manual/preventive_plan. |
| CAT | `query`, `component`, `system`, `family`, `status`, `activity`, `sort`, `offset`, `edit_code`, `edit_component` | Pestaña de ERP y del workspace. | entity_component/entity_system; section=productos / frecuencias / control-salidas; codeTab; view=revision; limit=30 si viene de Pendientes. 50 filas salvo Pendientes=30. activity aquí es disponibilidad, no actividad del plan. |
| CW | `frequencyCode`, `compatibilityCode` | Búsqueda de mesa, bandeja suggested/all/discarded, página, variantes desplegadas, formulario, pestaña. | section y búsqueda/página de mesa con claves propias (inboxQuery,inboxView,inboxOffset). componentSection está retirado. El setter actual solo trata vehicle/edit_code/edit_component como entidad: otros cambios de clave pueden borrar offset. Separar página padre antes del traslado; no serializar formularios. |
| PLAN | `planFamily`, `planMp`, `activitySearch`, `activityRole`, `activityMp`, `activity` | Transición o detalle de actividad abierto. | sequence, part_detail si hay clave estable. activity es aquí detalle de actividad del plan, no disponibilidad de código. |
| HISTORY | Ninguno. | Motivo de deshacer y aviso. | entity_component/entity_system/code para contexto; no filtrar solo por nombre. El historial global y el contextual usan el mismo lector y operación deshacer. |
| AG | `dateFrom`, `dateTo`, `family`, `system`, `component`, `padron`, `rankingDimension`, `rankingMetric`, `evolutionView` | Sin selección local adicional inventariada. | view=resumen y calculation_id cuando el lector admita fijarlo. Conservar scope de totales y coste referencial. |
| AC | `component`, `system`, `dateFrom`, `dateTo`, `family`, `padron`, `condition`, `unit`, `rankingDimension`, `rankingMetric` | Sin selección local adicional inventariada. | view=componente y calculation_id cuando sea soportado. component/system son únicos aquí, repetidos en Resumen. No aplanar arrays. |
| REPEAT | `family`, `component`, `padron`, `caseType`, `severity`, `offset` | Caso seleccionado. | case_id (id del resultado actual) + calculation_id para detalle, previa resolución acotada. No convertir los casos históricos en episodios severos ni agregarles atención independiente. |
| HL | `component`, `system`, `family`, `code`, `condition`, `groupBy`, `offset` | Intervalos abiertos; válido/excluido/todos y página; publicación del panel. | intervals=1, interval_status, interval_offset y calculation_id. condition=GLOBAL y familia/código únicos; no reutilizar estos parámetros como listas de Salidas. |
| LIQ | `liquid`, `until`, `family`, `view`, `vehicle` | offset del ranking, months=3/6/12, evidencia abierta, periodo y página. | offset, months, evidence, evidenceFrom/evidenceTo/evidenceOffset y calculation_id. 15.000 km y GLN US; days/from/unit antiguos no seleccionan ventana ni excluyen litros. |
| PROJ | `view`, `family`, `query`, `offset`, `demandOffset` | Cálculo fijado, vehículos desplegados y página de repuestos. | expanded_vehicle, partsOffset, calculation_id. view=upcoming/demand; vehículos=25, demanda/repuestos=50; familia/query no filtran demanda global. |
| ALERT | `kind`, `view`, `subject`, `query`, `offset`, `alert_case`, `target` | Publicación fijada, página de evidencia, motivo y borrador de atención. | calculation_id y evidenceOffset. 25 casos; target=mp se conserva desde Preventivos. No confundir view active/history con proyección o líquidos. |
| CRITERIA | Ninguno. | subject, borrador, versión, motivo, simulation_id y snapshot. | subject en URL; simulación y borrador solo memoria del editor. Cambiar un borrador invalida simulación. API de simulación POST requiere W. |
| INT | Ninguno. | padron, offset, campaña/operación seleccionada y borrador. | padron, offset, campaign_id y work_type en consultas; form/campaign en apertura; nunca fechas/notas de borrador. La UI actual no restaura estos filtros tras recarga; no declarar que ya lo hace. |
| IMPORT | Ninguno. | Archivos elegidos, job más reciente, progreso y aceptación. | jobId en ruta; job/subview como adaptador solo de consulta. No conservar archivos ni aceptación de advertencias en URL o almacenamiento de navegación. |
| TECH | Ninguno. | Atributo, alias, editor por padrón y borrador. | attribute en Catálogo técnico; dato del bus desde vehicleSection=technical. Nunca confundir alias compartido con corrección por padrón. |
| LEGACY_ALERT | `attention_status`, `alert_page` | Acción seleccionada. | Mantener lector legacy contextual en próximo MP; no traducir estados a episodios severos sin equivalencia. No crear otra bandeja severa. Estos controles siguen en AlertList/VehicleDetail aunque el acceso principal redirige. |
| SESSION | Ninguno. | Acceso, contraseña, error, estado de fuentes y reintento. |  Nunca contraseñas, csrf, cookies o archivos en navegación. Datos de oficina solo con capacidades ya habilitadas. |

### Apertura y cierre de formularios y detalles

No se vuelve enlazable un borrador. Solo identidades y selecciones pueden adquirir
los parámetros siguientes al implementar el traslado; las versiones se obtienen del
lector y permanecen en el comando de escritura. Los contextos pueden ser el origen
o el padre de cierre; no asignan otro editor responsable. La columna actual evita confundir
estado local con una capacidad de enlace profundo ya disponible.

| Caso / superficies | Contextos de entrada/cierre | Apertura futura | Estado actual / cierre |
| --- | --- | --- | --- |
| O01 · M05 | Programación, Ficha del vehículo | form=registrar-mp y padrón de la ruta/selección. | Registro abierto en estado local de App/VehicleDetail. Cerrar al mismo detalle/consulta; el padrón preseleccionado no cambia por navegar. |
| O02 · M07 | Trabajos, Programación | form=confirmar-mp o anular-mp; record_id identifica el registro. | MaintenanceTransition local desde historial por bus. Conservar publicación/listado; motivos, estado solicitado y expected_version son del editor, no de la URL. |
| O03 · M11 | Trabajos, Ficha del vehículo | form=intervencion; padrón y par componente/sistema solo como selección inicial. | InterventionForm local desde lista/pieza. Volver a la pieza o al listado exacto; no persistir notas, fechas/km editados o vida en navegación. |
| O04 · M14 | Campañas, Campaña | form=nueva-campana en lista; form=editar-campana sobre campaignId. | InterventionForm(editCampaign) local. Crear/editar plantilla no equivale a registrar una ejecución. |
| O05 · M15 | Campaña | form=registrar-ejecucion sobre campaignId. | InterventionForm(campaign) local, acceso Añadir padrones. Volver a la misma campaña; request_id/versión permanecen en el comando idempotente, nunca en navegación. |
| O06 · M12 | Trabajo registrado, Trabajos | form=anular-intervencion con workId de ruta o selección; detalle por ID depende de GAP02. | Modal local desde la fila, que ya contiene ID/versión. Volver a fila/página original; no exigir GET inexistente para mantener acción actual. |
| O07 · F05 | Ficha del vehículo | vehicleSection=technical y edit_attribute identifica el atributo. | TechnicalFieldEditor local por atributo. Mismo padrón y pestaña; valor, motivo y restauración solo en el editor versionado. |
| O08 · C08, C09, C10, C14, C15 | Gestión del componente, Por clasificar, Código ERP | section=productos; dialog identifica editar-componente/asociar/mover/variante/patrones; variant_id y código exacto cuando corresponda. | WorkspaceEditor/WorkspaceDialogs locales; solo edit_component/edit_code están en URL. Mantener workspace y origen; asociar desde Por clasificar usa la misma operación. No reabrir variante eliminada por nombre. |
| O09 · C04, C05, C06 | Código ERP, Gestión del componente | codeTab=datos/uso/frecuencia. dialog=estado-codigo solo para acceso de diálogo; la casilla conserva escritura puntual actual. | Pestaña ERP y confirmación locales. Volver a código y padre exactos; availability no desclasifica ni cambia compatibilidad. |
| O10 · C11, C12, C13 | Gestión del componente | section=productos; compatibilityCode abre código; variant_id y dialog=compatibilidad-variante/general para otros alcances. | compatibilityCode ya en URL; otros editores son locales. Mismo par de identidad y código; borrador/simulación en memoria, no URL. |
| O11 · C16, C17, C18 | Gestión del componente | section=frecuencias; frequencyCode solo para transición por código; variant_id, exception_id y dialog para selección de excepción. | frequencyCode en URL; excepción y herencias locales. Simulación de borrador vigente; cerrar no crea un ajuste por familia/código retirado. |
| O12 · C19, C20 | Gestión del componente | section=control-salidas; edición general/variante/código puede seguir local si no se necesita enlace profundo. | Mínimos y política de consumo con formularios separados en Consumo. Cancelar mantiene valores guardados. No convertir umbrales severos en parámetros de este editor. |
| O13 · C23 | Historial del catálogo | correction_id y correction_kind identifican selección; motivo permanece local. | Deshacer se abre localmente desde entrada de auditoría. Conservar historial y foco; no eliminar auditoría ni alterar la fuente importada. |
| O14 · A02, A03 | Bandeja | alert_case y calculation_id; evidenceOffset para lectura. | alert_case en URL; motivo/acción y evidencia en estado local del detalle. Al mismo caso, filtro y publicación; motivo obligatorio y concurrencia existentes. |
| O15 · A04, A05 | Criterios de severidad | subject vacío para general, o ID estable por componente/sistema. | subject también es local, no guardado en URL hoy. Cambiar alcance no guarda. simulation_id/snapshot y razón no se serializan en navegación. |
| O16 · D05, D06, D07 | Importaciones, Revisión de importación | jobId de ruta para lectura/continuación de la misma carga. | Último trabajo y selección de archivos locales; GET por ID ya existe. No copiar aceptación de advertencias ni File a URL/sessionStorage; conservar trabajo persistente y datos publicados. |
| O17 · C24 | Catálogos técnicos | attribute selecciona catálogo; alias/valor editado permanece local. | CatalogTools local dentro de ficha técnica. Regresar a ficha por origen sin aplicar alias por navegar ni corregir automáticamente un bus. |
| O18 · F08, F11, F13, F14, M04, M09, D04 | Pieza en la flota, Histórico por intervalos, Consumo de líquidos, Programación, Previsión y demanda, Repeticiones | Identidad de uso/caso/repuesto + calculation_id y parámetros de detalle del perfil. En Proyección, expanded_vehicle repetido y partsOffset por padrón. | Diálogos, meses, intervalos y repuestos principalmente locales; no todos admiten recarga directa. Cerrar conserva consulta padre, páginas independientes y foco; no cambiar de publicación por una lectura de detalle. |
| O19 · L01 | Programación | legacy_alert identifica acción legacy en detalle MP; no se traduce a alert_case severo. | AlertActionForm local en AlertList del vehículo. Conservar atención y publicación legacy; no crear episodios o acciones en otra identidad. |
| O20 · U05, U07 | Mi cuenta, Actualización de datos | Sin formulario nuevo en URL; cuenta propia y captura seleccionada en utilidad existente. | Formularios de sesión y reintento local; condicionados a capacidades habilitadas. Sin credenciales en navegación y sin habilitar ingestas o modificar oficina. |
| O21 · M17, M18 | Planes preventivos | planFamily/planMp y actividad/parte de origen; sequence identifica transición actual→siguiente para recorrido. Sustitutos pueden seguir en editor local de parte. | SequenceIntervalEditor local y PlanSubstituteEditor en actividad del plan. Conservar familia, MP, búsqueda/roles de actividad y detalle. No cambiar intervalo o sustitutos al abrir ni restaurar sin comando explícito. |

### Contrato de regreso y cambios no guardados

1. Identidad primero: padrón y código exactos codificados; componente+system y sujeto/variante/campaña/trabajo por identidad estable. No usar etiqueta o descripción como ID.
2. Conservar parámetros repetidos, vacíos explícitos, tipos, orden y offset. Cambiar filtros reinicia solo la página de su consulta; abrir detalle no cambia filtros.
3. Vista y detalle comparten calculation_id/batch/origen de producto donde el lector lo admite. Si no, conservar consulta actual hasta conectar lectura fijada; nunca etiquetar datos viejos con publicación nueva.
4. Filtros usan replace; apertura/cierre y salto entre entidades usan entradas de historial coherentes. Atrás/Adelante y recarga reconstruyen estado consultable; foco vuelve al control/fila de origen.
5. Guardar el origen y su selección en history.state y memoria de navegación versionada solo con rutas internas /app validadas. No añadir return_to externo ni motivos, contraseñas, archivos o formularios a URL/sessionStorage.
6. Volver a consulta usa origen exacto si existe. En entrada directa sin origen válido, usar padre semántico y filtros explícitos de URL; no history.back() a una página ajena.
7. Borrador operativo solo en memoria del editor durante error/409; al salir con cambios, ofrecer seguir editando o descartar. No afirmar conservación actual entre módulos: hoy no existe.
8. No colisionar view de Alertas/Líquidos/Proyección/Salidas ni activity de códigos/planes. Cada adaptador usa el perfil de su lector, no un reemplazo global de strings.
9. El adaptador es de interfaz, no renombra endpoints, entidades ni datos. Si el reemplazo no mantiene alcance, filtros o publicación, conserva la consulta anterior hasta probar equivalencia.

La migración de la memoria de vistas debe ser versionada y acotada a las rutas de
esta copia. No se copia todo `sessionStorage`. La preferencia de menú y el último
padrón se conservan independientemente. No se guardan formularios privados en URL,
memoria de navegación ni en la preferencia de distribución anterior/nueva.

Cuando falta publicación o producto preparado, se distingue de un resultado vacío.
Error de lectura ofrece reintento; recálculo conserva última versión válida. Un 409
mantiene el borrador y exige revisar versión/publicación; una escritura incierta no
se repite automáticamente. Cerrar diálogo devuelve foco; salir con cambios permite
continuar o descartar explícitamente sin guardar por navegar. Son condiciones de
aceptación de los traslados; no se afirma que todas estén ya implementadas.

## 6. Matriz de enlaces antiguos, parámetros y regreso

Las 20 vistas de `navigation.modules`, Inicio y los dos patrones de detalle de Ficha
están cubiertos por R00–R22. R23–R25 cubren superposiciones de selección que pueden
aparecer en varias listas. Las rutas raíz nuevas de área se resolverán a la entrada
definida en el mapa; hoy no se convierten en rutas operativas. Una ruta desconocida o
ID inválido sigue dando un estado explícito y nunca abre silenciosamente otra entidad.

| ID | Origen actual | Destino previsto | Perfiles y transformación | Regreso / fallback |
| --- | --- | --- | --- | --- |
| R00 | `/ ; /app ; /app/` | Inicio → Inicio · `/app` | NAV. Inicio futuro resume; el selector actual queda accesible en menú global durante la transición. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R01 | `/app/alertas/bandeja` | Alertas → Bandeja · `/app/alertas/bandeja` | ALERT. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R02 | `/app/alertas/configuracion` | Alertas → Criterios de severidad · `/app/alertas/criterios` | CRITERIA. Mismo SettingsEditor; subject pasa a estado consultable en la URL futura, no el borrador. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R03 | `/app/ficha/vehiculos` | Flota → Vehículos · `/app/flota/vehiculos?lista=1` | FV. Conservar lista=1 y autoapertura del alias sin lista. La entrada nueva del menú pide lista=1 explícitamente. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R04 | `/app/ficha/vehiculos/:padron` | Flota → Ficha del vehículo · `/app/flota/vehiculos/:padron` | FV, BUS. encodeURIComponent del padrón; conservar pestaña, sistema enfocado y filtros. La identidad va en ruta, no se deriva de una búsqueda. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R05 | `/app/ficha/componentes` | Flota → Estado de piezas · `/app/flota/estado-piezas` | PIECES. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R06 | `/app/ficha/componentes/detalle` | Flota → Pieza en la flota · `/app/flota/estado-piezas/detalle?entity_component=:component&entity_system=:system` | PIECE. Identidad obligatoria entity_component + entity_system, incluido sistema vacío explícito; no separar por guion ni inferir por descripción. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R07 | `/app/ficha/componentes-criticos` | Flota → Comparar críticos · `/app/flota/estado-piezas/criticos` | CRIT. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R08 | `/app/ficha/consumo-liquidos` | Flota → Consumo de líquidos · `/app/flota/consumo-liquidos` | LIQ. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R09 | `/app/ficha/intervenciones` | Mantenimiento → Trabajos · `/app/mantenimiento/trabajos` | INT. La página antigua combina campañas e intervenciones. Conservar como composición temporal bajo view=legacy; nueva navegación separa Trabajos y Campañas. | Consulta exacta de origen; sin historial válido, padre semántico del destino. No redirigir a un listado que oculte las campañas o las operaciones aún no trasladadas. |
| R10 | `/app/analisis/resumen` | Datos → Salidas ERP · `/app/datos/salidas?view=resumen` | AG. Añadir view=resumen; conservar filtros múltiples, periodo, ranking y evolución. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R11 | `/app/analisis/por-componente` | Datos → Salidas ERP · `/app/datos/salidas?view=resumen` | AC. Añadir view=componente; conservar component/system únicos, condición, unidad y ranking; no convertirlos en arrays. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R12 | `/app/analisis/vida-historica` | Flota → Histórico por intervalos · `/app/flota/estado-piezas/historico` | HL. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R13 | `/app/analisis/salidas-repetidas` | Datos → Repeticiones · `/app/datos/salidas/repeticiones` | REPEAT. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R14 | `/app/preventivos/vehiculos` | Mantenimiento → Programación · `/app/mantenimiento/programacion` | PV. vehicle abre el detalle del próximo MP, no otra ficha general. Desde él se enlaza a la ficha canónica de Flota. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R15 | `/app/preventivos/alertas` | Alertas → Bandeja · `/app/alertas/bandeja` | ALERT, LEGACY_ALERT. Conservar kind=overdue&target=mp. Solo filtros compatibles pasan a bandeja; los demás permanecen en el contexto de retorno. No traducir atención legacy a episodios severos. | Consulta exacta de origen; sin historial válido, padre semántico del destino. App.tsx hoy redirige a una URL constante. Las acciones legacy conservan su lector contextual; no crear segunda bandeja severa. |
| R16 | `/app/preventivos/importaciones` | Datos → Importaciones · `/app/datos/importaciones` | IMPORT. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R17 | `/app/componentes/controlados` | Catálogo → Componentes · `/app/catalogo/componentes` | CAT, CW. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R18 | `/app/componentes/codigos` | Catálogo → Códigos ERP · `/app/catalogo/codigos` | CAT, CW. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R19 | `/app/componentes/planes` | Mantenimiento → Planes preventivos · `/app/mantenimiento/planes` | PLAN. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R20 | `/app/componentes/pendientes` | Catálogo → Códigos ERP · `/app/catalogo/codigos` | CAT. Añadir view=revision, sort=status y limit=30 solo cuando no estaban fijados. status válido repetido conserva selección; sin selección, expandir pending/conflict/unclassified como hace Components. No equivale a Por clasificar. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Conservar la vista actual hasta soportar la misma consulta. Solo un status=unclassified exclusivo puede ofrecer el enlace equivalente a Por clasificar. |
| R21 | `/app/componentes/historial` | Catálogo → Historial del catálogo · `/app/catalogo/historial` | HISTORY. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R22 | `/app/proyeccion/preventiva` | Mantenimiento → Previsión y demanda · `/app/mantenimiento/programacion/prevision` | PROJ. Copiar parámetros tipados del perfil sin cambiar valores ni alcance. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R23 | `Cualquier ruta de Componentes con edit_code=:code` | Catálogo → Código ERP · `/app/catalogo/codigos/:code` | CAT, CW. Priorizar código exacto; si se abrió sobre un componente, conservar ese padre y su consulta en el retorno. No copiar el editor de código. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |
| R24 | `Cualquier ruta de Componentes con edit_component=:component` | Catálogo → Gestión del componente · `/app/catalogo/componentes/detalle?entity_component=:component&entity_system=:system` | CAT, CW. Calificar sistema desde contexto o lector actual inequívoco. Sin sistema o con homónimos, mantener gestión agrupada de transición y pedir selección; no inventar identidad. | Consulta exacta de origen; sin historial válido, padre semántico del destino. GAP04: el lector agrupado actual recibe solo component. No activar una gestión por par sobre un grupo ambiguo. |
| R25 | `edit_component + frequencyCode / compatibilityCode` | Catálogo → Gestión del componente · `/app/catalogo/componentes/detalle?entity_component=:component&entity_system=:system` | CAT, CW. Mantener código exacto y padre; frequencyCode abre sección frecuencias, compatibilityCode abre su regla en Productos y uso. componentSection antiguo no reactiva una pestaña retirada. | Consulta exacta de origen; sin historial válido, padre semántico del destino. Mantener la consulta actual hasta verificar el adaptador. |

### Enlaces contextuales que deben probarse al implementar

| Origen | Destino único | Contexto mínimo al volver |
| --- | --- | --- |
| Inicio, indicador de alertas MP | Bandeja con `kind=overdue&target=mp` | Filtro y corte del origen; sin nueva bandeja. |
| Alerta, fila de componente o comparación crítica | Ficha canónica por padrón | Caso/consulta, publicación, selección, página y foco. |
| Ficha, código ERP, repuesto del paquete o alerta | Gestión única de Catálogo | Par componente/sistema, código exacto, sección y origen. |
| Código → Frecuencia / Compatibilidad | Mismo workspace y formulario existente | `frequencyCode` / `compatibilityCode`, padre y pestaña de código. |
| Pieza → Salidas / Histórico | Salidas por componente / Histórico por intervalos | Identidad, periodo, código, condición y publicación de cada producto. |
| Ficha → Registrar intervención | InterventionForm en Mantenimiento | Padrón y pieza preseleccionados como identidad; borrador solo en memoria. |
| Campaña → Registrar ejecución → Trabajo | Mismos objetos campaña/intervención | Campaña y trabajo persistentes; ninguna salida ERP ficticia. |
| Programación, ficha o atajo → Registrar MP | MaintenanceForm único | Padrón, plan/versiones vigentes y regreso; no copiar formulario. |
| Plan → regla de producto | Catálogo, Frecuencias | Familia/MP/actividad y scroll de origen; no editar frecuencia en Planes. |
| Alerta líquida → Consumo | Misma lectura de líquidos de Ficha | `vehicle`, `liquid`, `until`, cálculo y periodo; no usar tasas históricas. |
| Alerta repetida → Repeticiones | Misma investigación de Datos | Padrón, OT/caso publicado y retorno; vínculo por identidad cuando exista, sin inferir episodio. |
| Utilidad de actualización → Importaciones / estado | Datos, mismo job o captura | Fuente/carga seleccionada; no habilitar oficina ni repetir extractores. |

Algunos enlaces actuales usan `<a href>` y no recuperan el contexto completo entre
áreas (por ejemplo, atajos por nombre sin sistema). Se registran como trabajo del
adaptador, no como equivalencia ya probada. Los detalles internos hoy locales deben
conservar su publicación y adquirir identidad consultable antes de prometer recarga.

## 7. Recorridos y decisiones de etiquetas

Los siete recorridos están conectados en el prototipo. La revisión técnica comprueba
ubicación, unicidad de editor y contexto; no escribe ni simula reglas del dominio.
Para evaluación con el usuario, pedir primero la tarea sin mostrar la solución;
observar entrada elegida, punto de duda, resultado y regreso. El modo guiado muestra
la solución y sirve para revisión del mapa, no para medir primer clic sin ayuda.


### J01 · Encontrar un bus

**Entrada prevista:** Flota.

**Recorrido:** Vehículos → Ficha del vehículo → Ficha del vehículo.

**Superficies:** F01, F02, F04, F05.

**Resultado y límite:** Padrón/placa visibles; una ficha y procedencia; Datos técnicos es del bus.

**Error y regreso:** Volver a lista conserva query, familia, operationalStatus, offset y lista=1; un enlace directo vuelve al padre semántico.

**Etiqueta y distinción:** Flota > Vehículos; buscar por padrón exacto y ver placa. La búsqueda por placa disponible en Programación no se declara implementada en la ficha.

### J02 · Clasificar un código

**Entrada prevista:** Catálogo.

**Recorrido:** Por clasificar → Código ERP → Gestión del componente → Por clasificar.

**Superficies:** C02, C04, C09, C10, C15.

**Resultado y límite:** Código exacto asociado tras revisión humana al componente/sistema/variante elegidos; sin cambios de compatibilidad inferidos.

**Error y regreso:** 409 conserva borrador y lista; cerrar vuelve a sugerencias y filtro/página originales; código no clasificado sigue visible.

**Etiqueta y distinción:** Por clasificar significa solo sin clasificación. Conflictos/faltantes se consultan desde revisión del catálogo, no se mezclan bajo esa etiqueta.

### J03 · Cambiar una frecuencia

**Entrada prevista:** Catálogo.

**Recorrido:** Componentes → Gestión del componente → Gestión del componente → Componentes.

**Superficies:** C07, C16, C17, C18.

**Resultado y límite:** Editor único en Frecuencias con general/variante/excepción, simulación vigente y publicación posterior.

**Error y regreso:** Cambiar borrador invalida simulación; 409 no reintenta escritura ni borra borrador. Regresar conserva componente, sección y lista.

**Etiqueta y distinción:** Catálogo > Componentes > Frecuencias; el recorrido entre MPs se busca en Mantenimiento > Planes.

### J04 · Registrar una reparación

**Entrada prevista:** Mantenimiento.

**Recorrido:** Trabajos → Ficha del vehículo → Trabajos → Trabajo registrado.

**Superficies:** M10, M11, M12, F03.

**Resultado y límite:** Trabajo externo con bus, componente, condición, vida, cantidad, fecha/km y auditoría; no genera salida ERP.

**Error y regreso:** Consulta de frecuencia/km fallida impide confirmar valor ficticio; mantener formulario en memoria y volver al origen sin cambiar datos.

**Etiqueta y distinción:** Trabajos agrupa intervenciones y reparaciones; botón Registrar intervención conserva término operativo y distingue Nuevo externo/Reparación.

### J05 · Aplicar una campaña

**Entrada prevista:** Mantenimiento.

**Recorrido:** Campañas → Campaña → Campaña → Trabajos.

**Superficies:** M13, M14, M15, M10.

**Resultado y límite:** Plantilla separada de ejecución; padrones/fechas/km por ejecución, un registro idempotente por operación.

**Error y regreso:** Guardar plantilla no ejecuta campaña. Reintento no duplica trabajos. Regreso conserva campaña; listado completo requiere GAP01.

**Etiqueta y distinción:** Campañas > campaña > Registrar ejecución (equivale al actual Añadir padrones); no confundir participantes previstos con ejecutados.

### J06 · Investigar una alerta

**Entrada prevista:** Alertas.

**Recorrido:** Bandeja → Bandeja → Ficha del vehículo → Gestión del componente → Bandeja.

**Superficies:** A01, A02, A03, C13, D04.

**Resultado y límite:** Mismo caso/episodio, evidencia publicada, atención e historial; acceso al origen sin perder filtro ni publicación.

**Error y regreso:** Faltantes se distinguen de cero; evidencia falla con reintento de lectura. Al volver, mismo caso y offset; 409 conserva motivo.

**Etiqueta y distinción:** Alertas > Bandeja; Criterios de severidad configura umbrales, Control de salidas configura mínimos/cupos del producto.

### J07 · Importar Salidas

**Entrada prevista:** Datos.

**Recorrido:** Importaciones → Revisión de importación → Revisión de importación → Salidas ERP.

**Superficies:** D05, D06, D07, D01.

**Resultado y límite:** Una carga revisada/confirmada y publicación coherente; se conservan fuentes completas admitidas y la última versión válida.

**Error y regreso:** Archivo inválido no publica; advertencia requiere aceptación; recepción puede continuar con mismos nombres; error conserva job y datos publicados.

**Etiqueta y distinción:** Datos > Importaciones > Actualizar desde Excel; Salidas ERP consulta movimientos y no dispara una importación.

### Etiquetas que requieren contraste de uso

| Etiqueta elegida para el mapa | Aclaración incorporada | Qué observar con el usuario |
| --- | --- | --- |
| Estado de piezas | Estado actual en los buses; Catálogo configura productos. | Encontrar un código usado en la flota sin entrar al editor. |
| Trabajos | Lista de intervenciones; MP contextual hasta disponer de lista global adecuada. | Buscar dónde registrar una reparación y dónde consultar un MP ejecutado. |
| Registrar ejecución de campaña | Reutiliza el actual Añadir padrones. Crear plantilla no la ejecuta. | Separar crear campaña de registrar el trabajo realizado. |
| Control de salidas | Mínimos, capacidad y cupos del producto; no umbrales de severidad. | Distinguir mínimo de cambio, exceso de consumo y criterio severo. |
| Criterios de severidad | Globales y por componente/sistema; simulación antes de guardar. | Encontrar un umbral sin editar el control de consumo. |
| Por clasificar | Solo códigos sin clasificación. Problemas de reglas y conflictos permanecen en su revisión. | No perder un código ya clasificado con configuración incompleta. |
| Histórico por intervalos | Intervalos cerrados y sus exclusiones; distinto del uso abierto y consumo actual. | Buscar evidencia histórica sin confundir denominadores. |

Se mantienen estas etiquetas del plan como decisiones de especificación. No se
declaran aprobadas por usuarios nuevos ni se fabrican porcentajes de éxito.

## 8. Dependencias antes de activar destinos

| ID / etapa | Destino | Falta comprobada | Continuidad y esquema |
| --- | --- | --- | --- |
| GAP01 / 4 | Campaña | Lectura por campaign_id de plantilla, participantes/ejecuciones e historial paginado; hoy GET /campanas lista plantillas y GET /intervenciones solo filtra padrón. | Mantener composición y operaciones actuales, sin escanear todas las páginas ni simular participantes. No se justifica migración para el menú; evaluar contrato/índices al implementar. |
| GAP02 / 4 | Trabajos, Trabajo registrado | GET de intervención por ID y lista global MP acotada. El historial MP actual es por bus y no existe detalle de intervención por ID. | Mantener lista de intervenciones y MP contextual por bus; no mostrar un agregado incompleto como todos los trabajos. No proponer esquema hasta verificar lector y plan de consulta. |
| GAP03 / 6 | Kilometraje | Contrato de lecturas de kilometraje por padrón/periodo, procedencia, paginación y publicación/lote. No hay listado web/API global adecuado. | Destino reservado en el mapa/prototipo; no activar una pestaña operativa vacía. Evaluar proyección/índices; ninguna migración se ejecuta en etapa 1. |
| GAP04 / 3 | Gestión del componente, Por clasificar, Historial del catálogo | Resolver identidad compuesta desde lectores agrupados actuales por nombre; vista Por clasificar general y sugerencias por destino; historial contextual sin mezclar homónimos. | Mantener grupo actual si no hay sistema inequívoco; selección explícita antes de escribir. Pendientes legacy conserva pending/conflict/unclassified. Reutilizar sujeto estable existente; no renombrar productos ni IDs por cambiar URL. |
| GAP05 / 6 | Salidas ERP, Repeticiones | Consulta transversal ERP paginada y detalle de caso por identidad/cálculo. Los resúmenes actuales no constituyen un navegador arbitrario de toda la fuente. | Mantener Resumen, Por componente y caso local hasta existir reemplazo probado, con sus alcances. Lecturas preparadas e indexadas; no leer todas las filas importadas en HTTP. |
| GAP06 / 7 | Inicio | Indicadores sustentados en resúmenes existentes; cobertura/corte/publicación por origen. Algunos indicadores propuestos carecen de contrato. | Mostrar solo indicadores con fuente y denominador; ausencia no se vuelve cero. No crear una tabla/publicación común para aparentar un corte único. |
| GAP07 / 2 | Revisión de importación, Criterios de severidad, Consumo de líquidos, Histórico por intervalos, Previsión y demanda | Estado consultable hoy local: job elegido, subject de criterios, páginas de líquidos, intervalos, repuestos desplegados y retorno entre áreas. Lectores fijados por cálculo no están implementados de forma uniforme. | Definir adaptadores antes de activar enlaces profundos; no prometer restauración de un estado que la URL actual no codifica. Estado de presentación; no persistir borradores ni crear esquema para navegación. |

Estas dependencias no dejan una función existente sin destino: identifican la lectura
o adaptación que debe existir antes de retirar el acceso actual. No se implementan
en esta etapa. No hay migración de esquema justificada por renombrar menús.

## 9. Verificación y estado de la etapa

La comprobación documental cruza las rutas declaradas en `navigation.ts`, los
parámetros `useViewState`, símbolos web y endpoints Python existentes con el inventario.
El prototipo usa la misma proyección del JSON y se comprueba en navegador. Las
evidencias de ensayo se guardan en `data/local/reorganization-stage1-20261104/`,
ignoradas por Git; capturas y trazas del navegador permanecen bajo `.playwright-cli/`.

| Comprobación realizada | Resultado |
| --- | --- |
| Vistas declaradas de la app | 20/20 con destino; Inicio y dos patrones de detalle añadidos a la matriz. |
| Estado en URL de `useViewState` | 48/48 claves inventariadas, sin confundir estado local con URL. |
| Fuentes | 73 referencias de símbolos web verificadas; 111 contratos HTTP conservados, incluidos servicios sin pantalla propia. |
| Formularios | 31/31 superficies con contrato de apertura/cierre, agrupadas en 21 casos. |
| Consistencia de artefactos | JSON válido; IDs/destinos/permisos/fuentes/enlaces comprobados; prototipo coincide con el inventario. |
| Playwright, recorrido guiado | 7/7 recorridos y 30/30 destinos con URL alcanzados. La cuenta es utilidad sin URL propia. |
| Estado de consulta del prototipo | Filtro con caracteres especiales, página, regreso exacto, Atrás/Adelante, recarga y padre semántico aprobados. |
| Interacción del prototipo | Solo consulta deshabilita ejemplos de escritura; teclado, Escape, retorno de foco y salto al contenido aprobados. |
| Presentación del prototipo | Revisada en capturas 1440×1000 y 390×844; menú móvil operativo y sin desbordamiento horizontal del documento. Las tablas conservan desplazamiento propio. |
| JavaScript y servicios | Cero errores JavaScript en el ensayo final; cero llamadas a API/BD. El servidor documental temporal se limita a esta carpeta y se cierra al terminar. |

El primer ensayo se detuvo por un selector `getByLabel` demasiado estricto para
el control de rol; se corrigió el localizador del ensayo y la repetición completa pasó.
No fue un fallo de la aplicación. Se conservan ambos registros privados.

No se repitieron pytest, la suite web de producción, build ni Alembic: esta entrega
solo añade especificación/prototipo documental y actualiza su seguimiento. No hay
cambios en fuentes de la app, dependencias, esquema o reglas. Se comprueba el diff
y la exclusión de capturas/datos privados antes de cerrar.

El inventario, las decisiones de destino y la matriz de recorridos están completos.
La validación de etiquetas con el usuario queda pendiente de observación sobre el
prototipo; no se acredita con un recorrido automatizado. El seguimiento distingue
ese punto del trabajo documental realizado. La etapa 2 no se inicia en esta entrega.
