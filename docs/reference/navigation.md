# Navegación de appAllin

Implementada el 2026-10-01 según DEC-056. Inicio permite elegir entre Ficha, Análisis,
Preventivos, Componentes y Proyección. Cada entrada abre su consulta inicial. Dentro de un
módulo, el menú lateral contiene únicamente sus vistas; **Cambiar módulo** abre un selector
con teclado y cierre con Escape. En móvil, **Vistas de ...** despliega la navegación local.

En escritorio, la barra lateral se oculta inicialmente. Acercar el cursor al borde izquierdo
la despliega sobre el contenido, sin reducir ni desplazar la consulta; al salir se oculta
con una demora breve. **Abrir navegación** permite abrirla mediante teclado o toque, y
**Cerrar navegación**, Escape o un clic fuera permiten cerrarla. Mientras sus controles
tienen el foco o el selector de módulos está abierto permanece disponible. Oculta, sus
controles quedan fuera del recorrido del teclado. En móvil se conserva la cabecera y el
despliegue de vistas por toque. El logo oficial enlaza a Inicio en todas las pantallas.

## Rutas de interfaz

`/` y `/app` muestran Inicio. Las rutas siguientes sirven la interfaz; no son endpoints de
datos. Los contratos HTTP existentes se mantienen. El prefijo `/app` recibe el documento
de entrada al abrir o recargar un enlace directo; las rutas API y archivos estáticos
inexistentes conservan sus errores.

| Módulo | Rutas bajo `/app` |
| --- | --- |
| Ficha | `/ficha/vehiculos`, `/ficha/componentes`, `/ficha/componentes-criticos` |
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
Desde ese detalle se puede consultar el análisis con `component` y `system`, o abrir la
gestión del componente con `edit_component`. La gestión mantiene sus formularios en diálogo.
Salidas por componente enlaza a Vida histórica con la misma identidad. Vida histórica usa
selección única para familia, código y condición; su detalle de intervalos conserva el
`calculation_id` publicado con el que se abrió, además del alcance consultado.
Preventivos representa el detalle abierto con `vehicle`, y Componentes con `edit_code`
o `edit_component`. Estos identificadores no contienen los borradores editables.

## Estado y regreso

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
