# Navegación de appAllin

Implementada el 2026-10-01 según DEC-056. Inicio permite elegir entre Ficha, Análisis,
Preventivos, Componentes, Proyección y Alertas. Cada entrada abre su consulta inicial. Dentro de un
módulo, el menú lateral contiene únicamente sus vistas; **Cambiar módulo** abre un selector
con teclado y cierre con Escape. En móvil, **Vistas de ...** despliega la navegación local.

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

`/` y `/app` muestran Inicio. Las rutas siguientes sirven la interfaz; no son endpoints de
datos. Los contratos HTTP existentes se mantienen. El prefijo `/app` recibe el documento
de entrada al abrir o recargar un enlace directo; las rutas API y archivos estáticos
inexistentes conservan sus errores.

| Módulo | Rutas bajo `/app` |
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
Productos y uso, Frecuencias y Consumo; cada codigo abre Datos, Uso y Frecuencia.
Las operaciones se editan y guardan en formularios propios; el detalle del componente
permanece abierto. Productos y uso contiene tarjetas de variantes con nombre y sus
codigos. La mesa muestra Sin clasificar a la izquierda y variantes o codigos directos a
la derecha. Los menus de tres puntos se cierran al pulsar fuera o Escape. Crear variante
solo pide nombre; su menu separa compatibilidad, palabras clave, renombrar y eliminar.
La insignia Compatibilidad especifica identifica una excepcion propia del codigo.
`compatibilityCode` abre el dialogo de la regla de ese codigo sobre el componente; al
cerrarlo se conserva la seleccion del componente. El antiguo `componentSection` ya no
selecciona una pestana independiente. Los enlaces desde Codigo ERP y los resultados
abren esa misma gestion. `frequencyCode` abre Frecuencias con el editor del codigo;
el detalle ERP enlaza alli para mantener una sola forma de editar la jerarquia.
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

Alertas conserva `kind`, `view`, `subject`, `query`, `offset` y `alert_case` en URL.
La entrada de Preventivos redirige a la misma bandeja con `kind=overdue&target=mp`.
La publicación permanece fija al consultar casos; una nueva ofrece Actualizar vista.
