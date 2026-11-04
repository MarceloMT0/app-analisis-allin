# Gestion de componentes

Los filtros de consulta por componente, sistema, familia y estado del catalogo admiten varias
opciones con casillas. En componentes controlados se pueden combinar varios sistemas y familias;
en el plan por familia, varios tipos de trabajo y MP. Se aplica OR dentro de cada filtro y AND
entre filtros; sin seleccion no hay restriccion. Los cambios de filtro de catalogo reinician la
paginacion. La familia que define un plan y los campos de edicion mantienen seleccion unica.

## Alcance aprobado

La seccion principal **Componentes** permite revisar y corregir la clasificacion usada por
la app, relacionar codigos equivalentes y ajustar frecuencias generales, por variante o
codigo. Esta separada de Preventivos en la navegacion, pero es una seccion transversal de
la misma aplicacion y reutiliza su API, base de datos, worker y reglas. No modifica el
Maestro, el Plan, Salidas ni ningun otro Excel importado.

La navegacion local ofrece **Componentes controlados**, **Codigos ERP**,
**Planes por familia**, **Pendientes de clasificacion** e **Historial**.
Ver [rutas y regreso con filtros](../reference/navigation.md).

Sus tareas son:

- **Componentes controlados** y **Codigos ERP**: consultas complementarias con entradas propias.
  El primero es la entrada recomendada y muestra los codigos asociados y las familias del
  plan donde se acepta/usa cada componente; el segundo permite revisar una referencia ERP
  individual. El historial tiene una entrada propia en la navegacion local.
- **Planes por familia**: conserva el ciclo ordinario, los kilometros entre MPs, el retorno y
  los mantenimientos extraordinarios arriba. Debajo muestra una tabla de actividades con
  busqueda por actividad, componente o codigo ERP, filtros de tipo de trabajo y MP, y columnas
  que indican los MPs aplicables a cada actividad. El MP elegido arriba se resalta en la tabla.
  Una actividad ocupa una fila aun si contiene varios componentes. El detalle permanece
  cerrado hasta pulsar cualquier parte de una fila; entonces el panel lateral muestra sus
  componentes con su codigo principal del plan y sus sustitutos compatibles. Inicialmente
  propone como sustitutos los otros codigos asociados al componente efectivo; cada lista
  puede ampliarse o reducirse y se guarda por codigo principal. El panel se puede cerrar
  desde su encabezado. `MP0` no se presenta
  como MP. Los puntos de la tabla indican pertenencia de la actividad a cada MP; no expresan
  frecuencia individual por codigo.
- **Pendientes**: codigos sin clasificacion, clasificaciones ambiguas, frecuencias
  contradictorias y posibles diferencias entre el componente del maestro y la actividad
  del plan. Esta ultima deteccion es una ayuda para revision; no reclasifica por texto.
  El filtro Estado permite ver solo Sin clasificar, Pendiente o Con conflicto, con
  seleccion multiple. La seleccion se conserva al recargar y Limpiar la restablece.
  Familia no aparece como filtro de esta vista; se conserva en los catálogos que la usan.

Las capacidades compartidas siguen siendo:

- **Detalle y correccion**: descripciones observadas en las Salidas ERP, evidencia del
  maestro/plan, componente y sistema efectivos, codigos equivalentes, usos del plan,
  frecuencia familiar e impacto aproximado en vehiculos.
- **Historial**: actor, fecha, motivo cuando exista, valores anteriores/nuevos y opcion de deshacer una
  correccion activa.

## Contrato de datos

Las fuentes y operaciones se mantienen en capas distintas:

1. `import_source_rows`: Maestro, Plan y Salidas originales e inmutables por lote.
2. `operation_component_classifications`: clasificacion general aprobada por codigo y
   sus equivalentes.
3. `operation_component_frequencies`: frecuencia aprobada por componente y familia.
4. `operation_plan_sequence_intervals`: recorrido vigente aprobado para una transicion
   concreta de la secuencia familiar.
5. `operation_independent_component_policies`: frecuencia y compatibilidad de componentes
   fuera del plan.
6. `operation_plan_code_substitutions`: lista de sustitutos aprobados por codigo principal.
7. `audit_events`: historia de altas, cambios y reversiones.
8. `operation_component_workspace`: ajustes actuales de la mesa, con identidad estable
   del componente/sistema, frecuencia general y excepciones, palabras clave generales,
   descartes, compatibilidad general y control de consumo (DEC-067).

La lista de sustitutos se propone inicialmente desde los codigos del mismo componente, pero
una edicion aprobada prevalece sobre esa propuesta. Puede quedar vacia. Esta operacion no
reclasifica codigos ni altera cantidades, MP, frecuencias o fuentes importadas. La sustitucion
registrada se consulta en Planes por familia; su aplicacion automatica en ejecuciones o
calculos requiere un contrato posterior.

Las tablas operativas tienen version para concurrencia optimista. Deshacer no borra la
fila ni su auditoria: la desactiva, incrementa su version y solicita otro recalculo.

Los modos por codigo y por componente son dos vistas de la misma capa efectiva. Guardar
un componente agrupado valida el conjunto y las versiones vistas por el usuario, aplica
todas sus clasificaciones y frecuencias en una sola transaccion, registra auditoria por
correccion y crea un solo trabajo de recalculo. Quitar un codigo superpone componente y
sistema vacios para dejarlo pendiente; nunca elimina su fila del Maestro, Plan o Salidas.

La clasificacion es general para el grupo de codigos equivalentes. Las frecuencias
anteriores por componente + familia permanecen como respaldo; DEC-067 superpone la
jerarquia codigo > variante > componente al progreso actual. El plan conserva sus
filas, `ACTIVO_PLAN`, `Activo en Ficha`, cantidades, MP aplicables y actividades.

`PlanSecuencia` tiene otra responsabilidad: define el paso desde `MP_ACTUAL` hasta
`MP_SIGUIENTE_BASE` y el kilometraje que separa ambos. Ese intervalo no significa que el MP
actual se repita a esa distancia. `PlanEspeciales` define los MP extraordinarios y sus hitos
de kilometraje. La pantalla conserva estas tres ideas separadas:

1. recorrido entre MPs;
2. programacion de MP extraordinarios por kilometraje objetivo;
3. frecuencia efectiva de Componente Controlado + familia.

El kilometraje del primer punto ahora puede editarse al pulsarlo en el flujo. La correccion
se identifica por familia, MP actual y MP siguiente; conserva por separado el valor original
importado y el valor vigente. Guardar exige un motivo y crea un trabajo de recalculo. Restaurar
desactiva la correccion, incrementa su version y vuelve a aplicar el valor importado, sin borrar
la fila ni su auditoria. Si la fuente deja de contener esa misma transicion, la correccion no se
aplica silenciosamente a otro tramo.

Para ayudar a leer el contenido, `allin_core` marca como **intervalo propio** una frecuencia
positiva que no coincide con ninguno de los intervalos ordinarios activos de esa familia.
Una coincidencia se muestra dentro del paquete normal; datos faltantes o contradictorios
quedan visibles para revision. Esta agrupacion no decide si un trabajo fue ejecutado ni
modifica la regla usada por el calculo preventivo.

Para organizar el contenido de un MP, una actividad con `CAMBIO` e `INSPECCION` se clasifica
una sola vez como cambio. La inspeccion se entiende como paso previo al cambio y no genera
otro elemento bajo componentes a revisar. Solo las actividades sin `CAMBIO` pueden aparecer
como revisiones independientes. Ver DEC-041.

La API publica para cada fila de componente el campo `activity_role` (`change`, `review` u
`other`) calculado en `allin_core`, junto con las piezas del plan y sus cantidades por MP.
React agrupa por el texto de actividad, presenta una fila por actividad y une
sus MPs aplicables. No vuelve a inferir el rol desde el texto. Las actividades de cambio se
ordenan primero, luego revisiones y otros trabajos; dentro de cada rol se prioriza la mayor
cantidad de componentes y se usa el nombre como desempate. Ver DEC-042.

Al entrar en la vista se selecciona el primer MP del ciclo ordinario. Si una familia no tiene
ciclo, se usa su primer extraordinario o, como ultimo recurso, el primer tipo distinto de
`MP0`. Todos los MP reales del lote vigente estan cubiertos por los controles superiores.

Las frecuencias se administran solo en kilometros. La mesa edita el valor general y
excepciones opcionales por variante y codigo; una excepcion nunca se crea automaticamente
por marca o descripcion. La vista Planes por familia agrupa las filas importadas en
`allin_core` y conserva su pertenencia a MP.
Las familias mostradas como aceptadas son las familias donde alguno de los codigos del
componente aparece en el plan activo.

Si el componente esta fuera del plan, el encabezado muestra **Control por kilometraje**.
Usa la misma mesa de frecuencias. Las politicas independientes anteriores, incluidas
sus excepciones codigo + familia y restricciones de familia, siguen como respaldo
cuando no existe una configuracion nueva. No hay editor de familias en esta mesa.
La compatibilidad tecnica se declara por separado y no cambia una frecuencia por si sola.

La inicializacion desde el Maestro se ejecuta de forma explicita con
`scripts/seed_independent_component_frequencies.py`. Solo propone componentes fuera del plan
cuando todos sus codigos actuales tienen exactamente una `Frecuencia Km` positiva. Si los valores
coinciden, crea una base uniforme. Si varian, usa el valor mas repetido como base, el menor en caso
de empate, activa la variacion por codigo y conserva como excepciones los valores distintos. No
rellena datos faltantes, no resuelve conflictos, no sobrescribe una politica existente y no cambia
los archivos importados. `--apply` registra auditoria y solicita un unico recalculo al worker.

DEC-050 elimino de la experiencia operativa la distincion entre frecuencia importada y
frecuencia corregida. Su valor por Componente Controlado + familia sigue como respaldo
cuando DEC-067 no lo sustituye con una frecuencia nueva. El worker toma el valor importado
solo para inicializar pares sin registro cuando todos los cambios activos coinciden en una cifra
positiva. Una vez creado, no lo sobrescribe con importaciones posteriores. Los valores ausentes
o contradictorios quedan en Revisar. Cada edicion conserva valor anterior, valor nuevo, actor,
fecha y version en `audit_events`. El motivo escrito es opcional al editar un componente o codigo.

Consumo define ahora el tratamiento general para Salidas Repetidas; conserva las
politicas anteriores por familia hasta guardar explicitamente el control general. **Liquido**
guarda unidad exacta, ventana, margen y minimo de otros buses validos; el worker obtiene la mediana
familiar o, si falta muestra, la de la flota. **Unidades instaladas** guarda la capacidad fisica y
una ventana de respaldo; el calculo usa primero la frecuencia vigente y no agrega tolerancia al
cupo. Sin politica, el componente usa 20 dias o menos o menos del 75 % de la frecuencia del codigo
instalado. Esta seleccion es explicita: el calculo no decide que algo es liquido por contener
palabras como aceite.
La inicializacion controlada de los componentes liquidos ya confirmados se puede previsualizar y
aplicar con `scripts/seed_liquid_analysis_policies.py`; nunca modifica Excel y audita cada alta.

Para ayudar a clasificar, el detalle consulta la columna `Descripcion` de las Salidas ERP
del lote publicado para el codigo seleccionado. Muestra cada variante distinta, la cantidad
de movimientos donde aparece y la fecha de la ultima salida. Esta evidencia no cambia ni
recomienda automaticamente el componente, el sistema o las equivalencias. Cuando el codigo
no aparece en Salidas, se usa la descripción disponible en el Maestro o el Plan como
respaldo; su procedencia permanece consultable en el detalle.

Pendientes y Por código destacan la descripción y muestran el código debajo. La variante
principal es la que tiene más movimientos; en empate se usa la más reciente. La lista
no repite la línea «Referencia Maestro/Plan». El detalle conserva la procedencia y
todas las variantes con cantidad y última fecha. Ver DEC-044 para selección de evidencia.

## Aplicacion de reglas

El detalle usa tres pestanas: **Productos y uso**, **Frecuencias** y **Consumo**.
Productos y uso permite buscar, asociar un codigo existente en el catalogo, retirarlo,
abrir sus datos, editar su regla y consultar vehiculos. La jerarquia persistida es
componente > variante con nombre > codigos ERP. Una variante admite varios codigos;
Editar compatibilidad cambia su regla compartida. Los codigos con regla propia muestran
«Compatibilidad especifica»; volver a la regla compartida restaura la herencia. Las
excepciones conservan su historial al cambiar la variante. Sin variante agrupa los
codigos directamente pertenecientes al componente.
La asociacion es explicita, sin deducir equivalencias ni viscosidades desde textos.
Agregar un codigo permite seleccionar variante en el mismo guardado atomico.

DEC-067 incorpora la mesa aprobada del HTML v7: Sin clasificar a la izquierda y
variantes opcionales a la derecha. Todas las sugerencias aparecen una vez por codigo,
con destinos rapidos; varias coincidencias de variante requieren elegir un destino.
Hay palabras clave por componente y variante, descartes recuperables y arrastre
individual con alternativa Mover a. La casilla indica En uso/Fuera de uso; un codigo
inactivo sigue visible. Los menus cierran al salir o pulsar Escape. El estado de
publicacion se presenta como un icono con informacion al pasar el cursor o enfocar.

Frecuencias muestra un valor general y tarjetas por variante, con los codigos
desplegables en su contenedor. Se edita en el sitio, con Guardar/Cancelar, y se puede
restaurar herencia. Prioridad: codigo > variante > componente. Los valores anteriores
solo son respaldo cuando resultan univocos; los distintos se conservan para revisar,
sin inventar una frecuencia comun. Se elimina la dimension familia del editor actual.
La frecuencia por codigo se aplica al progreso vigente y criterios de Salidas Repetidas;
no modifica la secuencia del plan MP ni reescribe intervalos historicos publicados.
El detalle ERP dirige a este mismo editor mediante `frequencyCode`.

Consumo tiene un resumen y Editar, con tres tipos: Piezas (criterios estandar de 20 dias
o antes del 75 %), Varias unidades (cupo instalado sin tolerancia) y Liquidos (ventana
kilometrica y margen sobre referencia). Unidad, muestra y recorrido de respaldo se
presentan en Mas opciones. Se conservan las unidades originales y las salidas reales.
Las politicas anteriores distintas se muestran antes de que el usuario decida unificarlas;
guardar establece un control general para el componente y las familias futuras.
Las restricciones familiares antiguas permanecen en una opcion secundaria cuando existen.

Cada operacion abre su propio formulario y se guarda directamente. No hay un borrador
global ni un segundo Guardar cambios del componente. La actualizacion agrupada conserva
los codigos, versiones, frecuencias y controles ajenos a esa operacion. El cliente envia
`expected_output_quota_versions` con todas las reglas vistas; si otra edicion agrego,
cambio o elimino alguna, devuelve 409 antes de reemplazar el conjunto. Los clientes
anteriores que omiten este campo mantienen su contrato. Reenviar clasificaciones o
controles de consumo sin cambios no crea correcciones, no aumenta sus versiones y
no agrega eventos de auditoria para esas operaciones.

El detalle de Codigo ERP usa Datos, Uso y Frecuencia. Origen, equivalencias y usos del
plan quedan en desplegables secundarios. La regla tecnica se edita en su contexto,
sin abandonar el codigo. No existe una casilla adicional para confirmar la asociacion.
Ver [ficha tecnica y compatibilidad](technical-compatibility.md).

`allin_core.component_management` construye una vista efectiva en memoria:

- normaliza codigo, componente, sistema y familia;
- rechaza grupos equivalentes que asignen significados incompatibles;
- superpone clasificaciones y la frecuencia vigente sobre copias de las filas importadas;
- conserva intactos los `payload` originales;
- alimenta el catalogo del paquete, los eventos ERP y `component-progress-v4`.

La API nunca recalcula todos los componentes dentro de la peticion. Guardar o deshacer
una correccion crea un `recalculation_job`; el worker publica despues una nueva version
completa. Mientras tanto permanece visible el ultimo calculo valido.

## API

Prefijo: `/preventivos/componentes`.

El prefijo se conserva por compatibilidad con el piloto y porque sus primeros consumidores
son los calculos preventivos. La ubicacion principal de la pantalla no cambia el contrato
HTTP ni crea un servicio independiente.

| Metodo y ruta | Funcion |
|---|---|
| `GET /` | Catalogo paginado, filtros, opciones y conteos de revision. |
| `GET /historial` | Ultimos cambios de clasificacion y frecuencia. |
| `GET /planes?family=` | Secuencia ordinaria, MP especiales y cambios efectivos agrupados por familia y MP, con el rol de su intervalo. |
| `POST /planes/secuencia/intervalo` | Guarda una correccion versionada del recorrido entre dos MP y solicita recalculo. |
| `POST /planes/secuencia/intervalo/restaurar` | Desactiva la correccion y vuelve al valor importado, conservando auditoria. |
| `GET /{codigo}` | Evidencia del Maestro/Plan y descripciones de Salidas ERP, usos del plan y correcciones activas. |
| `POST /{codigo}/correccion` | Guarda clasificacion/equivalencias y una frecuencia opcional; puede solicitar recalculo. |
| `POST /correcciones/{tipo}/{id}/deshacer` | Desactiva una clasificacion o restaura la frecuencia vigente anterior; conserva historia y puede solicitar recalculo. |
| `GET /agrupados` | Lista filtrable y paginada de componentes controlados. |
| `GET /agrupados/detalle?component=` | Detalle agrupado con codigos, evidencia y frecuencias. |
| `POST /agrupados/correccion` | Renombra, cambia sistema/frecuencias, administra codigos y guarda atomicamente las politicas de frecuencia independiente y analisis de salidas. |

## Limites del primer corte

- No se escriben los cambios de regreso a Excel.
- No se acepta una recomendacion automatica como decision: el usuario confirma el cambio al guardar.
- No se modifica la actividad del plan, cantidades, unidades o MP aplicables desde esta
  pestaña. Solo el recorrido de una transicion confirmada es editable.
- Las frecuencias actuales solo usan kilometros. DEC-067 agrega excepciones por codigo
  tambien dentro del plan, sin modificar su secuencia MP ni agregar reglas por tiempo.
- La semilla desde Maestro no completa componentes con codigos sin frecuencia ni elige entre
  valores contradictorios; esos casos permanecen pendientes de definicion humana.
- El conteo de impacto indica vehiculos de familias relacionadas; no promete una cifra
  final antes de que el worker recalcule.
- Se catalogan los codigos de Maestro, Plan y Salidas del ultimo lote publicado.
  Un codigo exclusivo de Salidas aparece Sin clasificar hasta una correccion explicita.
- Las correcciones son funcionalidad nueva de la web y no paridad literal con Excel.
- Las frecuencias del plan sin un valor importado unico y positivo no se completan
  automaticamente; permanecen en Revisar hasta una decision humana.
- El contenedor puede quedar sin codigos y conserva su configuracion. Solo pueden agregarse codigos presentes en
  el catalogo cargado. Renombrar a un componente que ya existe se rechaza para evitar una
  fusion accidental; para mover codigos se abre el componente de destino.

## Verificacion

- `tests/core/test_component_management.py`: superposicion inmutable, equivalencias,
  frecuencia familiar, pertenencia a MP y agrupacion del plan.
- `tests/api/test_preventivos.py`: catalogo, plan familiar, correccion, auditoria, recalc y deshacer.
- `apps/web/tests/components.spec.ts`: recorrido visible, guardado y ancho movil con API
  simulada.
- `npm run smoke:components`: catalogo y detalle reales en escritorio/movil, bloqueando
  cualquier metodo de escritura.
- Las pruebas de `component-progress-v4` deben seguir pasando para asegurar que, sin
  correcciones activas, el resultado anterior no cambia.

En esta implementacion, `$allin-excel-ui` se uso solo como referencia de jerarquia,
paleta y legibilidad, y `$modificar-fichas-allin` no se uso para desarrollar la web.

Las tarjetas muestran nombre, regla, cantidad y codigos. Directamente en el componente
agrupa los que no tienen variante; un componente sin variantes usa ese mismo contenedor.
La busqueda filtra sin cambiar asociaciones.


## Disponibilidad de codigos

Dejar de usar marca un codigo ERP como Inactivo. Reactivar revierte ese estado.
No es quitar su clasificacion, eliminarlo, desactivar el componente ni desactivar
su regla de compatibilidad. Cada codigo tiene su propio estado; no se propaga a
variantes, equivalentes ni sustitutos. Sin correccion de estado, el codigo esta Activo.

La tabla operation_component_code_states conserva codigo como identidad estable,
estado, version, motivo, actor y fecha, sin ligarse a una fila/lote importado.
Los cambios generan auditoria component_code_state y aparecen en Historial. Se exige
la version vista; una edicion concurrente devuelve 409 y conserva el formulario.
Repetir el mismo estado con la version vigente no crea versiones ni auditorias nuevas.

Productos y uso ofrece la casilla En uso; al desmarcarla el codigo permanece visible
como Fuera de uso y puede reactivarse en el mismo lugar. El detalle de Codigo ERP ofrece
la misma operacion. La lista general de codigos ERP usa activos por defecto y permite incluir
inactivos. Las clasificaciones y asociaciones siguen completas en detalle para que
un guardado de nombre, frecuencias o consumo no retire accidentalmente los inactivos.
Los selectores de nuevos miembros de variantes y de nuevas excepciones por codigo
no ofrecen inactivos. La API rechaza nuevas asociaciones a variantes, nuevos codigos
agregados al componente y nuevos sustitutos inactivos. Para volver a usarlos se debe
reactivar el codigo primero.

Los planes y relaciones existentes no se eliminan: se muestran los codigos inactivos
con una etiqueta y los sustitutos anteriores se pueden retirar. Cambiar un plan es
una operacion distinta. Las compatibilidades tecnicas y consultas de vehiculos/ERP,
los mantenimientos, frecuencias, proyeccion e historia conservan sus resultados.
Esta operacion no solicita recalculos; los filtros de disponibilidad son inmediatos.


## Codigos observados en Salidas

El catalogo es la union de Maestro, Plan, correcciones operativas y codigos no vacios
observados en Salidas del ultimo lote publicado. `allin_core.build_component_catalog`
normaliza y deduplica por codigo completo; .N y .R no se fusionan. Un codigo que solo
aparece en Salidas nace Sin clasificar, sin componente/sistema, frecuencia ni plan
inferidos. Su descripcion, movimientos y fechas provienen de la evidencia ERP existente.
Se puede consultar, clasificar y desactivar/reactivar desde los mismos controles.

El adaptador obtiene los codigos del resumen ERP preparado por lote; conserva la consulta
de codigos JSON distintos como respaldo para lotes aun no preparados. No carga movimientos
completos en HTTP. El mismo catalogo alimenta la gestion y la compatibilidad. Una nueva importacion
publicada cambia el lote y la clave de cache: sus codigos aparecen sin una alta manual.
Lotes fallidos o pendientes no alimentan el catalogo. Las correcciones y el estado de
uso siguen prevaleciendo; consultar el catalogo no escribe auditoria, filas de Maestro
ni trabajos de calculo. La incorporacion del codigo no inserta otro movimiento original.

La etiqueta importada «PENDIENTE DE CLASIFICAR» equivale a ausencia de clasificación
(ignorando mayúsculas y espacios). El catálogo conserva la etiqueta importada como
procedencia, pero deja componente/sistema efectivos vacíos y estado Sin clasificar.
También entra en la bandeja y sugerencias; no crea un componente controlado con ese
nombre. Una clasificación operativa válida conserva su precedencia. No se modifica
el Excel, la fila importada ni las publicaciones históricas.

Pendientes envía sus estados al servidor antes de paginar: por defecto Sin clasificar,
Pendiente y Con conflicto, o solo los estados elegidos. El total y las páginas no
incluyen códigos correctos o corregidos ocultados después de obtener la página.

En Códigos ERP y Pendientes, la descripción del producto es el texto principal y
el código aparece debajo con menor énfasis. Se prioriza la descripción de Salidas
ERP; si no existe, se usa la de Maestro/Plan sin mostrar una referencia duplicada.
Las tarjetas de Productos y uso y el editor de código conservan esa misma jerarquía.
Movimientos, fecha y observaciones siguen siendo secundarios; las fuentes completas
permanecen disponibles en el detalle de origen, sin alterar clasificaciones ni reglas.

El editor de código mantiene clasificación y guardado juntos. Las observaciones quedan
visibles y cada uso en plan muestra su familia y frecuencia (o «Sin frecuencia»), con
un acceso a la configuración del componente en otra pestaña para conservar el borrador.
«Códigos equivalentes» permite añadir referencias mediante Añadir/Enter y quitarlas
individualmente; se mantiene el contrato de equivalencias existente, sin conceder
compatibilidad técnica ni sustituciones implícitas. «Datos de origen» empieza plegado
y reúne descripción/clasificación importadas y variantes ERP con cantidad y última
fecha. El editor conserva los datos escritos al cambiar de pestaña.

Verificacion: tests/core/test_component_management.py y tests/api/test_compatibility_api.py
cubren deduplicacion, ausencia de inferencias, clasificacion de un codigo exclusivo ERP,
conservacion de estado y siguiente lote. Desde apps/web, `node scripts/smoke-catalog-outputs.mjs`
comprueba una referencia real en escritorio/movil con escrituras bloqueadas.


## Palabras clave y sugerencias

El menu de componente o variante permite editar patrones tipo Excel. El dialogo general
Palabras clave ofrece ambos alcances. Todas las sugerencias se consultan en Sin clasificar,
con pestanas Sugeridos, Todos y Descartados; no hay que elegir primero una variante.
Los patrones usan *, ?, escapes ~ y busqueda sin distinguir mayusculas sobre descripciones
ERP y Maestro/Plan. Cada codigo aparece una sola vez. Si hay coincidencia de variante,
prevalece sobre la general; varias variantes requieren elegir destino. Una coincidencia
solo general permite Asociar sin variante. Descartar oculta la propuesta en Sugeridos,
conserva el codigo y permite restaurarla. Los codigos fuera de uso siguen visibles pero
no se pueden asociar sin reactivarlos.

operation_variant_keywords conserva patrones/version por variante; los generales y
los descartes se guardan en operation_component_workspace. Guardar patrones no clasifica,
no concede compatibilidad y no solicita calculos. Las importaciones siguientes reutilizan
los mismos ajustes estables; una nueva coincidencia sigue requiriendo una accion humana.

Asociar, arrastrar y Mover a validan lote publicado, clasificacion, estado y version de
politica/variante. La operacion es atomica, conserva los otros codigos y sus ajustes y
solicita los trabajos pertinentes. Una declaracion propia de compatibilidad se conserva
al mover el codigo; pertenencia y compatibilidad son decisiones distintas.

## Lecturas y publicación de rendimiento (DEC-068)

La mesa consulta configuración y bandeja por separado. Buscar o paginar conserva los
formularios y la lista anterior mientras llega la siguiente respuesta. Las acciones que
dependen del lote/revisión permanecen bloqueadas cuando esa respuesta es anterior.
La identidad mínima procede de la lista; un sistema ambiguo requiere elegirlo.

Las descripciones, conteos y fechas se leen del resumen ERP del lote, preparado por el
worker con las mismas reglas y orden del núcleo. La evidencia conserva su procedencia.
El catálogo efectivo se comparte entre adaptadores y su caché usa revisiones específicas.
Las lecturas de clasificación, frecuencia y compatibilidad actuales usan revisiones
de catálogo, frecuencia, compatibilidad y datos técnicos. Una corrección técnica
invalida esta revisión porque puede resolver una condición o excepción vigente.
El detalle de un código reutiliza esa instantánea y conserva el origen de la declaración
propietaria cuando es equivalente. Sus pestañas se montan bajo demanda; los borradores
permanecen en el editor padre. Las sugerencias de componente/sistema aparecen al enfocar
el campo y se filtran por el texto introducido, sin limitar la entrada libre.

Configuración, resultados de compatibilidad y propuestas tienen lecturas independientes;
las propuestas se consultan al abrir su diálogo. Las publicaciones nuevas comparten
perfiles y declaraciones inmutables, conservando las explicaciones históricas y el lector
anterior. Frecuencias monta solo la pestaña y los grupos abiertos; los borradores sobreviven
a su desmontaje. El estado de actualización proviene del endpoint pequeño de publicaciones.

## Cantidad mínima para reconocer un cambio (DEC-069)

Componentes → detalle → Consumo muestra primero «Mínimo general». Permite editarlo una
vez para todo el componente, ajustar variantes y desplegar los códigos solo para excepciones.
Hereda código > variante > componente > Excel, como Frecuencias. «Usar variante», «Usar
general» y «Usar dato de Excel» eliminan solo el ajuste elegido y conservan los de sus hijos.
Las correcciones prevalecen sobre importaciones posteriores, con versión y auditoría.
Se muestran unidades observadas en resultados de Salidas o las del plan como respaldo;
no se realizan conversiones. Salidas repetidas conserva su propio editor independiente.

Guardar/restaurar encola cálculo preventivo y mantiene la publicación anterior hasta
completarlo. No cambia frecuencias, planes, compatibilidades ni filas importadas. La
regla del mínimo sigue procediendo del núcleo y las salidas menores permanecen como
consumo. La entrega no cambia los valores vigentes sin una edición explícita.

## Frecuencias y excepciones técnicas (DEC-071)

Productos y uso concentra nombre/sistema, variantes, códigos y compatibilidad.
Frecuencias replica el HTML v12: general arriba, variantes apiladas y «Añadir excepción»
dentro de cada variante. Se eligen características, valores y kilometraje, sin crear
subvariantes. El orden es excepción técnica coincidente > variante > general > respaldo
anterior. Usar general conserva las excepciones. Datos desconocidos relevantes quedan
pendientes; reglas superpuestas se rechazan. Hay simulación opcional por vehículo y
paginación usando el evaluador del worker, sin conceder compatibilidad.

Los ajustes antiguos por código se conservan en un apartado secundario restaurable;
el editor no crea más. Guardar conserva versión/auditoría y publica mediante worker.
El progreso v5 y la proyección consumen frecuencia por padrón/código; las publicaciones
históricas anteriores permanecen inmutables. No se cargan los valores ficticios del HTML.
Ver DEC-071 y API. Esta estructura sustituye la edición por código de DEC-067.


## Frecuencias integradas (DEC-073)

Se elimina «Ver valores anteriores»: general, variantes y excepciones muestran las
frecuencias operativas. Diferencias heredadas por familia/código se agrupan por valor,
permiten editar el grupo y Usar general, con control de versión. Ausencias o ambigüedades
se conservan Por revisar. Excepciones técnicas de variantes y ajustes explícitos por
código siguen prevaleciendo según el contrato vigente.

La adaptación idempotente es `uv run python scripts/adapt_component_frequencies.py`:
genera revisión privada y no guarda. `--apply` exige equivalencia por padrón/código,
auditada, dentro de una transacción; conserva ajustes editados. Está limitada a esta
copia (5434/allin_analisis), no a oficina. No introducir datos privados en Alembic.

## Revisión de códigos con configuración actual

El catálogo, Pendientes y Datos del código comparten la revisión actual del núcleo:
compatibilidad declarada y frecuencia resuelta por padrón, con la misma precedencia
de general, variante, código y excepciones técnicas. Los datos del plan son respaldo
solo cuando no hay un ajuste operativo que los sustituya. Una ausencia o diferencia
antigua ya resuelta no genera Pendiente. Una excepción vigente con valor pendiente,
datos técnicos necesarios ausentes o asociación contradictoria conserva su aviso.

La compatibilidad no se infiere del uso en planes ni de equivalencias. Los padrones
incompatibles o excluidos no generan un pendiente de frecuencia. Un código de inventario
sin control de mantenimiento no requiere frecuencia por el solo hecho de estar clasificado.

Datos muestra «Configuración actual», variante, condiciones de uso, frecuencia uniforme
o rango y un desglose por familia bajo demanda. Las referencias del plan importado quedan
dentro de «Datos de origen»; se conserva `plan_usages` sin reinterpretar sus filas.
La revisión es operativa actual, distinta del último resultado publicado del worker.
No reescribe publicaciones históricas, reglas, planes ni auditorías. La preparación se
comparte por lote y revisiones; no hay consultas por padrón/código ni lecturas ERP nuevas.
