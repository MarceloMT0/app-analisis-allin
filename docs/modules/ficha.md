# Ficha del vehiculo

## Consumo de líquidos

`/app/ficha/consumo-liquidos` ordena los buses por galones retirados en sus últimos
15.000 km, hasta la fecha de corte elegida. No utiliza un periodo por días ni
extrapola ventanas incompletas. Familia y flota muestran el promedio aritmético de
otros buses comparables. Familia requiere 4 buses comparables en total, incluido
el padrón consultado cuando es comparable. El promedio de ese padrón usa solo
a los otros buses. Flota aplica su muestra mínima configurada. Los ceros con
ventana válida cuentan y filtrar familias o paginar conserva las referencias.

El ranking y «Por revisar» muestran padrones con algún recorrido diario
positivo válido desde el primer día del mes anterior hasta el corte elegido.
Los puestos y conteos se obtienen de esos padrones antes de paginar. Los
promedios siguen comparando ventanas válidas de la publicación.

En el ranking, **Orden → Menor consumo** muestra primero los padrones con
menor volumen, incluidos los ceros válidos. Conserva las referencias y aplica
el orden a todos los resultados antes de paginar.

El control general de Líquidos se guarda por componente y se aplica a las familias
actuales y futuras. Consumo evalúa a todos los padrones de las familias cubiertas
por ese control. Suma las salidas netas clasificadas del líquido, incluidos los
rellenos. Un padrón con la ventana válida y sin salidas atribuibles tiene consumo
cero. El mínimo del Maestro se reserva al reconocimiento de un cambio.
Ver [Control de salidas](components.md).

Los datos diarios se recorren hacia atrás hasta cubrir 15.000 km. Cada salida se
ubica al kilometraje de cierre de su día (la misma granularidad de la fuente ERP).
Se incluyen salidas cuyo cierre está estrictamente dentro de los últimos 15.000 km;
una salida sobre el borde exacto queda fuera. No se prorratea una OT. Los kilómetros
mostrados para ventanas completas son 15.000, aunque el día límite aporte recorrido
anterior al borde. Un día sin registro aporta 0 km al cálculo. Los km inválidos,
las cantidades inciertas, las unidades no convertibles y el historial inferior
a 15.000 km producen Por revisar, sin tasa ni posición. Ver [DEC-092](../decisions/092-liquid-missing-km.md).

Abrir un padrón muestra 3, 6 (inicial) o 12 cierres mensuales: para cada cierre
se evalúan los últimos 15.000 km del bus y los de los pares en ese corte. No es
la suma de salidas de ese mes. El detalle conserva comienzo/fin de cada ventana,
promedios, evidencia ERP, OT, código, descripción y fila original.

Si el padrón no tiene recorrido registrado en un mes cubierto, el gráfico y
la tabla muestran 0 con «Sin recorrido en el mes». El punto queda separado
de la línea de consumo. «Ver salidas del mes» consulta el calendario de ese
mes y muestra cualquier movimiento real registrado allí. Una lectura inválida
conserva la revisión. El resumen de 15.000 km y las referencias de familia y
flota siguen basados en sus ventanas completas.

### Salidas recientes

La pestaña de Flota abre con un ranking por galones netos, de mayor a menor, en
los últimos 14 días de calendario. Permite cambiar a 7 días y buscar por padrón
con el comodín `*`. La búsqueda conserva el puesto y se aplica antes de paginar.
Los ceros válidos tienen puesto y las cantidades por revisar aparecen al final.
Al abrir un padrón se compara su evolución con su familia y la flota. Al volver
al ranking se conserva la búsqueda. El período termina en el último día de
cobertura conjunta de Salidas y Kilometraje de la publicación fijada. Si la
cobertura es menor, se muestran las fechas efectivamente disponibles.

La gráfica y el acumulado muestran galones netos de cada bus. Las referencias
promedian los mismos días o acumulados de otros buses del ámbito publicado del
líquido. Un bus sin salidas aporta cero. Las cantidades no convertibles o
inciertas quedan por revisar y excluyen al bus del promedio de ese día y del
acumulado. Se conservan el mínimo de cuatro buses comparables en la familia y
el mínimo configurado de otros buses para flota. El kilometraje del padrón se
muestra como contexto, con cero cuando falta el registro y «Por revisar» si es
inválido. Seleccionar un día permite consultar sus órdenes y movimientos ERP.

### Unidades y evidencia

La vista usa GLN: litros y abreviaturas explícitas se dividen entre 3,785411784
(galón US). Conserva cantidad/unidad original; no infiere volumen de UN ni de
descripciones de envases. Para una salida con la unidad vacía se usa la unidad
más frecuente del componente y sistema en el lote publicado, agrupando las
abreviaturas de galones y litros. El detalle muestra «Unidad asumida» y conserva
la unidad ERP vacía. Si hay empate, faltan observaciones válidas o la cantidad
neta quedó incierta por una anulación, la salida queda por revisar.
Incluye cambios, rellenos y la última salida abierta;
las confirmaciones MP no son consumo. Las nuevas publicaciones de Alertas de
consumo usan la misma ventana. Las frecuencias y Vida histórica/Salidas repetidas
mantienen sus criterios de cálculo.

La fase `liquid_consumption` publica hechos diarios y evidencia tipados (0034)
en la transacción preventiva. El lector reutiliza esos hechos, sin migración ni
recálculo de las fuentes, con `conversion_version=liquid-volume-us-gallon-v1` y
`window_version=liquid-last-15000-km-mean-v3`. El núcleo resuelve límites,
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

La consulta reorganizada vive en `/app/flota/consumo-liquidos`, con tarjetas por
bus, búsqueda de padrón/familia con `*`, filtros exactos y vistas Ranking/Por revisar.
Conserva el cálculo y el detalle compartido con la distribución anterior de Ficha.
`liquidCalculation` fija la publicación también tras recargar. El histórico mensual
y las salidas solo se consultan al abrirlos; cada mes abre su propia ventana, con
descripción ERP principal y código secundario. Página, bus, meses y evidencia
abierta se conservan en URL; el cierre devuelve el foco a la tarjeta incluso tras
recargar. Ver [entrega de líquidos](../reviews/fleet-liquids-2026-11-05.md).

El gráfico compartido permite consultar los valores de cada mes con cursor, toque
o flechas, incluyendo referencias, corte parcial y ventana del bus. La interacción
usa los datos ya recibidos y no realiza nuevas lecturas ni cambia las estadísticas.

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

### Comparar críticos en Flota

`/app/flota/estado-piezas/criticos` reorganiza la comparación existente, sin cambiar
el ranking ni las relaciones publicadas. Selección manual de hasta 20 pares de
componente/sistema, catálogo paginado con `*`, opción secundaria de todos los
componentes de planes, familias/estados operativos múltiples, situaciones Vencido,
Próximo y Revisar y los cuatro órdenes actuales. Un bus entra si al menos uno de
los componentes elegidos coincide con las situaciones; el desglose conserva todos
sus componentes seleccionados relacionados, también los vigentes. No se inventan
relaciones faltantes. «Mayor desfase» es el exceso porcentual sobre la referencia;
«Vida consumida» del componente conserva el porcentaje publicado completo.

La publicación se fija en `criticalCalculation` y cambia mediante una acción
explícita. Selector, selección, filtros, orden, páginas, buses expandidos y evidencia
se reconstruyen desde la URL. Los enlaces a la ficha canónica y a Catálogo conservan
`partsReturn`. La evidencia reutiliza el detalle de Estado de piezas, incluidas las
descripciones del lote y últimas cinco salidas. La ruta anterior de Ficha permanece
disponible. Vida histórica y líquidos siguen pendientes de reorganización.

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

El worker construye `vehicle-sheet-v5-explicit-tracking` con la evidencia conservadora de
`component-progress-v7-tracking`. `Activo en Ficha` se evalúa por componente y sistema
exactos: una declaración afirmativa incluye las referencias clasificadas del mismo
componente, aunque una fila particular diga No o el código esté fuera de uso.
Todas las declaraciones negativas excluyen ese componente de Ficha. La selección
del último cambio conserva conciliación, mínimos y tratamiento de ambigüedades;
ver [DEC-089](../decisions/089-component-tracking-and-output-history.md).
Desde `vehicle-sheet-v5-explicit-tracking`, la elección de «Controlar en Ficha» en
Catálogo → Componentes → Configuración tiene prioridad sobre esa herencia.
Su valor se congela en la misma ejecución y afecta solo la hoja de seguimiento,
conservando los ámbitos base de los productos históricos y de demanda.
La condicion ERP compartida sigue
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

La navegación nueva organiza los trabajos actuales en `/app/mantenimiento/trabajos`:
filtros en servidor, páginas de 25, detalle bajo demanda y formulario compartido.
Desde el historial del bus se abre ese mismo trabajo. `vehicleReturn` conserva el
regreso al bus y `workReturn` conserva la consulta de Trabajos al abrir Flota.
Campañas usa lista paginada y detalle propio bajo `/app/mantenimiento/campanas`.
Definición muestra la plantilla actual; Buses consulta solo padrones con registros
de esa campaña; Historial conserva registros vigentes/anulados y el nombre guardado.
La cobertura compara componente/sistema/condición exactos y toma el último registro
activo por fecha, actualización e identidad. No afirma cumplimiento de cantidades,
instalación ni asigna automáticamente participantes. Si cambia la plantilla, la
comparación usa su definición actual y no reescribe la historia. Lista, buses e
historial paginan 25 en servidor; las secciones y desgloses se cargan bajo demanda.
`campaignReturn` conserva regreso desde Trabajos/Flota. El editor y la ejecución
siguen siendo los compartidos. El acceso clásico conjunto se adapta a Trabajos;
no monta otra interfaz (DEC-083). Ver
[Trabajos](../reviews/maintenance-work-2026-11-10.md) y
[Campañas](../reviews/maintenance-campaigns-2026-11-10.md).

La creación y edición de campañas conserva la distribución de campaña y trabajos
en dos columnas, apiladas en móvil. Registrar en una campaña existente abre una
vista corta con padrón, fecha de hoy y kilometraje editable. Aplica los trabajos de
la plantilla y permite añadir padrones. «Ajustar trabajos» abre el editor completo
para cambiar los datos de esa ejecución. Padrón, componente y producto tienen búsqueda con `*`,
selección exacta, flechas/Enter y Escape local. El producto se elige por descripción,
con el código debajo; solo se ofrecen productos activos del componente/sistema.
El servidor vuelve a comprobar la actividad al guardar o ejecutar una campaña.
Una plantilla con producto retirado conserva su identidad y pide corregirla o dejarla
sin identificar. Producto instalado y observaciones están visibles en el formulario
completo. El asterisco rojo indica los campos obligatorios.
Los km automáticos se editan mediante «Editar» y permiten «Usar km importados».

El detalle de un componente en la ficha canónica de Vehículos ofrece «Registrar
trabajo». Abre ese mismo formulario sobre la evidencia, con padrón y el par exacto
componente/sistema seleccionados, incluido sistema vacío. El producto instalado queda
sin elegir; se consulta la frecuencia vigente y los km por fecha con los lectores
actuales. Cerrar/cancelar devuelve al detalle y conserva publicación y filtros.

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


## Flota → Ficha del bus (DEC-080)

`/app/flota/vehiculos/{padron}` tiene Resumen, Historial y Datos técnicos. El selector
abre un padrón exacto y la lista conserva su lector y sus filtros. Resumen muestra
una franja con imagen del bus, padrón/placa/familia, marca/año/combustible y estados
operativo y preventivo. Sus cinco indicadores son kilometraje/lectura, próximo
mantenimiento/km restantes, componentes relacionados, por atender y fecha de corte
publicada («Datos al»), sin inferir fecha o kilometraje cuando faltan. Recupera las tarjetas
de sistemas de la vista anterior, reutilizadas como presentación compartida. Cada
tarjeta muestra cantidades y estados publicados; abrirla muestra todos los
componentes de ese sistema y «Todos los sistemas» vuelve al resumen. Debajo de las
tarjetas, «Por atender en toda la ficha» reúne vencidos, próximos y por revisar;
búsqueda/filtros activos o Mostrar todos incluyen todos los resultados coincidentes.
Permite buscar por
componente, descripción o código con DEC-075, filtrar sistema/estado y paginar 25
componentes de la ficha ya publicada. La fila se identifica por el componente
controlado, sin placa, código ni descripción de producto. Cualquier columna abre la
evidencia compartida, donde se conserva la descripción completa del código. La
búsqueda por descripción sigue disponible aunque el texto no se repita en la lista.

`vehicleCalculation` fija el origen de Resumen y Salidas ERP. Otra publicación ofrece
una actualización explícita. `vehicleSection=summary|history|technical` conserva la
sección; el valor anterior `components` equivale a Resumen en esta distribución.
`busQuery`, `busSystem`, `busState`, `busAll`, `busFocusedSystem` y `busOffset` conservan la consulta del
resumen; `busPiece`/`busPieceSystem` identifican su evidencia, incluido sistema vacío.
El mapa de descripciones se obtiene en una lectura conjunta, sin consultas por código.

Historial separa Salidas ERP publicadas (`busHistory=outputs`) de Reparaciones y
cambios actuales (`busHistory=interventions`). Las salidas usan el origen de Análisis
de la publicación visible, con búsqueda DEC-075 y páginas de 25 antes de descargar.
Los trabajos reutilizan `/ficha/intervenciones` filtrado por padrón e incluyen anulados,
cantidad, vida, campaña y observación. `busHistoryQuery`, `busHistoryOffset` y
`busWorkOffset` conservan búsquedas y páginas independientes. `busOutput` o `busWork`
conservan la evidencia abierta tras recargar. El mantenimiento se consulta en su
lector existente y los trabajos se gestionan en su espacio canónico, sin formularios
alternativos ni asignar un MP al centro de la ficha.

Datos técnicos reutiliza el editor actual: motivo, versión, restauración y conflictos
se conservan. Un panel visitado permanece montado entre secciones y ante un error de
actualización; salir del bus protege una corrección en curso. El selector de padrón
no cuenta como borrador. La nueva ficha no incluye la administración global de los
catálogos técnicos. Sus datos y las intervenciones son actuales, con procedencia
propia, y no se confunden con la publicación congelada de componentes.

`vehicleReturn` conserva el contexto completo al abrir Catálogo, trabajos o
mantenimiento. Solo se acepta una ruta interna de ficha canónica y no se guarda
como filtro del menú. El retorno de Estado de piezas usa su `partsReturn` vigente.
La ficha anterior conserva su distribución y operaciones; no cambia el cálculo ni
el esquema. Ver [entrega y límites](../reviews/fleet-vehicle-2026-11-05.md).

## Flota → Estado de piezas (DEC-079)

Debajo del último registro se consultan, bajo demanda al abrir el detalle, las cinco
salidas ERP netas más recientes del componente/sistema para ese bus. Incluye otros
códigos y salidas que no necesariamente califican como cambio; conserva la
clasificación del producto `analysis` asociado a la misma publicación preventiva.
No se restringe por el código consultado ni se usa la última publicación global.
Cada entrada muestra descripción, fecha, OT y cantidad/unidad, ordenada de más
reciente a más antigua. También aparece en el detalle de uso exacto de un código.
Una lista vacía se omite; carga y error/reintento tienen estados propios. Los
movimientos son de consulta y no alteran el último cambio, su evidencia o el recorrido.

Las filas de buses abren su detalle al pulsar cualquiera de sus columnas, sin
una acción aparte «Ver evidencia». El padrón es también el control de teclado:
Enter/Espacio abren, Escape cierra y devuelve el foco al mismo padrón. La tabla
conserva su semántica y paginación. Las cinco columnas agrupan bus/familia/estado,
producto/último cambio, recorrido/frecuencia, porcentaje y restante/exceso. La placa
y los códigos ERP se omiten en las filas; siguen disponibles en sus detalles y
buscadores. Cada producto del evento se identifica por su descripción, con fecha/OT
secundarias; si el producto consultado es otro, su descripción se muestra junto al
uso histórico. El exceso se presenta como magnitud positiva en rojo, etiquetada
«de exceso», y el saldo no negativo como «restantes», sin cambiar el valor publicado.
La vida conserva su porcentaje sin barra saturada. La ficha canónica del
bus se abre desde el detalle y conserva el regreso a esa fila y sus filtros.

Desde el 2026-11-05 la evidencia del componente sigue el mockup aprobado: exceso o
km restantes destacados, recorrido/frecuencia secundarios y último registro con
descripción del producto antes del código. Usa `code_descriptions` de la respuesta
existente; muestra todos los códigos del evento y explicita descripciones ausentes,
sin inferirlas del nombre del componente. El detalle de uso exacto también identifica
por descripción al código consultado y al producto de reemplazo. La ausencia de
frecuencia/recorrido/evidencia no se transforma en cero. El apartado vacío de salidas
bajo mínimo se omite; con contenido se conserva plegable, incluyendo su paginación
y errores. Las intervenciones manuales mantienen su nombre y los avisos/observaciones
publicados se conservan. Este cambio de presentación no modifica la consulta anterior,
sus operaciones ni los contratos de cálculo o persistencia.

La distribución nueva usa `/app/flota/estado-piezas` y
`/app/flota/estado-piezas/detalle?entity_component=...&entity_system=...`.
Reúne búsqueda de componente o código, lista de buses, estado, último registro/OT,
recorrido, referencia, porcentaje publicado y kilómetros restantes. El sistema vacío
es una identidad válida. Las ausencias se muestran explícitamente y no se calculan
porcentajes en React. El uso/reemplazo exacto de un código aparece separado del
estado del componente. Sus estados y el criterio de por atender proceden del lector.

La lista de componentes usa tarjetas horizontales: icono, nombre/sistema,
padrones, por atender, frecuencia publicada (o rango/ausencia) y estados coloreados.
Toda la tarjeta abre su detalle; las identidades y los códigos coincidentes de
la búsqueda se conservan. En móvil se redistribuyen los campos, manteniendo los
conteos y estados visibles. La lista es semánticamente una lista, y el detalle de
buses conserva su tabla y evidencia existentes.

La lista y los buses paginan 25 registros. Filtros exactos, búsqueda con `*`, selección,
publicación y páginas se conservan en URL. El lector sirve solo la página solicitada;
no se simula búsqueda filtrando una descarga completa en el cliente. Si una URL pide
una página fuera del rango, permite volver directamente a la primera.

La publicación inicial se fija en `partsCalculation`; filtros y evidencia siguen
ese origen hasta Actualizar datos. La cabecera omite la franja de fecha publicada
y la nota genérica de solo lectura, por preferencia del usuario. Otro
resultado ofrece Actualizar resultados sin mezclarlo con los datos visibles.

La evidencia reutiliza `ComponentEvidence.tsx`, compartido con Ficha, en modo de
consulta. Desde ella se abre el bus, sus Salidas o la frecuencia del componente.
`partsReturn` conserva el recorrido completo tras recargar y solo admite rutas
internas de Estado de piezas. La ficha del bus y el editor del componente son los
existentes; su publicación y autoridad propias permanecen visibles. Volver a la lista
restaura búsqueda, sistema y página; los filtros de buses se mantienen aparte.

El índice publicado contiene los componentes presentes en las fichas publicadas;
no equivale al catálogo completo de códigos de inventario. La administración del
catálogo y los lectores de críticos/históricos/líquidos conservan sus recorridos.
La distribución anterior permanece disponible. Ver el informe de entrega para límites
y comprobaciones; no se escriben datos ni se encolan cálculos al consultar esta vista.
