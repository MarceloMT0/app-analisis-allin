# Navegación de appAllin

Inicio abre por defecto la distribución en Flota, Mantenimiento, Catálogo, Datos y
Alertas. La barra lateral conserva los seis destinos, incluido Inicio. Los accesos
clásicos se adaptan a esas mismas pantallas; se retira el selector **Cambiar módulo**
y el modo clásico (DEC-083). La geometría personal del Panel no cambia.

Desde el ajuste solicitado el 2026-10-22, en escritorio la barra lateral esta desplegada
por defecto y ocupa su propio espacio, sin tapar la consulta. Un pequeno boton junto
al logo permite **Ocultar navegacion**; plegada, **Abrir navegacion** permanece en la
esquina superior izquierda. No se abre ni cierra al pasar el cursor o pulsar fuera.
La eleccion se conserva al cambiar de vista, modulo o recargar, en la preferencia local
versionada `allin.navigation.sidebar.v1`. Si el navegador bloquea almacenamiento, los
botones siguen funcionando en la ventana actual. Los controles ocultos son inertes y
el foco pasa al boton disponible al plegar/desplegar. En movil se conserva la cabecera y
el despliegue de vistas por toque, independientemente de la preferencia de escritorio.
Inicio conserva su cabecera. El logo oficial enlaza a Inicio en todas las pantallas.

## Rutas de interfaz

Datos abre `/app/datos/panel` (Panel de análisis), seguido por Salidas ERP,
Repeticiones, Kilometraje e Importaciones. Inicio enlaza al mismo destino. Salidas ERP
sustituye Resumen por Panel de análisis. `view=resumen` sin filtros abre Panel con
Todo el histórico; con filtros abre Movimientos conservando fechas, familias, sistemas,
componentes y padrones. No se monta otra pantalla Resumen. El panel fija `analysisCalculation`;
período, fechas personalizadas, familias repetidas, `componentScope`, métricas y gráfico
permanecen en URL. `componentScope` contiene componente/sistema exactos, sistema vacío
incluido. Al profundizar se transmite publicación y alcance; `analysisReturn` admite
solo el panel interno. La geometría local se guarda separadamente de esa URL.

`dashboardView=fleet|maintenance|supplies` selecciona las plantillas Flota y
componentes, Mantenimiento o Repuestos. Ausente o desconocido abre Mi distribución.
La selección se conserva al recargar/profundizar/regresar sin sobrescribir la
geometría local ni los filtros. Guardar una adaptación la convierte en Mi
distribución y retira el parámetro; salir de un borrador activa el guard existente.

Datos → Importaciones: `/app/datos/importaciones`, con Actualizar desde Excel e
Historial (`importView=history`). `importJob` abre el informe de una carga; cerrarlo
conserva la vista y devuelve el foco a la fila. La consulta comparte el flujo del
acceso clásico `/app/preventivos/importaciones`; no carga el panel preventivo ni
duplica su encabezado o historial de lotes. El informe es de consulta y los pasos
de carga y aplicación conservan sus permisos y confirmaciones.

`/` y `/app` muestran Inicio. Las rutas siguientes sirven la interfaz; no son endpoints de
datos. Los contratos HTTP existentes se mantienen. El prefijo `/app` recibe el documento
de entrada al abrir o recargar un enlace directo; las rutas API y archivos estáticos
inexistentes conservan sus errores.

Las siguientes son URL de entrada anteriores, adaptadas a las rutas canónicas; no
identifican una presentación alternativa.

| Contrato anterior | URL adaptadas bajo `/app` |
| --- | --- |
| Alertas | `/alertas/bandeja`, `/alertas/configuracion` |
| Ficha | `/ficha/vehiculos`, `/ficha/componentes`, `/ficha/componentes-criticos`, `/ficha/consumo-liquidos` |
| Análisis | `/analisis/resumen`, `/analisis/por-componente`, `/analisis/vida-historica`, `/analisis/salidas-repetidas` |
| Preventivos | `/preventivos/vehiculos`, `/preventivos/alertas`, `/preventivos/importaciones` |
| Componentes | `/componentes/controlados`, `/componentes/codigos`, `/componentes/planes`, `/componentes/pendientes`, `/componentes/historial` |
| Proyección | `/proyeccion/preventiva` |

La ficha de un vehículo usa `/app/ficha/vehiculos/:padron`, con identificador codificado.
Entrar a Vehículos abre directamente el último padrón consultado en la sesión, si existe
en el lote, o el primero disponible. Un `query` explícito selecciona ese padrón exacto.
La selección inicial reemplaza la entrada del historial para evitar regresar a una pantalla
que redirige otra vez. El selector **Padrón / Abrir ficha** permite cambiar de bus sin pasar
por la lista. **Ver lista de vehículos** y el ancestro Vehículos abren la consulta con
`lista=1`, conservando filtros; volver a entrar desde otro módulo abre una ficha.
El último padrón válido se recuerda en `sessionStorage` con `allin.ficha.last-padron`.
Dentro de la ficha, `focusedSystem` identifica el módulo de sistema abierto y permite
recargarlo directamente. **Todos los sistemas** elimina esa selección y vuelve al resumen,
manteniendo los filtros de componentes. Un sistema sin coincidencias muestra un estado vacío.
La ficha de un componente usa `/app/ficha/componentes/detalle` y los parámetros
`entity_component` y `entity_system`; la identidad compuesta evita mezclar homónimos.
El filtro único `code` conserva la referencia ERP seleccionada al recargar o usar
Atrás/Adelante; vacío representa Todos. Limpiar restaura familia, estado y código.
Desde ese detalle se puede consultar el análisis con `component` y `system`, o abrir la
gestión del componente con `edit_component`. La gestión mantiene sus formularios en diálogo.
Salidas por componente enlaza a Vida histórica con la misma identidad. Vida histórica usa
selección única para familia, código y condición; su detalle de intervalos conserva el
`calculation_id` publicado con el que se abrió, además del alcance consultado.
Preventivos representa el detalle abierto con `vehicle`, y Componentes con `edit_code`
o `edit_component`. Estos identificadores no contienen los borradores editables.

## Estado y regreso

Consumo de líquidos conserva `liquid`, `until`, `family`,
`view` y `vehicle` en la URL. El detalle y la evidencia se consultan al abrirlos;
cerrar devuelve el foco al padrón. Cambiar filtros reinicia la página.
La ventana fija es de 15.000 km, sin selector de días. La unidad es GLN; los
antiguos parámetros `days`, `from` y `unit` no cambian la ventana ni excluyen litros.

La ficha del padron separa Estado de componentes y Datos tecnicos en pestanas.
`vehicleSection=technical` abre los datos; la ausencia del parametro y el antiguo valor
`compatibility` muestran Estado de componentes. El detalle de un componente del bus
ofrece solo «Compatibilidad en Componentes», que enlaza al componente con `edit_component`;
no muestra el panel de resultados o configuración de compatibilidad en Ficha.
La gestion principal esta en Componentes > detalle > Productos y uso. El detalle usa
Productos y uso, Frecuencias y Consumo; cada codigo abre el editor para asignar componente, sistema y una variante existente opcional,
sin pestañas Uso/Frecuencia ni Datos de origen.
Las operaciones se editan y guardan en formularios propios; el detalle del componente
permanece abierto. Productos y uso contiene tarjetas de variantes con nombre y sus
codigos. La mesa muestra Sin clasificar a la izquierda y variantes o codigos directos a
la derecha. Los menus de tres puntos se cierran al pulsar fuera o Escape. Crear variante
solo pide nombre; su menu separa compatibilidad, palabras clave, renombrar y eliminar.
La insignia Compatibilidad especifica identifica una excepcion propia del codigo.
`compatibilityCode` abre el dialogo de la regla de ese codigo sobre el componente; al
cerrarlo se conserva la seleccion del componente. El antiguo `componentSection` ya no
selecciona una pestana independiente. Los accesos de gestión abren ese mismo
componente. `frequencyCode` abre Frecuencias con el editor del codigo; el editor ERP
se limita a asignar componente, sistema y una variante existente opcional.
No agregan modulos ni rutas de pantalla; el retorno y la
seleccion de entidades conservan el contrato existente.

La ruta de ancestros enlaza Inicio, módulo y lista; la entidad actual no es un enlace.
El título del navegador identifica módulo y vista o entidad. Atrás y Adelante recorren los
cambios de vista y la apertura de los detalles de Ficha y de los diálogos identificados.
Los cambios de filtros reemplazan la URL actual; no añaden una entrada por cada pulsación.

Los controles de consulta usan parámetros en la URL: texto, categorías repetidas, fechas,
orden y `offset`. Se mantiene OR dentro del filtro y AND entre filtros. Cambiar un filtro
reinicia la página. La comparación usa `critical` repetido con identidades serializadas;
una selección vacía de un filtro con valor inicial se representa con el parámetro vacío.

En `/app/flota/estado-piezas/criticos` se conservan `critical`, `criticalScope`,
`query`, `system`, `states`, `family`, `operationalStatus`, `sort` y `offset`.
`criticalCalculation` fija la publicación y `criticalPickerOffset` pagina el selector;
`criticalVehicle` repetido conserva buses desplegados. `criticalPadron`,
`criticalComponent` y `criticalSystem` abren la evidencia de esa página tras recargar.
Los filtros reinician la página de buses; buscar en el selector solo reinicia su
propia página. Buses y Catálogo reciben `partsReturn` validado, que reconstruye la
comparación y su evidencia. La navegación antigua conserva su comparación existente.

La última consulta de cada vista se recuerda en `sessionStorage`, con la clave versionada
`allin.navigation.v1:<ruta>`, al salir de su lista. Volver desde un detalle recupera esa
consulta. Recargar reconstruye los filtros desde la URL. Si el almacenamiento está
deshabilitado, los enlaces y las consultas por URL siguen funcionando. No se almacenan
archivos, secretos ni contenido de formularios operativos; los borradores no se
conservan al cambiar de módulo. Los diálogos internos de evidencia siguen siendo locales.

## Alcance de acciones y filtros

**Actualizar vista** vuelve a consultar los datos. **Importar archivos** vive en
Preventivos y conserva revisión y confirmación. **Registrar MP** está disponible
en las vistas de vehículos y alertas y en los recorridos existentes de mantenimiento.
Componentes sigue siendo un módulo principal transversal.

En Proyección, familia y búsqueda solo filtran la lista de vehículos. La demanda y sus
resúmenes pertenecen al lote completo y se indica ese alcance en pantalla.

En móvil, las barras de consulta agrupan los controles adicionales bajo **Filtros**.
La búsqueda y las etiquetas de selección permanecen visibles; cada etiqueta permite
quitar un valor sin borrar los demás. El panel se cierra con Escape y devuelve el foco
al botón. Véase la [base de interfaz](interface-design.md).

La [auditoría](../reviews/information-architecture.md) conserva el diagnóstico previo y la
propuesta que originó esta implementación. El wireframe es una referencia conceptual.
Los nombres se adoptaron por solicitud del usuario; no se afirma una validación de
usabilidad con personas ni paridad adicional con Excel.

Las tarjetas de variantes muestran sus codigos y una zona Directamente en el componente
recibe los que no tienen variante. La busqueda filtra sin cambiar asociaciones. El
arrastre y la opcion Mover a comparten la misma operacion; Desasociar devuelve el codigo
a Sin clasificar. Eliminar variante conserva los codigos en el componente.
En Opciones del componente, Desasociar todos los códigos pide confirmar el total
del componente y los mueve juntos a Sin clasificar.

En Productos y uso el check En uso guarda la disponibilidad. Fuera de uso permanece
visible y permite reactivacion; no hay seleccion multiple. El catalogo general mantiene
su filtro de actividad. La publicacion se consulta desde un icono discreto con foco/hover.

Palabras clave se editan por componente o variante, pero todas las sugerencias aparecen
en Sin clasificar, con Asociar al destino concreto, Descartar y Restaurar. Si coinciden
varias variantes, se elige explicitamente; una coincidencia solo general permite asociar
sin variante. Frecuencias usa tarjetas y editores en el lugar, con herencia general,
por variante y excepcion de codigo. Consumo muestra un resumen y edicion condicional
por piezas, varias unidades o liquidos. No se elige familia en estos formularios.

La carga por módulo conserva la navegación y muestra un estado de carga en el contenido.
Los diálogos cargados progresivamente conservan el foco del control que los abrió.
Proyección pagina vehículos (25), demanda y repuestos (50, máximo 100); consulta y monta
repuestos al desplegar un vehículo. Cerrar desmonta el contenido y conserva los datos en
caché. Resumen, lista y detalle fijan la misma publicación. Al aparecer otra, se ofrece
actualizar toda la vista; la lista anterior no se muestra bajo un resumen nuevo.

Ficha incorpora `/app/ficha/intervenciones`: Intervenciones y campañas (DEC-073).

La navegación nueva separa `/app/mantenimiento/trabajos` y
`/app/mantenimiento/campanas`. Trabajos conserva `workQuery`, `workComponent`,
`workSystem`, `workType`, `workStatus`, `workFrom`, `workTo`, `workOffset` y `work`
(UUID abierto), además del filtro contextual `padron`. Una actualización atómica
limpia página/detalle al filtrar; abrir/cerrar no elimina la página. El historial del
bus abre el mismo detalle. `workReturn` admite únicamente la ruta interna de Trabajos
con su consulta, sin `://` ni barras invertidas, para volver desde Flota.
Los borradores de registro/anulación permanecen en memoria y se protegen al salir.
Campañas tiene lista y detalle (`campaign` UUID) con `campaignTab=definition|buses|history`.
Conserva `campaignQuery`/`campaignOffset`, `campaignBusQuery`/`campaignBusOffset` y
`campaignBus` desplegado, además de `campaignHistoryQuery`, `campaignHistoryStatus`,
`campaignHistoryPadron` y `campaignHistoryOffset`. Las páginas son independientes;
cambiar sección o abrir un bus no elimina la página principal. La actualización
de parámetros es atómica. `campaignReturn` admite solo la ruta interna exacta de
Campañas con su consulta, sin `://` ni barras invertidas, para volver desde
Trabajos/Flota. Los enlaces a campaña desde un trabajo o historial del bus conservan
`workReturn`/`vehicleReturn`. La pantalla clásica conjunta sigue disponible.

Planes preventivos usa `/app/mantenimiento/planes`, con `planFamily`, `planMp`
(MP exacto o `all`), `activitySearch`, `activityRole` repetido, `planPartsOffset`,
`planTasksOffset` y `planItem` (identidad de la entrada desplegada). Conserva enlaces
de revisión `reviewCode`/familia/actividad/retorno y reconoce `activityMp` múltiple y
`activity` de la consulta anterior. Las páginas de 25 son independientes; cambiar
MP/filtros reinicia ambas y cierra la fila; abrir/cerrar no cambia páginas. Limpiar
muestra todos los MP y conserva la familia. Los cambios se aplican atómicamente.
`planReturn` acepta solo `/app/mantenimiento/planes` con su consulta, sin `://` ni
barras invertidas. Catálogo ofrece Volver al plan preventivo sin perder la fila.
Formularios y motivos permanecen fuera de URL/almacenamiento y están protegidos.
`/app/componentes/planes` mantiene el contenido clásico con los mismos editores.

Alertas conserva `kind`, `view`, `subject`, `query`, `offset` y `alert_case` en URL.
La entrada de Preventivos redirige a la misma bandeja con `kind=overdue&target=mp`.
La publicación se fija en `alertsCalculation`, también al recargar un caso abierto;
una nueva ofrece Actualizar vista. Bandeja y Criterios de severidad comparten una
navegación local y recuperan su consulta independiente. Las filas completas abren
el detalle sin reiniciar `offset`; Escape/clic fuera devuelven el foco y protegen
comentarios sin guardar. `alertsReturn` admite solo destinos internos de Bandeja
y permite regresar desde Flota, Catálogo, Programación o una investigación.
Los criterios conservan `alertSubject` en URL, con borrador y motivo en memoria.
Cambiar ámbito o salir solicita resolver ese borrador. Se reutilizan simulación,
versiones y acciones existentes; no se reactivan ni inicializan reglas.

## Navegación principal (predeterminada desde 2026-11-11)

La [etapa 1](../plans/active/app-reorganization-stage1.md) inventaría las superficies,
parámetros y enlaces de esta implementación y asigna sus destinos futuros. Incluye
matriz de adaptadores, editor responsable, permisos, apertura/cierre y regreso, con
un [prototipo documental](../plans/active/app-reorganization-stage1.html).
Inicio usa la distribución nueva incluso con una preferencia antigua. Se retiran
los botones temporales **Nueva navegación** y **Navegación anterior**, y su CSS.
Los enlaces clásicos conservan sus lectores y se adaptan antes de montar la vista.
`layout=classic` se elimina de la URL; `allin.navigation.layout.v2` deja de tener efecto.
Los filtros se guardan en sesión con `allin.navigation.v2`, separados por destino y
variante. Se conserva la preferencia de plegado existente. Los enlaces preventivos
antiguos sin estados se codifican como Todos, con orden por padrón y su página;
la entrada canónica nueva mantiene Por atender y prioridad.

| Área | Accesos implementados sobre lectores actuales |
| --- | --- |
| Inicio | Accesos a las áreas; el resumen operativo queda para etapa 7. |
| Alertas | Bandeja y criterios de severidad. |
| Flota | Vehículos, estado de piezas, críticos, histórico y líquidos. |
| Mantenimiento | Programación (Buses/Demanda), Trabajos, Campañas y Planes preventivos con vistas propias. |
| Catálogo | Componentes, códigos ERP, Por clasificar, revisión, historial y Catálogos técnicos. |
| Datos | Panel de análisis, Stock y cobertura, Salidas ERP (Movimientos, Resumen y Por componente), Repeticiones, Kilometraje e Importaciones. |

Las rutas previas siguen disponibles y, al activar la preferencia, se adaptan a
sus destinos. Preventivos → Alertas mantiene `kind=overdue&target=mp`. Con observaciones incluye únicamente códigos clasificados con advertencias vigentes; **Por clasificar**
consulta exclusivamente unclassified. Kilometraje, Importaciones, Trabajos y Campañas
ya tienen sus presentaciones propias; conservan los límites documentados de sus lectores.

Componentes abre `/app/catalogo/componentes/detalle?entity_component=…&entity_system=…`.
Las secciones `section=productos|frecuencias|control-salidas`, las aperturas por código
y la bandeja interna conservan su contexto. Código ERP usa
`/app/catalogo/codigos/:code`, sin pestañas. El antiguo `codeTab` se retira de la URL
al abrir un código y muestra clasificación. Los formularios son
los existentes, compartidos con la distribución anterior. Operaciones breves siguen
en diálogos; el código abierto dentro de un componente conserva el diálogo contextual.
Catálogo retira Familia de sus filtros y peticiones, incluidos parámetros heredados
de URL/consulta guardada. Por clasificar conserva su alcance por ruta y no muestra
una insignia fija como filtro. Planes preventivos conserva la familia operativa.
Un grupo con varios sistemas o un enlace cuyo sistema no coincide muestra revisión
de identidad y códigos exactos; no habilita edición compartida por una identidad inventada.

**Volver a la consulta** usa el origen registrado en el historial, con filtros
repetidos, orden, página y foco del componente; sin origen, vuelve al padre semántico.
Cambiar sección o salir con un formulario modificado pide conservar la edición o
descartar; la recarga usa el aviso nativo del navegador. Los borradores permanecen
solo en memoria y se conservan tras errores; no se guardan en URL ni almacenamiento.
Se conserva carga diferida de módulos, cancelación de consultas y observador pequeño
de publicaciones. Detalles de comprobación y límites en la
[entrega](../reviews/reorganization-stage2-2026-11-04.md).


En Con observaciones, cada enlace conserva `reviewCode`, `reviewIssue`, contexto y
`reviewReturn`. El retorno restaura la consulta y página originales; esos parámetros
transitorios no se recuerdan como filtros del menú. Frecuencias conserva `frequencyCode`;
`frequencyFamily` se retira de enlaces antiguos sin abrir el editor eliminado (DEC-076).
Advertencias técnicas abren el vehículo afectado con `vehicleSection=technical`.
La variante de URL `codigos?view=revision` tiene prioridad sobre la etiqueta genérica
de Códigos ERP al resolver título, ruta de ancestros y navegación.


Estado de piezas tiene una presentación propia en la navegación nueva (DEC-079),
conservando los adaptadores de Ficha. `query`, `system`, `offset` pertenecen a la lista;
al abrir un componente se guardan en `listOffset` la página de origen y en
`entity_component`/`entity_system` su identidad. En el detalle, `family`, `state`,
`code` y `offset` identifican filtros y página de buses. `partsCalculation` fija la
publicación y `pieceVehicle` conserva la evidencia abierta. El regreso limpia los
parámetros propios del detalle y restaura la página de lista. Las URL con sistema
vacío mantienen su clave explícita.

Los enlaces al bus, Catálogo y Salidas llevan `partsReturn`, validado como ruta
interna de Estado de piezas; la acción Volver a Estado de piezas conserva el destino
tras recargar. Se retira del almacenamiento de filtros del menú. En la vista nueva,
Actualizar datos sustituye el refresco genérico y respeta la publicación elegida hasta
que el usuario solicita otra. Los atajos anteriores siguen usando sus lectores y
editores vigentes; no se crean páginas de trabajo sin lector.
## Ficha canónica de Flota: ampliación del 2026-11-05

`/app/flota/vehiculos/{padron}` organiza Resumen, Historial y Datos técnicos mediante
`vehicleSection=summary|history|technical`; `components` conserva la equivalencia con
Resumen. La distribución anterior mantiene `/app/ficha/vehiculos/{padron}` y sus
secciones. No se crean fichas distintas por origen del enlace.

La publicación fija es `vehicleCalculation`. Resumen usa `busQuery`, `busSystem` y
`busState` repetidos, `busAll` y `busOffset`; `busFocusedSystem` conserva el sistema
abierto desde una tarjeta, incluso al recargar. «Todos los sistemas» lo limpia sin
perder los filtros y devuelve el foco a las tarjetas. `busPiece`/`busPieceSystem` abren evidencia
del componente. Historial usa `busHistory=outputs|interventions`, `busHistoryQuery`,
`busHistoryOffset` y `busWorkOffset`; `busOutput`/`busWork` conservan su detalle abierto.
Cambiar sección mantiene el editor técnico visitado; salir de la ficha protege sus
borradores. El selector de padrón es navegación exacta, no un buscador de texto.

`vehicleReturn` admite únicamente `/app/flota/vehiculos/{padron}` con su consulta,
sin URLs externas ni barras invertidas. Ofrece regreso desde Catálogo, trabajos y
mantenimiento, también tras recargar, y no se recuerda como filtro de menú.
El retorno a Estado de piezas conserva `partsReturn`. Volver a la lista o elegir
otro bus desde ella elimina los parámetros propios del detalle anterior.

## Vida histórica de componentes en Flota

`/app/flota/estado-piezas/historico` conserva `component`/`system` exactos,
`family`, `code`, `condition`, `groupBy` y `offset`. `historyCalculation` fija la
publicación preventiva; la consulta inicial lo añade sin cambiar de entrada de
historial. Actualizar datos obtiene la más reciente y limpia páginas/detalles.

`historyDetail=all` abre el resumen global o contiene la identidad JSON
`[familia,código,condición]` del grupo de la página. `historyValid`, `historyOffset`
y `historyInterval` conservan estado/página y evento abiertos, incluso al recargar.
Abrir grupo o evento crea una entrada de historial; cerrar limpia su selección.
Cambiar filtros elimina el detalle y reinicia la página. La evidencia usa el mismo
UUID que el resumen, siguiendo internamente el producto histórico reutilizado.

Desde el detalle de Estado de piezas, el atajo copia componente/sistema y publicación,
con `partsReturn` validado para regresar a la consulta original. Las rutas clásicas
de Análisis y sus parámetros anteriores siguen disponibles.

## Consumo de líquidos de Flota

`/app/flota/consumo-liquidos` conserva `liquid`, `until`, `family` repetido,
`query`, `view=comparable|review`, `sort=asc` y `offset`. El orden de menor consumo
se conserva al recargar y se aplica al ranking. `liquidCalculation` fija la publicación
y permite recargar sin adoptar automáticamente otra. Actualizar datos consulta la
última publicación; los cambios de filtro reinician página y detalle.

`vehicle` abre el mismo detalle de bus; `liquidMonths=3|6|12`, `liquidOutputs=1`,
`liquidOutputFrom`, `liquidOutputTo` y `liquidOutputOffset` conservan meses,
ventana y página de evidencia. Cambiar el mes de evidencia mantiene la página del
ranking. Cerrar limpia solo las claves del detalle; abrir una tarjeta crea una
entrada de historial. La distribución anterior mantiene su ruta y estado previos.

## Salidas ERP en Datos

El menú Datos tiene una sola entrada Salidas ERP. `/app/datos/salidas` abre
Movimientos; `view=movimientos|resumen|componente` selecciona su navegación local.
Los accesos `/app/analisis/resumen` y `/app/analisis/por-componente` conservan su
presentación clásica. Repeticiones e Importaciones mantienen sus rutas actuales.

Movimientos guarda `outputsCalculation`, `outputsQuery`, `outputsFrom`, `outputsTo`,
`outputsComponent`, `outputsPadron`, `outputsFamily` y `outputsSystem` (los cuatro
últimos repetidos), `outputsSort=date_desc|date_asc` y `outputsOffset`. `output` abre
el detalle. La actualización de parámetros es atómica: abrir/cerrar no altera la
página; cambiar filtros vuelve a la primera. Actualizar datos conserva filtros y
cierra el detalle anterior al adoptar la publicación nueva. El UUID inválido o
inexistente permite Abrir versión actual, sin sustitución silenciosa.

Resumen y Por componente conservan consultas de sesión independientes de Movimientos
y sus contratos de última publicación. El UUID fijado no se copia entre estas vistas.
`outputsReturn` admite solo `/app/datos/salidas` con consulta interna, sin URL externa
ni barras invertidas. Regresar desde Flota/Catálogo recupera página, filtros y detalle;
ese contexto no se guarda como filtro al recordar otros menús. X, Escape y clic fuera
cierran la ventana y devuelven el foco al control de apertura.

## Repeticiones en Datos

`/app/datos/salidas/repeticiones` conserva `query`, `family`, `component`, `padron`,
`caseType` y `severity` (filtros exactos repetidos), y añade `dateFrom`, `dateTo`,
`sort=priority|date_desc`, `offset`, `repeatedCalculation`, `repeatedCase` y
`repeatedEventsOffset`. Inicio y Limpiar usan prioridad; filtros vacíos incluyen
todos los niveles, también desconocidos. La página principal es de 25 y la evidencia
interna de 10 eventos por página, sin reiniciar la principal.

La actualización de parámetros es atómica. Abrir/cerrar caso conserva filtros y página;
modificarlos vuelve a primera página y cierra el detalle. Recargar y Atrás/Adelante
recuperan la consulta. Actualizar datos adopta explícitamente la publicación nueva y
limpia páginas/detalle; el icono de cobertura usa `repeatedCalculation`.

`repeatedReturn` admite solo rutas internas `/app/datos/salidas/repeticiones` con su
consulta, sin URL externa ni barras invertidas. Conserva el caso al regresar desde
Flota/Catálogo y no se recuerda como filtro de esos menús. X/Escape/fondo cierran la
ventana y restauran el foco de la fila. `/app/analisis/salidas-repetidas` sigue disponible
con su presentación clásica y los filtros existentes.

## Kilometraje en Datos

`/app/datos/kilometraje` abre la tabla de buses y `/app/analisis/kilometraje`
ofrece la misma consulta desde la navegación clásica. Se guardan en la URL
`query`, `family`, `observation`, `dateFrom`, `dateTo`, `offset`, `mileageCalculation`,
`mileagePadron` y `mileageHistoryOffset`. Cambiar filtros reinicia la lista y
Actualizar datos adopta la publicación vigente. Abrir el historial conserva
la página de buses y las páginas de lecturas son independientes. El enlace
«Volver a Kilometraje» desde la ficha recupera la consulta y el historial.


## Cierre contextual de Programación y catálogos técnicos (2026-11-11)

Programación conserva `vehicle`, `scheduleDetailTab=package|history|alerts`,
`schedulePackageTab=parts|tasks` y `schedulePart` (fila de origen del plan).
Los cambios de detalle son atómicos y no borran `offset` ni `scheduleOffset`.
Cerrar repuesto conserva el bus; cerrar bus limpia sus pestañas y selección.
El enlace a Flota transmite `vehicleCalculation` y `scheduleReturn`, limitado a
Programación interna; el regreso conserva publicación, filtros, página y ventana.
Registro y transiciones usan el guard de borrador compartido en todos los accesos.

`/app/catalogo/tecnicos` consulta valores y alias compartidos. La búsqueda `query`
admite `*`; `attribute` y `offset` conservan filtro/página de 50. Reutiliza el
editor existente. `technicalReturn` solo admite una ficha interna de Flota/Ficha.
No guarda etiquetas en la URL. El modo de consulta no ofrece el editor.

## Stock y cobertura

Datos incluye `/app/datos/stock` después del Panel. Tres pestañas: Cobertura,
Existencias y Por revisar. Importaciones → Stock usa `?tipo=stock`.
`stockCalculation` fija captura/demanda; el detalle y sus páginas viven en URL.
`stockReturn` admite únicamente regreso seguro a la misma pantalla.
Ver [contrato](../modules/stock.md) y [DEC-087](../decisions/087-stock-coverage.md).


## Sede de las salidas

`site` repetida conserva el filtro histórico en Panel, Salidas, Repeticiones,
Vida histórica de componentes y Líquidos. Se transmite al profundizar y al regresar;
abrir un detalle conserva la página, cambiar el filtro reinicia su lista. En la
ficha del bus se aplica solo al historial ERP, no a su estado ni programación.
Stock utiliza una sola `site`, subordinando Depósito/Sector y manteniendo visible
que la demanda comparada pertenece a toda la flota. Las distribuciones del Panel
no guardan selecciones de sede. Ver DEC-088.
