# Ficha del vehiculo

## Consumo de líquidos

`/app/ficha/consumo-liquidos` ordena los buses por galones retirados en sus últimos
15.000 km, hasta la fecha de corte elegida. No utiliza un periodo por días ni
extrapola ventanas incompletas. Familia y flota muestran el promedio aritmético de
otros buses comparables, excluyendo el propio padrón, con el mínimo de muestra
configurado. Los ceros con ventana válida cuentan; filtrar familias o paginar no
altera las referencias.

Los datos diarios se recorren hacia atrás hasta cubrir 15.000 km. Cada salida se
ubica al kilometraje de cierre de su día (la misma granularidad de la fuente ERP).
Se incluyen salidas cuyo cierre está estrictamente dentro de los últimos 15.000 km;
una salida sobre el borde exacto queda fuera. No se prorratea una OT. Los kilómetros
mostrados para ventanas completas son 15.000, aunque el día límite aporte recorrido
anterior al borde. Faltantes diarios, km inválidos, cantidades inciertas, unidades
no convertibles e historial insuficiente producen Por revisar, sin tasa ni posición.

Abrir un padrón muestra 3, 6 (inicial) o 12 cierres mensuales: para cada cierre
se evalúan los últimos 15.000 km del bus y los de los pares en ese corte. No es
la suma de salidas de ese mes. El detalle conserva comienzo/fin de cada ventana,
promedios, evidencia ERP, OT, código, descripción y fila original.

La vista usa GLN: litros y abreviaturas explícitas se dividen entre 3,785411784
(galón US). Conserva cantidad/unidad original; no infiere volumen de UN ni de
descripciones de envases. Incluye cambios, rellenos y la última salida abierta;
las confirmaciones MP no son consumo. No modifica alertas, frecuencias ni las
medianas o tasas de Vida histórica/Salidas repetidas.

La fase `liquid_consumption` publica hechos diarios y evidencia tipados (0034)
en la transacción preventiva. El lector reutiliza esos hechos, sin migración ni
recálculo de las fuentes, con `conversion_version=liquid-volume-us-gallon-v1` y
`window_version=liquid-last-15000-km-mean-v1`. El núcleo resuelve límites,
calidad y promedios. HTTP recupera kilómetros por bloques ampliables para buses
que todavía no alcanzan 15.000 km y agrega cantidades mediante una unión de
límites por padrón, sin consultas por bus ni lecturas de filas importadas. El
historial no se limita artificialmente a un año. La caché acotada identifica
publicación de origen, versiones, líquido y corte.

Los días recuperados se comparten entre líquidos y cortes mediante un índice
compacto de kilómetros por origen inmutable (LRU de dos orígenes). Se amplían
solo los rangos faltantes, con coordinación por origen y descarte ante fallo.
El histórico copia únicamente el padrón solicitado; las referencias conservan
el alcance completo. Ver la [auditoría de carga](../reviews/loading-performance-2026-11-02.md).

Las consultas fijan `calculation_id` y siguen el origen explícito del producto.
La interfaz conserva su publicación hasta actualizar y usa el estado pequeño
existente para detectar otra. Una publicación sin hechos muestra Pendiente de cálculo.

La ficha separa Estado de componentes y Datos tecnicos en pestanas.
Datos tecnicos agrupa atributos relacionados y permite corregir cada uno, con
procedencia, auditoria, diferencias con Excel y restauracion. Dentro del detalle de cada
componente del bus aparece el atajo «Componente ↗», que abre ese
componente en Productos y uso. No monta filtros, tabla, paginación ni consultas de
compatibilidad dentro de Ficha. La consulta y gestión permanecen en Componentes,
separadas de los estados de desgaste. Los demas
calculos de Ficha mantienen su alcance de consulta. Ver
[ficha tecnica y compatibilidad](technical-compatibility.md).

Los filtros de consulta admiten varias familias y estados operativos en Por vehiculo y en la
comparacion de componentes criticos, varios sistemas en el catalogo de componentes y varias
familias y estados en la ficha de un componente. Dentro de un vehiculo, Sistema y Estado tambien
permiten varias opciones; los contadores de estado activan o desactivan cada opcion sin sustituir
las demas. Se aplica OR dentro de cada filtro y AND entre filtros. Sin seleccion no se restringe
esa dimension; los cambios de filtros paginados vuelven a la primera pagina.

En la ficha de un componente, **Código** aparece a la derecha de Estado y admite
una referencia ERP exacta o **Todos**. El selector muestra código y descripción ERP
del mismo lote publicado,
priorizando la descripción observada en Salidas (cantidad, fecha y texto) y usando
Maestro cuando no existe esa evidencia. La descripción seleccionada queda visible
debajo de los filtros y en el detalle del uso, sin modificar las fuentes.
Todos conserva las tarjetas y la evidencia
actuales. Una referencia muestra, para cada padrón relacionado con el componente,
su último cambio con ese código y el recorrido hasta el siguiente cambio del
componente, aunque utilice otra referencia. Sin cambio posterior, muestra kilómetros
acumulados al corte; sin antecedente, «Sin cambio registrado». La selección no elimina
los padrones sin antecedente de ese código ni amplía la relación componente/padrón.
Familia, Estado y los contadores siguen filtrando el estado de mantenimiento actual
del componente; el estado de uso del código se presenta en cada tarjeta.

El detalle de una tarjeta con código seleccionado conserva fecha, OT, kilometraje,
referencias del cambio siguiente y advertencias de esa misma publicación. Usa cambios
operativos reconocidos (mínimos y anulaciones aplicados), no intervalos de consumo de
líquidos. Los eventos multicódigo, el orden diario no verificable y los kilometrajes
ausentes o decrecientes requieren revisión y no muestran una duración ficticia.
Son evidencias de cambios, no una comprobación física de instalación.

`allin_core.component_code_usage` resuelve estos intervalos. El worker publica
`ficha-code-use`, opciones por componente y un marcador de disponibilidad dentro de la
transacción del cálculo preventivo. La API lee solo los padrones de la página solicitada.
No se consultan movimientos individuales ni se aplican reglas operativas actuales sobre
un cálculo antiguo. Las publicaciones anteriores sin esta representación conservan
Todos; necesitan un nuevo cálculo para habilitar usos por código.

La navegacion actual ofrece Vehiculos, Componentes en flota y Componentes criticos.
Vehiculos abre directamente la ficha del ultimo bus consultado en la sesion, o del primero
disponible. La cabecera compacta permite cambiar mediante padron exacto y **Abrir ficha**.
**Ver lista de vehiculos** conserva el acceso secundario a la lista y sus filtros.
Ver [rutas y regreso con filtros](../reference/navigation.md).

## Alcance del primer corte

Ficha es un modulo principal de la misma appAllin. Su primera version ofrece dos consultas
complementarias sobre datos ya importados y resultados publicados: **Vehiculos** y
**Componentes en flota**. Este primer corte no modifica Excel. DEC-062 agrega despues
los datos tecnicos editables y la consulta de compatibilidad descritos arriba.

La pantalla permite:

- buscar exclusivamente por padron exacto y filtrar por familia y estado operativo;
- abrir la ficha desde cualquier parte de la fila;
- consultar identidad, kilometraje al corte, proximo MP y componentes que requieren
  atencion;
- filtrar componentes por texto, sistema y estado;
- abrir un componente para consultar ultimo registro, OT, kilometraje, codigo, condicion,
  frecuencia y recorrido respecto de la referencia.
- cambiar a **Componentes en flota**, buscar un Componente Controlado y consultar en que padrones
  aparece, sus estados, familias, frecuencias y ultimos registros.
- seleccionar varios componentes criticos y comparar los padrones con mayor desfase.

## Ficha por componente

### Salidas que no alcanzan el mínimo de cambio

La etiqueta visible «Sin cambio registrado» sustituye a «Sin registro» en tarjetas,
contadores, filtros y detalles. El identificador publicado `Sin registro` se conserva
para leer históricos y filtros guardados. No significa que no existan movimientos ERP.

Al abrir el detalle de un componente, «Salidas por debajo del mínimo» consulta solo
ese padrón/componente/sistema y la publicación capturada al abrirlo. Muestra fecha,
OT, código, descripción, cantidad neta, unidad original y mínimo utilizado, en páginas
de diez grupos ordenados desde el más reciente. Incluye salidas anteriores y posteriores
al último cambio válido; no reinicia recorrido ni sustituye su evidencia.

El mismo evaluador ERP recoge los grupos rechazados al aplicar el umbral, después de
conciliar anulaciones y antes de expandir grupos. Conserva agrupación por fecha, OT,
padrón, código y descripción; no convierte unidades. Unidades mezcladas o ausentes se
indican sin atribuirles una unidad común. No se multiplican grupos por filas duplicadas
del catálogo que produzcan la misma evidencia. Las filas originales quedan referenciadas.

El worker publica estas consultas de manera atómica en `published_query_data` junto al
cálculo, desde las mismas entradas capturadas. HTTP no recorre las Salidas ni reevalúa
con mínimos actuales. Publicaciones anteriores sin esta evidencia muestran «detalle
no disponible», diferenciándolo de una consulta completa con cero salidas. Los procesos
genéricos de preparación conservan esta evidencia; no la reconstruyen retrospectivamente.

DEC-036 agrega una lectura transversal del mismo snapshot. La identidad se forma con
`Componente Controlado + Sistema`, para no mezclar piezas homonimas de sistemas distintos.
La lista prioriza componentes con padrones Vencidos, Proximos o por Revisar. Su detalle
muestra tarjetas por padron, con familia, estado operativo, kilometraje actual, recorrido,
frecuencia y evidencia del ultimo cambio; la familia y el estado se pueden filtrar.

`allin_core.component_fleet_sheet` realiza la agrupacion y el orden determinista. FastAPI
obtiene los `vehicle-sheet-v1` del ultimo calculo publicado y aplica paginacion y filtros;
React no deriva estados ni porcentajes. Es una proyeccion de consulta, por lo que no agrega
una tabla ni exige recalcular los snapshots ya existentes.

## Comparacion de componentes criticos

DEC-037 agrega una consulta combinada, ahora accesible como vista propia **Componentes criticos** (DEC-056). La seleccion conserva la
identidad `Componente Controlado + Sistema`. Un padron se incluye cuando al menos uno de
los componentes relacionados coincide con las situaciones elegidas: Vencido, Proximo o
Revisar; Vencido queda marcado inicialmente. Si un componente seleccionado no pertenece
al plan ni tiene evidencia para ese padron, no se inventa una relacion ni se presenta como
vigente: el resumen indica cuantos de los seleccionados estan realmente relacionados.

«Todos los componentes de planes preventivos» selecciona automáticamente los pares
componente/sistema incluidos en al menos un plan de la publicación de Ficha. Abarca
todos los sistemas y familias, sin depender de la búsqueda o de la primera página
del selector, y no está limitado a los 20 componentes de la selección manual.
Al desmarcar vuelve a la selección manual anterior. La opción se conserva al
recargar. Familia, estado operativo y situación siguen filtrando el ranking.
La selección utiliza la misma publicación que el resultado; no consulta planes
editables posteriores ni modifica configuraciones o mantenimientos.

El orden recomendado es determinista:

1. mayor cantidad de componentes seleccionados Vencidos;
2. mayor exceso porcentual sobre la frecuencia aplicable;
3. mayor exceso en kilometros;
4. padron.

Tambien se puede ordenar por porcentaje, exceso en km o padron. El porcentaje permite
comparar intervalos de distinta longitud; los km permanecen visibles para explicar la
magnitud real. Cada padron se despliega para mostrar estado, recorrido/frecuencia y exceso
de cada componente relacionado, y permite abrir la evidencia existente.

`build_critical_component_comparison` vive en `allin_core` y consume exclusivamente los
snapshots `vehicle-sheet-v1` publicados. La API filtra familia y estado operativo y pagina el
resultado ya ordenado; React no calcula un puntaje. Este corte no agrega pesos de
criticidad, listas guardadas ni programacion de reparaciones. Tampoco incorpora la vida
historica alternativa del perfil legacy: usa la frecuencia familiar ya publicada por
`component-progress-v3`.

## Presentacion por sistemas

La presentación modular aprobada el 2026-10-02 evoluciona la agrupación de DEC-035. Un resumen
compacto reúne ilustración del bus, identidad, kilometraje, próximo MP y cantidades. Cada
`Sistema` publicado aparece como un módulo con icono y conteos. Abrirlo muestra sus componentes
y **Todos los sistemas** vuelve al resumen. El sistema abierto se conserva en `focusedSystem`
en la URL y se reconstruye al recargar.

Debajo de los módulos, **Por atender en toda la ficha** reúne Vencido, Proximo y Revisar.
Con búsqueda o filtros activos se muestran todos los componentes coincidentes, incluidos
Vigente, Sin registro y Sin referencia. Cada fila abre el diálogo de evidencia existente.

Esta agrupacion pertenece solo a React: no reclasifica componentes, no altera las reglas
de atencion y no requiere una nueva columna ni recalculo.

## Seleccion de componentes

`allin_core.vehicle_sheet` incluye un componente cuando cumple por lo menos una de estas
condiciones:

1. pertenece a un cambio activo del plan de la familia del vehiculo; o
2. existe un movimiento ERP o una confirmacion valida de la app para ese componente y
   padron; o
3. esta configurado como control independiente fuera del plan y es compatible con la familia.

No se asignan al vehiculo todos los componentes del catalogo global. Un control independiente
compatible sin movimiento aparece como Sin registro. Si existe evidencia con un codigo marcado
como incompatible, aparece como Revisar. La seleccion usa la clasificacion efectiva publicada,
incluidos los ajustes operativos de Componentes.

## Estados del componente

- **Vencido**: el recorrido calculable alcanzo o supero la frecuencia aplicable.
- **Proximo**: esta dentro del umbral final del intervalo. El umbral procede del parametro
  `UMBRAL_PROXIMO_PCT`; ante un valor invalido se usa 10 %.
- **Vigente**: tiene evidencia y referencia valida, y aun no esta proximo.
- **Sin registro**: no existe una evidencia utilizable del ultimo cambio.
- **Sin referencia**: existe evidencia, pero falta una frecuencia valida.
- **Revisar**: la evidencia o correspondencia no permite un calculo confiable.
- **Inoperativo**: el vehiculo no esta operativo; no se presenta una vigencia engañosa.

Estos estados son del componente dentro de la Ficha. No sustituyen ni cambian los seis
filtros del estado preventivo del vehiculo.

## Calculo y publicacion

El worker construye `vehicle-sheet-v3` con la misma evidencia conservadora y la misma frecuencia
familiar de `component-progress-v3` para piezas del plan. La condicion ERP compartida sigue
DEC-058: `.R/.U` Reparado, otros codigos presentes Nuevo y prevalencia de Reparado en
eventos multicodigo. La condicion no elimina la advertencia de codigo instalado ambiguo.
Para controles independientes aplica
la frecuencia base o la excepcion exacta habilitada por codigo/familia. El documento tipado se guarda en
`derived_preventive_status.vehicle_component_sheet` y se publica atomica e inmutablemente
con el resultado preventivo. FastAPI solo consulta el snapshot; React solo lo presenta.

Endpoints de solo lectura:

- `GET /ficha/padrones`
- `GET /ficha/padrones/{padron}`
- `GET /ficha/componentes`
- `GET /ficha/componentes/detalle`

La columna se incorpora mediante la migracion `0008_ficha_vehiculo`.

## Limites y paridad pendiente

Esta version no declara equivalencia total con el perfil legacy Ficha. Aun faltan extraer
y validar, antes de incorporarlos:

- vida historica como referencia alternativa;
- variantes por condicion Nuevo/Reparado;
- estimacion de dias y fecha futura por kilometraje;
- criterios de overhaul;
- verificacion fisica y confirmacion de la pieza instalada;
- cumplimiento y engrase;
- decisiones sobre campos editables propios de Ficha.

Una salida ERP se muestra como evidencia del movimiento, no como comprobacion fisica de
instalacion. Los porcentajes expresan recorrido contra una frecuencia, no desgaste real.

## Pruebas

- `tests/core/test_vehicle_sheet.py`: seleccion, estados y umbral.
- `tests/core/test_component_fleet_sheet.py`: identidad, resumen y orden por padron.
- `tests/api/test_preventivos.py`: identidad y snapshot publicado.
- `apps/web/tests/ficha.spec.ts`: navegacion por fila, detalle, filtros, ausencia de
  escrituras, agrupacion/despliegue por sistemas, consulta por componente y vista movil.
- `npm run smoke:ficha`: datos reales en escritorio y movil, bloqueando toda escritura.

## Representaciones de consulta (DEC-068)

Las publicaciones nuevas preparan filas por componente/padrón, metadatos y resúmenes
indexados en `published_query_data`. La API filtra, ordena y pagina esas filas; no necesita
materializar todas las fichas JSON para abrir la lista. La comparación recupera únicamente
los componentes seleccionados y conserva estados/prioridades calculados en el núcleo.
El detalle individual conserva su evidencia y publicación. Una representación incompleta
no se activa: los cálculos anteriores mantienen el adaptador compatible.

Los ítems de ejecución de los mantenimientos se recuperan en una consulta para el conjunto
de registros y se agrupan en memoria, evitando una consulta adicional por registro.


## Intervenciones y campañas (DEC-073)

`/app/ficha/intervenciones` permite crear/editar campañas y registrar intervenciones
externas por padrón, fecha y km. El detalle de cualquier componente de Ficha ofrece
«Registrar reparación o reemplazo» con su padrón y componente seleccionados.
Nuevo renueva el 100 % de la frecuencia aplicable; reparación usa el 50 % de la
frecuencia de nuevo, editable. Permite observaciones y código opcional. Sin frecuencia
válida, se exige indicar vida en km. Anular conserva historia y requiere versión/motivo.

La ejecución admite varios componentes y padrones con fechas/km propios. Conserva lo
realizado aunque se edite la plantilla. No genera Salidas ERP ni cantidades de consumo.
El worker captura estas operaciones y publica todos los vencimientos juntos, conservando
el resultado anterior durante el cálculo. La vida cuenta desde el kilometraje intervenido;
una salida/cambio posterior vuelve a ser referencia. Reemplazo externo cierra el uso del
código previo; reparación no fabrica un cambio de código. Los porcentajes de recorrido
muestran también km recorridos.


El editor de intervenciones muestra los km automáticos para nuevo y reparación mediante
`GET /ficha/intervenciones/frecuencias`, usando el mismo resolutor que el guardado.
Con varios padrones muestra valores individuales si difieren. «Personalizar km» abre
un campo numérico obligatorio, y «Usar automática» elimina el ajuste. En campañas se
puede seleccionar un padrón de referencia para previsualizar sin registrar ejecución.
Los componentes con sistema por definir también consultan la frecuencia. Cuando no
existe una frecuencia aplicable, el editor muestra «Sin frecuencia configurada» y
permite personalizar los km; no presenta un porcentaje como si fuera una vida calculada.

Cada trabajo permite indicar Cantidad (entero positivo, 1 por defecto), por ejemplo
6 bujías. La plantilla propone esa cantidad para cada padrón y la ejecución puede
ajustarla sin modificar la campaña. El historial muestra la cantidad realizada.
Se conserva como dato de intervención: no multiplica la vida asignada ni genera
salidas o consumo ERP. Los registros y plantillas anteriores usan cantidad 1.

Al registrar una intervención o ejecutar una campaña, el kilometraje se completa
por padrón y fecha desde Kilometraje importado (acumulado de recorridos hasta esa
fecha). Se muestra la fecha de la última lectura usada; no se extrapolan días sin
datos ni se usa una lectura posterior. Si no hay lectura válida queda vacío.
El campo permite editarlo y «Usar km importados» restaura el valor automático.
Cambiar padrón o fecha consulta de nuevo; una respuesta tardía no sustituye un
valor que el usuario ya haya escrito.
