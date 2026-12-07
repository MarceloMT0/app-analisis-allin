# DEC-068: consultas preparadas y productos inmutables reutilizables

Fecha: 2026-10-22. Estado: implementada y verificada el 2026-10-23.
Actualización de la memoria de rendimiento con 309 buses el 2026-11-19.

## Fundamento de las decisiones

El objetivo es reducir el trabajo que se repite al consultar, importar o recalcular,
con equivalencia de resultados y trazabilidad hasta sus fuentes. La unidad de
reutilización se elige por el alcance real del cambio, la procedencia que necesita
el lector y el costo de comprobar y recuperar lo existente. La
[implementación vigente](#decisión), las [comprobaciones de regresión](#conservación-en-cambios-futuros)
y las [mediciones comparables](#referencia-de-la-copia-80025434-con-309-buses) están más abajo.

### Preparar para consultas frecuentes y cargar detalle cuando se usa

Catálogo ERP, Ficha y agregados de Análisis se consultan muchas veces entre
publicaciones. Prepararlos en el worker amortiza el cálculo y permite responder
desde la publicación que abrió el usuario. Componentes, Proyección y Stock tienen
detalle que depende de la acción o el filtro, por lo que se carga al abrirlo o por
páginas. El sondeo solo necesita conocer qué publicación está disponible. En la
[medición de interfaz](../reviews/performance-optimization-2026-10-22.md), paginar
y separar el detalle redujo los datos iniciales de Proyección de 4,43 MB a 16,47 kB.
Al añadir una vista, usar su frecuencia de consulta y medir bytes, trabajo del
servidor y primera apertura para decidir qué conviene preparar. Una caché de
consulta debe distinguir la publicación y los filtros que cambian su respuesta.

### Fijar la entrada del trabajo y publicar el conjunto de forma atómica

Las operaciones se pueden confirmar mientras el worker calcula. Una instantánea
consistente y un corte fijado permiten reproducir qué se consideró. Agrupar
solicitudes pendientes equivalentes evita cálculos repetidos sin perder sus
disparadores de auditoría. Cambiar las entradas de un trabajo activo haría que
sus fases vieran estados distintos. El marcador final y la transacción hacen
visible el resultado completo y preservan la última publicación válida si falla
una fase. Un producto nuevo debe definir en qué momento se fijan sus entradas,
qué solicitudes se pueden agrupar y cómo se recupera una escritura interrumpida.

### Firmar las dependencias efectivas antes de cargar datos

La huella global responde con qué código se hizo el cálculo. Una firma por fase
responde si cambiarían esa salida, su orden o la evidencia que la respalda.
Usar una huella global para ambas preguntas invalidaba productos ajenos al
cambio. Por ejemplo, la unidad asumida de un líquido afecta su consumo y la
evidencia de Alertas, mientras que un aviso de Proyección puede variar sin cambiar
las cantidades, fechas ni otros datos que usa Demanda. En sentido inverso, omitir
la versión del formato, una regla compartida o una referencia de origen puede
servir un resultado obsoleto. Una dependencia nueva entra en la firma de los
productos que la consumen, con pruebas de cambios relevantes y ajenos.

La comprobación solo ahorra trabajo cuando antecede a la lectura costosa. Las
huellas y conteos preparados permiten decidir antes de traer Salidas, KM o un
artefacto grande. Cuando hacen falta las filas, una lectura ordenada de KM pasó
de 309 consultas a una en la muestra. Generar una firma más fina también tiene
costo. Conviene medir el tiempo de preparar huellas y recuperar datos conservados
junto con el trabajo que evitan.
Las huellas por fila comparten un codificador JSON configurado una vez. Con una
fecha de calendario, una distancia finita y un número de fila entero, la huella
de KM emite directamente los mismos bytes JSON canónicos. Conservar esos
bytes preserva las firmas de contenido, incluidas las secuencias de lecturas
repetidas y su procedencia.

### Separar hechos, reglas operativas y formatos de Eventos y Análisis

- **Eventos y KM.** Una lectura de KM agregada después de la última evidencia
  puede cambiar la serie publicada sin alterar los eventos de ERP ya reconocidos.
  Guardar ambos por padrón permite actualizar la serie sola. Un KM antiguo,
  una orden corregida o un corte que cambie la evidencia sí pueden invalidar el
  bloque. Sede forma parte de la procedencia de Análisis. Eventos puede conservarse
  si solo varía Sede, mientras se reconstruyen las asociaciones que la consultan.
- **Mínimos, seguimiento y frecuencias.** El mínimo decide qué salidas cuentan
  para reconocer un cambio, y Activo en Ficha decide qué se sigue en esa vista.
  La conciliación neta y las frecuencias efectivas tienen dependencias propias.
  Una corrección en una salida puede alterar la anulación de otra fecha o la
  expansión de un kit, por lo que se vuelve a conciliar la OT completa en su
  ámbito. El ajuste de mínimos referencia el contexto base y guarda la diferencia
  porque volver a guardar todo el contexto repetía la evidencia y el KM. La
  restauración debe respetar el orden y las filas repetidas.
- **Análisis neto.** La misma base conciliada sirve para publicar y para aplicar
  las frecuencias efectivas. Serializarla otra vez tras ese enriquecimiento
  duplicaba trabajo. Una publicación puede registrar el origen y recuperar
  la base cuando se necesita en memoria. Separar los movimientos por padrón
  evita decodificar y reescribir la lista completa en un recálculo parcial.
  El manifiesto conserva el orden global. Una regla que combine varios padrones
  debe declarar ese alcance antes de reutilizar bloques individuales.
- **Codificación y guardado.** El perfil separó CPU de codificación y compresión,
  traslado y escritura. Para la evidencia de Eventos, los mapas de texto nativos
  redujeron el costo dominante y las etiquetas conservaron los tipos necesarios,
  como fechas y claves compuestas. La lectura del formato anterior permite
  reutilizar bloques ya probados. En el ensayo intermedio, COPY binario a una
  tabla temporal dejó el guardado alrededor de un segundo. Las cargas ya eran
  bytes comprimidos y aún había que pasar de la tabla temporal a la definitiva.
  La inserción binaria directa conservó la transacción y la reparación por firma,
  con el menor tiempo medido en este bloque. En otra fase la vía de escritura
  se debe elegir según el volumen, la forma del dato y si PostgreSQL tiene que
  combinar o reasociar filas antes de publicarlas.

### Reutilizar en el ámbito que permite la regla de negocio

- **Vida histórica.** Una corrección intermedia puede unir dos intervalos o
  cambiar ambos extremos. Se reconstruye la cadena del padrón, componente y
  sistema exactos. Los resúmenes afectados se forman con todas sus observaciones
  vigentes, porque combinar medianas o percentiles parciales cambia el resultado.
  Las huellas de fase y cadena comparten el codificador canónico. Los campos
  escalares de los eventos ya son valores JSON y pueden pasar directamente al
  codificador de salida. Los demás tipos conservan su conversión habitual.
  Mantener los mismos bytes permite acelerar la codificación y seguir usando
  las claves y los artefactos existentes.
- **Repeticiones y Líquidos.** Cuando la regla compara familias o flota, un padrón
  conservado puede seguir siendo necesario como referencia de otros. Los índices
  de kilometraje reducen búsquedas dentro de cada ventana y los acumulados se
  comparten solo cuando coinciden sus entradas. Las ventanas de Demanda por bus
  también se comparten entre componentes que usan las mismas lecturas y límites.
  El control general de líquidos en Repeticiones convierte cada volumen una vez al
  construir la referencia de flota. Las ventanas reutilizan la cantidad convertida
  y conservan los eventos originales como evidencia. La firma incluye si el control
  convierte unidades, porque esa decisión puede cambiar los pares y sus acumulados.
- **Compatibilidad y repuesto proyectado.** Un cambio de perfil, regla o prioridad
  puede cambiar quién cumple una excepción o qué opción queda primera. Reutilizar
  una evaluación requiere mantener la identidad del perfil y las reglas congeladas.
  Reutilizar una elección también requiere los mismos candidatos y el mismo orden.
  Una necesidad efectiva distinta se propaga a Demanda o Stock según lo que cada
  producto consume.

### Referenciar resultados con origen verificable y escribir en conjunto

Una publicación puede conservar su propia identidad y leer filas de un origen
inmutable. Esto ahorra materialización cuando todos sus lectores resuelven ese
origen y las referencias de negocio siguen siendo válidas. Movimientos, intervalos
y evidencias que reciben identificadores nuevos requieren copiar o reconstruir las
asociaciones. Una identidad igual solo es suficiente si también coinciden la
procedencia, la regla de atribución y la observación publicada. Las inserciones
masivas y las operaciones por conjunto reducen los viajes a PostgreSQL y permiten
verificar y enlazar dentro de la misma transacción. Para una referencia nueva,
comprobar lista, filtros, detalle y cualquier exportación que use el producto,
además de probar una publicación anterior fijada.

### Separar la revisión de Excel del trabajo que la confirmación puede ahorrar

Leer y normalizar un libro grande cuesta tiempo. La revisión ya recorre la tabla
para validar y puede guardar sus filas tipadas junto con las huellas. La
confirmación verifica contenido, lector y lote base para preservar lo que el
usuario revisó. Si el preparado falla, el Excel de huella verificada sigue siendo
la fuente para repetir la lectura. Dos archivos con la misma fecha máxima pueden
contener una corrección antigua, un traslado de padrón o dos filas idénticas.
Por eso las huellas de origen conservan identidad, orden y multiplicidad y
permiten comparar ámbitos de negocio. Una fuente sin cambios puede copiarse con
procedencia del nuevo lote. Las fases posteriores eligen qué recalcular con sus
propias dependencias. Al acelerar una confirmación, medir verificación, lectura o
decodificación, normalización y escritura por separado permite localizar el
costo que queda.

### Distinguir la identidad de Stock de su cobertura efectiva

Una publicación preventiva nueva puede tener las mismas necesidades, posiciones,
alternativas y reglas de cobertura. La firma permite recuperar esa cobertura con
los metadatos de la pareja solicitada. Si cambia el corte, la captura, el alcance,
una necesidad o la compatibilidad efectiva, se comprueba la nueva combinación.
En un cálculo de cobertura nuevo, la demanda y las revisiones globales se pueden
compartir por horizonte porque cada alcance aporta sus propias posiciones e
incidencias. Cualquier regla nueva que haga variar la demanda por sede obliga
a revisar qué parte se puede compartir y qué entradas debe incluir la firma.

### Criterio para cambiar una decisión

Registrar qué costo se quiere reducir, el alcance mínimo que mantiene la
equivalencia, las alternativas consideradas y qué observación justificaría
cambiar de enfoque. Contrastar la ruta propuesta con el cálculo completo o la
publicación de referencia, según el cambio. Medir con las mismas entradas y una
base preparada comparable, incluyendo lectura, escritura y memoria cuando puedan
desplazar el costo. Una mejora aislada es evidencia de ese tramo. Para atribuir
una mejora a toda la importación o al recálculo diario hace falta observar el
flujo completo. Usar las [comprobaciones de regresión](#conservación-en-cambios-futuros)
para elegir los casos que corresponden a la decisión.

## Decisión

Se mantiene una aplicación React/FastAPI/PostgreSQL con worker separado. El rendimiento
se mejora preparando representaciones de consulta, cargando detalle bajo demanda y
reutilizando productos con entradas verificables. La auditoría de referencia es
`docs/reviews/performance-audit-2026-10-22.md`.

- El worker prepara código/descripciones ERP por lote. La API conserva un adaptador
  de lectura para publicaciones aún no preparadas, sin escribir durante una consulta.
- Las revisiones de operaciones son transaccionales y específicas por dominio; el
  catálogo deja de depender del conteo global de auditoría.
- La bandeja y la configuración de Componentes se consultan por separado. Las propuestas
  de aceite se consultan al abrirlas y conservan revisión humana.
- Proyección separa resumen, demanda, vehículos y repuestos paginados. Todas las páginas
  de una vista utilizan un `calculation_id` explícito; una publicación nueva no reemplaza
  solo una parte de la vista abierta.
- Ficha publica representaciones por componente y padrón. Análisis reutiliza metadatos
  publicados y respuestas de agregaciones por publicación y filtros, con caché acotada.
- Cada cálculo preventivo captura operaciones consistentes con REPEATABLE READ y conserva
  una instantánea. Los artefactos usan JSON tipado con un decodificador cerrado y gzip;
  no se utiliza pickle ni se ejecutan nombres de clases recibidos de las fuentes.
  El corte toma el mayor de los relojes del worker y PostgreSQL dentro de esa
  instantánea. Así considera las ediciones confirmadas antes de iniciar el cálculo.
- Las firmas incluyen el contenido de las fuentes, las reglas y las dependencias de cada fase.
  Los productos con referencias propias del lote se materializan con la procedencia de ese lote.
  Vida histórica, Repeticiones, Proyección y Demanda pueden conservar su origen entre lotes
  si coinciden sus entradas efectivas. Las consultas exponen el identificador solicitado.
- Las firmas de fase v2 separan la huella global de auditoría del código y las entradas de cada
  producto. Un lote anterior prepara sus firmas en la siguiente publicación válida. La reutilización
  apunta al origen que contiene las filas. Análisis, Ficha, usos, mínimos, Proyección y evidencia
  de Sede resuelven sus orígenes por grupo. Cada URL conserva el cálculo solicitado.
- El worker comparte una lectura ordenada de KM por lote cuando necesita cargar las lecturas.
  Consulta la huella y los conteos de fuentes antes de cargar Salidas o KM para un lote preparado.
  La lectura agrupa por padrón, fecha y fila de origen. Conserva varias lecturas del mismo
  día y mantiene los días ausentes como faltantes.
  Eventos y Análisis comparten el índice de filas de Salidas por padrón y fecha de corte.
  Las huellas de Eventos excluyen la Sede y las de Análisis conservan esa procedencia.
  Eventos guarda un índice con referencias separadas a la evidencia y al kilometraje de cada
  padrón. El orden de la evidencia se reconstruye con tramos del índice, incluidas las
  filas repetidas. Cuando solo cambia la serie de KM, conserva el bloque de eventos y
  vuelve a guardar la serie en su formato compacto. La primera ejecución con las nuevas
  firmas prepara el índice y los bloques de referencia.
  Los bloques nuevos de evidencia usan JSON tipado compacto y gzip. PostgreSQL recibe las
  cargas comprimidas como arreglos binarios en inserciones por lotes, dentro de la
  transacción del cálculo. La lectura admite ambos formatos de evidencia en un mismo índice.
  Las firmas identifican bloques inmutables y la escritura permite reparar un bloque
  marcado por una lectura fallida.
  Cuando se aplica un mínimo operativo, el artefacto conserva una referencia al contexto
  base y registra solo las diferencias de los campos y el orden de sus filas.
  Vida histórica compara cadenas por padrón, componente y sistema. Cuando una cadena cambia,
  recompone sus intervalos y obtiene los resúmenes afectados a partir del conjunto publicado.
  Un cambio exclusivo de Sede conserva los cálculos de mantenimiento y vuelve a enlazar
  la evidencia con el origen correcto de Análisis.
- PostgreSQL copia los bloques de Análisis cuyo padrón conserva la firma de movimientos,
  procedencia y frecuencia efectiva. La publicación asigna identificadores nuevos en el
  orden del cálculo y reasocia las atribuciones de Sede. La correspondencia por ordinal
  conserva solo los identificadores durante la copia. Los movimientos nuevos y sus
  atribuciones se escriben con COPY directo en la misma transacción, con sus identificadores
  ya reservados.
  El modo completo materializa todos los movimientos desde las entradas actuales.
  El worker guarda una sola base de movimientos netos y registra la publicación de Análisis
  con un marcador. Si una fase necesita los movimientos en memoria, recupera la base y aplica
  las frecuencias efectivas.
  La base conserva un índice del orden publicado y un bloque de movimientos por padrón con
  sus atribuciones de Sede. Un recálculo parcial lee los bloques con la misma firma y guarda
  los reconstruidos. Se pueden leer los artefactos anteriores de lista completa.
- La evidencia por Sede reutiliza filas de los padrones conservados cuando coinciden su
  procedencia y los datos del intervalo o caso. La publicación reasigna los identificadores
  y restringe la búsqueda a esos padrones en ambos lados de la comparación. Las evidencias
  nuevas y sus asociaciones se cargan en lotes con COPY directo. Repeticiones conserva casos
  de padrones con las mismas entradas y políticas y combina en PostgreSQL los casos
  conservados y los recalculados
  en el orden publicado. Los componentes con política de líquidos incluyen los padrones
  que participan en la comparación de flota, aunque se conserven sus otros casos. Un
  índice por kilometraje acota la ventana y conserva el orden de las OT. Las familias con
  el mismo componente, unidad y ventana comparten los acumulados de flota.
- Vida histórica guarda un índice de firmas y estadísticas separado de los intervalos de
  cada cadena. Lee los intervalos de las cadenas coincidentes en bloque y guarda solo el
  contenido recalculado. La huella de la cadena y la posición identifican cada observación.
  El primer cálculo que usa el formato separado prepara el índice y sus cadenas. El
  registro mide por separado la lectura del índice, la de las cadenas y su codificación.
  Al publicar, PostgreSQL copia los intervalos de las cadenas conservadas desde su origen
  y carga con COPY los recalculados. Para la publicación parcial ordena las claves
  de cadena y los identificadores de origen, asigna los identificadores definitivos
  en ese orden y recupera después los valores y la evidencia de cada intervalo.
- Las frecuencias efectivas controlan el enriquecimiento de movimientos y las vistas de cada bus.
  La conciliación ERP tiene su propia firma por OT, padrón y modo de separación de unidades.
  Una corrección obliga a conciliar el grupo completo, con las anulaciones tardías,
  los kits y las filas repetidas. Compatibilidad reaprovecha evaluaciones cuando
  coinciden los perfiles y las reglas de evaluación congeladas y escribe referencias nuevas.
  Proyección y Demanda reutilizan una elección de repuesto si coinciden los candidatos,
  su orden, las reglas aplicables y el perfil efectivo del destinatario.
- PostgreSQL escribe con COPY las filas y evidencias de Demanda histórica y las cantidades,
  distancias y evidencias de Consumo de líquidos. Ambas escrituras usan la transacción del
  cálculo y conservan las identidades y los metadatos de cada publicación.
- `uv run allin-worker calculate-preventivos --full` lee de nuevo las fuentes importadas,
  registra su comprobación de integridad y ejecuta las funciones completas de negocio.
- Activo en Ficha reutiliza las fichas base y los paquetes. La ficha publicada quita
  los componentes desactivados y calcula los recién habilitados por componente y
  sistema exactos. Los ámbitos base de los demás productos se conservan.
- Cantidad mínima reutiliza el contexto de mínimos importados y vuelve a reconocer
  cambios en las órdenes de los códigos con umbral distinto. Una orden se procesa
  completa para conservar anulaciones entre fechas y la expansión de kits. Las
  salidas netas y las repeticiones tienen firmas independientes del mínimo.
  Proyección, demanda y líquidos se reutilizan cuando sus entradas efectivas coinciden.
- Vida histórica usa las entradas efectivas del cálculo para decidir si reutiliza una
  publicación. Incluye los límites de cada intervalo, sus referencias, el corte,
  las familias, los tipos de políticas, las cantidades de líquidos y el mínimo de
  observaciones. En familias con política de líquidos, el historial toma salidas
  netas incluso por debajo del mínimo y la firma usa esas mismas salidas.
  Al cambiar una entrada relevante se reconstruyen los intervalos y resúmenes.
  El origen publicado conserva la evidencia por sede asociada a sus movimientos.
- Demanda histórica comparte las lecturas válidas por bus para sus ventanas de
  12 y 24 meses. Indexa la flota por familia y las necesidades de MP por padrón,
  componente y sistema. Un índice de destinos por familia, componente y sistema
  evita volver a recorrer todas las necesidades para cada unidad. El orden de
  las unidades conserva los destinos incorporados por los eventos de las unidades
  anteriores. La pertenencia al conjunto de buses aplicables se consulta por padrón
  y las sumas de exposición conservan el orden de la flota. Los tres horizontes
  comparten las conversiones, el precio y la selección de repuesto, y cada uno
  filtra y suma sus necesidades de MP en el orden publicado para conservar la
  precisión y la procedencia. Su firma incluye las necesidades de MP en ese orden
  (padrón, familia, componente y sistema, fecha, cantidad, unidad, tipo e identidad),
  junto a las demás entradas de selección y los componentes aplicables. Un cambio
  de avisos del paquete puede publicar una proyección nueva y reutilizar la demanda.
  El artefacto de Proyección conserva la parte necesaria para ese cruce. La demanda
  conserva su referencia y las filas consultables en su publicación de origen.
- Las lecturas derivadas conservan sus referencias y se publican en una transacción.
  Cuando el producto y su fuente de atribución coinciden, la preparación de Sede
  copia la evidencia ya validada. La primera ejecución para un lote o versión de
  reglas puede necesitar preparar la base antes de poder reutilizarla.
- Los trabajos pendientes equivalentes se agrupan, con debounce de 2 segundos y máximo
  de 10. Cada solicitud conserva un disparador. Los trabajos activos no cambian de entrada.
  Las importaciones fijan lote; las operaciones dirigidas a la publicación vigente registran
  por separado lote solicitado y efectivo. La recuperación enlaza un trabajo interrumpido
  con su sucesor pendiente cuando lo hay, sin perder disparadores ni violar unicidad.
- Compatibilidad nueva conserva perfiles y declaraciones compartidos e inmutables. La
  explicación pública se expande desde esas copias, nunca desde operaciones actuales.
- La revisión de Excel lee cada tabla seleccionada una vez y prepara filas tipadas
  comprimidas y un índice de huellas por bloque y ámbito. La confirmación verifica el
  lote base, la huella del Excel, la versión del lector y la integridad de lo preparado.
  Si el preparado falla, se relee el Excel verificado. Si cambió el Excel, hace falta
  una revisión nueva. Una fuente idéntica con lector compatible copia sus filas crudas
  y normalizadas al nuevo lote y aprovecha el informe anterior compatible.
  Para comparar la fecha anterior de Salidas, la revisión usa los días de la
  evidencia ERP publicada cuando coincide la versión de origen. En un ensayo de
  8.192 filas sintéticas con fechas de texto y seriales, SQLite y PostgreSQL 17
  recuperaron la fecha correcta. La ruta heredada mantuvo dos SELECT para KM y
  Salidas y devolvió tres candidatos de fecha de Salidas. Con la evidencia ERP,
  quedó un SELECT de KM y la comparación obtuvo la misma fecha.
  Los Excel de Salidas y KM siguen siendo instantáneas completas. Las huellas conservan
  multiplicidad y fila de origen. El resumen ERP copia los códigos verificados y
  recompone los afectados con las filas del lote nuevo, incluida la primera descripción
  válida. PostgreSQL carga por COPY las filas crudas de Salidas y KM y las lecturas
  normalizadas de KM cuando cambia su fuente. El resumen ERP recupera por conjunto
  las filas afectadas y limita la lectura a código, descripción y fecha cuando
  dispone de las huellas de origen o solo necesita preparar el resumen. La
  importación directa mantiene el lector completo de Excel. Ver
  [contrato de importaciones](../modules/preventivos/excel-imports.md).
- En la revisión diaria con ambos libros modificados y el resto de las fuentes
  reutilizables, cada libro se valida y prepara en un proceso separado. Los
  procesos reciben rutas de archivos y metadatos de revisión. El worker conserva el
  trabajo y su conexión a la base, reúne ambos informes en orden y mueve los
  preparados desde una carpeta aislada tras terminar ambas revisiones. Si
  falla el grupo de procesos, la ruta secuencial puede reconstruir los
  preparados desde los libros verificados. La verificación del lote base y las
  huellas sigue en el worker.
- Stock publica las huellas de sus entradas junto al recálculo preventivo y comparte
  `coverage_signature` entre la cola y el cálculo. La firma incluye captura y alcance,
  corte, demanda efectiva, compatibilidad y los demás datos congelados que afectan la
  cobertura. Una firma equivalente crea una asociación ligera con sus propios metadatos
  y un origen de cobertura compartido. La publicación preventiva y la captura de Stock
  disparan la cola, con recuperación al arrancar y bloqueo por firma al preparar.
  La preparación valida la captura y la publicación preventiva fijadas antes de
  reutilizar una cobertura. En tres reintentos sintéticos de la misma pareja válida
  con una sesión SQLite nueva, la lectura pasó de 2 a 4 SELECT. Las dos consultas
  agregadas buscan la instantánea de Stock y el cálculo preventivo por sus claves
  primarias.
  Los reintentos realizaron solo lecturas y conservaron la cobertura existente.
  Una prueba aislada que reunió ambas búsquedas en un SELECT redujo de 4 a 3 las
  consultas de sesión nueva y conservó los cinco rechazos por fuentes inválidas.
  Con ambas filas ya cargadas, la variante usó 3 SELECT y las búsquedas actuales
  usaron 2. La adopción queda pendiente de medir en PostgreSQL.
  Cuando la cobertura cambia, se prepara la demanda una vez por horizonte y se guarda
  una sola revisión global por horizonte. Cada alcance reutiliza esa base y publica sus
  incidencias propias. Se comparten las comprobaciones de compatibilidad durante la
  ejecución. Los lectores reúnen la revisión global y la del alcance con filtros,
  orden y paginación estables. Ver [contrato de Stock](../modules/stock.md).

## Conservación en cambios futuros

- **Firmas y carga diferida.** Identificar la fase productora, sus entradas efectivas,
  el formato y los lectores antes de añadir una dependencia. Mantener separada la
  huella global de auditoría. Consultar primero la firma y cargar fuentes o bloques
  voluminosos bajo demanda. Verificar un cambio relevante y otro ajeno al producto.
  Cuando corresponda, comprobar una consulta de KM por lote y una lectura por tabla de
  Excel revisada con un preparado válido.
- **Identidad y alcance.** Conservar las claves exactas, el orden, las filas repetidas,
  los nulos y la procedencia. Revisar altas, bajas, cambios de ámbito, fechas antiguas,
  cambios de corte y dependencias de familia o flota. Si una huella o un bloque previo
  falta, está dañado o resulta incompatible, reconstruir el ámbito afectado.
- **Escritura y lectura publicadas.** Reutilizar los lectores de origen por producto y las
  escrituras por lotes de PostgreSQL. Verificar la procedencia de las filas copiadas y
  reasociar los identificadores que cambien. Publicar el marcador al final de la
  transacción. Comprobar una publicación anterior fijada y la recuperación tras un fallo.
  Las lecturas web deben seguir usando la publicación solicitada y sus evidencias congeladas.
- **Equivalencia y medición.** Al modificar una ruta de reutilización, contrastar el
  resultado parcial con `--full` sobre las mismas entradas y configuración. Incluir
  conteos, valores, orden, origen y evidencia del ámbito afectado. Para un cambio de
  formato o de escritura, comprobar restauración desde PostgreSQL, formatos anteriores
  cuando correspondan y reversión ante fallos. Medir el bloque afectado con una base
  preparada comparable. Registrar duración, volumen y fases calculadas, parciales y
  reutilizadas. Separar cola, revisión, importación, cálculo y escritura.

Las comprobaciones de referencia están en
[recálculo parcial](../../tests/worker/test_partial_recalculation.py),
[Eventos](../../tests/worker/test_event_artifacts.py),
[Análisis](../../tests/worker/test_analysis_artifacts.py),
[Demanda](../../tests/worker/test_historical_demand_worker.py),
[Sede](../../tests/api/test_site_queries.py),
[Excel](../../tests/worker/test_excel_uploads.py) y
[Stock](../../tests/api/test_stock_view.py).

## Registro de optimizaciones y oportunidades

Actualiza esta memoria en la misma tarea que aplica una optimización o detecta
una oportunidad concreta, aunque el trabajo consista solo en revisar o perfilar.

- **Aplicada.** Actualiza la decisión o su fundamento con el costo que se redujo,
  por qué funciona en ese ámbito y qué comportamiento debe conservarse. Registra
  la comprobación de equivalencia y, si hay medición, su alcance, referencia y
  resultado. Indica qué verificación sigue pendiente, si corresponde.
- **Pendiente.** Anota el tramo afectado, el síntoma o evidencia disponible y la
  próxima comprobación que permite decidir si vale la pena intervenir. Identifica
  las hipótesis como tales. Mantén su implementación dentro del alcance de trabajo
  autorizado.

Actualiza la entrada existente cuando cambie su estado o la evidencia. Mantén los
datos reales y las trazas en el almacenamiento privado y usa cifras agregadas en
la memoria.

- **Instalación desde una publicación completa.** En una instalación nueva con
  `-PreserveData`, PostgreSQL recupera las tablas publicadas y verifica sus
  conteos, y Alembic comprueba el esquema. El instalador omite la adaptación
  de frecuencias y el encolado inicial de Preventivos porque la copia ya
  incluye los resultados de ese corte. La duración y el espacio real de la
  restauración completa se comprueban en la laptop de destino.

El cambio de criterio de [Consumo de líquidos](092-liquid-missing-km.md) conserva
el índice disperso y los hechos publicados. Sumar cero a una fecha ausente es
equivalente a omitirla en el acumulado. Versionar el lector separa el resultado
sin generar filas sintéticas, invalidar fases de hechos ni repetir su escritura.

- **Navegación y cobertura de publicaciones (2026-11-26).** Cada transición
  reutiliza la ruta resuelta y prepara de antemano el orden de los enlaces de la
  sección. La cobertura de datos lee los parámetros una vez y toma la primera
  publicación aplicable. Un recorrido diferencial de 21.609 combinaciones de
  rutas y parámetros produjo el mismo resultado. La prueba del encabezado
  comprueba que al volver a Flota se mantienen las familias repetidas.

- **Inventario de componentes del bus (2026-11-26).** La ficha cuenta los
  estados en una pasada por componente y reutiliza los grupos si no cambian las
  filas filtradas. Con la búsqueda vacía evita armar los campos de descripción
  del ERP. Las pruebas verifican el orden, los estados, los empates y la
  equivalencia entre la búsqueda habitual y su contrato con comodines. La suite
  instrumentada de Flota pasó 28 recorridos en el corte `2dc728c`.

- **Lecturas después de cambiar filtros (2026-11-26).** Programación, Trabajos
  y las vistas de Lista, Buses e Historial de Campañas reinician la página
  antes de leer. Al buscar desde la segunda página, cada transición pasó de
  dos GET a uno en los escenarios sintéticos. La ficha de mantenimiento difiere
  las consultas de selección hasta que se usa Próximo MP y conserva el alcance
  publicado de la evidencia. Ver las pruebas [de Programación](../../apps/web/tests/maintenance-schedule-audit.spec.ts),
  [de Trabajos](../../apps/web/tests/maintenance-work-audit.spec.ts)
  y [de Campañas](../../apps/web/tests/maintenance-campaign-search-audit.spec.ts).

- **Registro e importación (2026-11-26).** Abrir el registro de MP usa una
  consulta de plan en lugar de dos. Cambiar de tipo usa una consulta y elegir
  el mismo tipo conserva las excepciones. En Intervenciones se preparan
  los índices de códigos y padrones una vez por respuesta. Elegir entradas
  de Excel inválidas evita solicitar el catálogo y el informe formatea la
  fecha una vez por entrada. Las pruebas comprueban las solicitudes y los
  formularios con datos sintéticos.

- **Mover códigos en el Catálogo (2026-11-26).** Mover un código ya asignado
  evita recorrer la bandeja de sugerencias. En una muestra sintética de 25
  filas se eliminaron los 25 pasos de búsqueda sin cambiar la solicitud para
  un destino existente. Desasociar evita además buscar una variante. Si el
  destino se acaba de crear, se usa su ID y versión devueltos por el servidor
  sin esperar el refresco de la lista. Las pruebas cubren el conflicto y
  reintento con esa misma revisión.

- **Selección de componente en Análisis (2026-11-26).** Cambiar de componente
  reúne los parámetros compatibles en una sola actualización de la URL.
  El recorrido reproducido pasó de ocho escrituras a una al adoptar el
  componente. Limpiar también usa una actualización y conserva el alcance
  pertinente del ranking. Ver la [prueba de Análisis](../../apps/web/tests/analysis.spec.ts).

- **Grilla y gráficos del Panel (2026-11-26).** La búsqueda prepara el patrón
  una vez y reutiliza las identidades y grupos del catálogo. Los gráficos de
  líneas y matrices indexan la primera celda por serie y fila, conservando el
  orden y el primer duplicado. Coincidieron 336 combinaciones de filas, modos
  y escalas. Las tarjetas que consultan la misma clave comparten una lectura
  y se cancela al salir la última tarjeta que usa esa clave. El Panel reutiliza
  también las opciones por publicación y el enlace mientras sus parámetros
  sigan iguales. Pasaron las 80 pruebas del corte instrumentado del Panel.

- **Filtros de Salidas y Repeticiones (2026-11-26).** Ambos lectores usan las
  mismas reglas para conservar filtros repetidos al leer y editar la URL,
  priorizar los errores y construir el destino de la evidencia. Pasaron 20
  recorridos de ambas rutas con varias sedes, comas, valores vacíos,
  paginación y reintentos.

- **Búsqueda de demanda en publicaciones históricas (2026-11-26).** El
  respaldo de 90 días recorre la demanda publicada una vez cuando se aplica
  un filtro de texto. Cuenta las coincidencias antes de paginar. Las búsquedas
  vacías y el comodín aislado evitan el recorrido. Las publicaciones con
  resultados preparados siguen filtrando y paginando en la base de datos.
  Pasaron ocho pruebas HTTP, que cubren comodines, páginas y fuentes fijadas.

- **Enlace mixto del Panel (2026-11-26).** El Panel conserva el marcador
  `componentScope` y resuelve su alcance en las tarjetas históricas compatibles.
  Historial preventivo recibe el período sin el filtro que su lector rechaza.
  Editar, restablecer una tarjeta o guardar un borrador conserva el alcance de
  las demás. Quitar todos los filtros elimina el marcador. La ruta con consulta
  quedó en 309 bytes en el caso mixto verificado. Serializar las 174 tarjetas
  históricas extendidas compatibles para el mismo componente ocuparía 18.040
  bytes solo en `cardFilters`. Pasaron diez casos del modelo y dos en Chromium.

- **Salidas repetidas (2026-11-25).** La API suma los conteos por tipo para
  obtener el total filtrado antes de paginar. Así se evita una segunda consulta
  de conteo con los mismos filtros, incluida la búsqueda en las evidencias.
  La respuesta usa la misma referencia de publicación que el filtro, resuelta
  una sola vez. Una consulta vacía o formada solo por asteriscos omite el filtro textual.
  La regresión cubre páginas de un elemento con cero, una y tres coincidencias.

- **Búsqueda de componentes en Ficha (2026-11-25).** En publicaciones sin
  índice preparado, la API prepara el patrón una vez y omite el recorrido
  textual cuando la consulta admite todos los elementos. En 2.500 filas
  sintéticas coincidieron el contenido y el orden. Las medianas del filtro
  pasaron de 2,367 a 0,007 ms sin texto, de 2,962 a 2,645 ms con texto literal
  y de 7,764 a 7,704 ms con comodín.

- **Conciliación de Salidas.** El núcleo indexa los movimientos de cada orden
  para consumir las anulaciones en el orden operativo. Coincidieron las
  cantidades, las unidades, los empates y la evidencia en 2.000 comparaciones
  sintéticas. Para una orden con 2.000 salidas y 2.000 anulaciones la mediana
  pasó de 495,7 a 16,0 ms. La medida corresponde a la conciliación aislada.

- **Preparación al arrancar.** El manifiesto poda las carpetas de dependencias
  antes de enumerar sus hijos y comparte la lista de fuentes entre las huellas.
  Un recorrido local de 501 archivos pasó de 1,21 a 0,028 s. La regresión de
  preparación comprueba que editar un contrato JSON compartido invalida el build.

- **Panel y Análisis.** La API prepara por petición los conjuntos de familias,
  padrones y pares componente/sistema. Las pruebas del Panel conservan el caso
  de filtro solo por padrón. La web reutiliza los formateadores PEN para las
  dos precisiones ya visibles. Los ensayos de navegador cubren el detalle de
  componentes y evolución. Queda sin medir el ahorro de tiempo de estas dos mejoras.

- **Consultas de Stock y Movimientos por medir.** El refresco de Stock vuelve
  a leer opciones para detectar una publicación. Contar las lecturas por
  minuto con la pestaña abierta y contrastarlas con consultar el estado de
  publicación. Movimientos puede repetir la página al fijar en la URL la
  publicación que acaba de recibir. Contrastar las peticiones de entrada y
  retroceso antes de reutilizar la respuesta. En el worker, medir cuántas
  veces inventario y cobertura piden el mismo saldo por alcance, código y unidad.

- **Filtro de almacenes de Stock por sede (2026-11-26).** Las sedes concretas
  consultan sus almacenes directamente. Solo «Sin sede» necesita la unión de
  todos los almacenes declarados. Con 60.000 posiciones sintéticas por alcance
  y nueve repeticiones alternadas, la mediana del filtro que usa el worker,
  incluido el sector, pasó de 68,94 a 32,75 ms en Cogorno y de 92,36 a 31,78 ms para
  una sede sin almacenes declarados. «Sin sede» pasó de 73,15 a 74,44 ms.
  Coincidieron todos los resultados, incluido el filtro directo de almacén
  por sector. El ensayo mide la selección de posiciones en memoria. Las
  pruebas comparan la cobertura para sedes asignadas, sin mapeo y «Sin sede».
  Ver [pruebas de Stock](../../tests/core/test_stock.py).

- **Precios de referencia de Stock (2026-11-26).** Cada grupo recorre sus
  necesidades una vez y normaliza cada grafía de precio distinta con el
  conversor decimal compartido. El costo se publica cuando todas representan el
  mismo precio finito. La verificación con 240 grupos de 250 necesidades y
  nueve repeticiones alternadas dio 7,94 a 5,37 ms para grafías iguales y
  7,42 a 5,73 ms con precio ausente. Con grafías distintas del mismo valor,
  pasó de 3,69 a 6,14 ms y recuperó el costo en los 240 grupos. Los precios
  distintos conservaron el resultado pendiente con 3,66 a 5,55 ms. Una prueba
  de publicación conjunta de histórico y MP suplementario confirmó el costo
  conocido y la demanda parcial. Ver [prueba del worker](../../tests/worker/test_stock_publication_audit.py).

- **Sondeo de oficina.** El sincronizador une la captura con el trabajo y solo
  lee los registros que necesitan actualizarse. Con 22 capturas sintéticas,
  23 consultas y 22 capturas materializadas pasaron a una consulta y dos
  capturas materializadas. Coincidieron las fechas, la publicación y el mensaje
  de error. El presupuesto se verificó con SQLite y PostgreSQL 17.
  La bandeja aún consulta por separado los directorios procesados. Queda por
  medir el sondeo de directorios con historial grande.

- **Estado de Alertas por medir.** Contar ejecuciones fallidas
  creadas al aplazar un trabajo por dependencias y contrastarlas con fallos
  efectivos antes de cambiar su registro.

- **Demanda histórica en Panel.** El núcleo prepara una vez los apoyos de las
  cohortes y consulta sus exposiciones solo para los indicadores que las usan.
  Con 800 cohortes y ocho exposiciones por cohorte, el indicador de kilometraje
  pasó de 254,31 a 3,71 ms. Coincidieron las 720 consultas de las 24 tarjetas.

- **Avance por componente.** La lectura elegible se busca desde la más reciente
  hasta el corte. Cien avances con 20.000 lecturas por bus pasaron de 109,62 a
  2,64 ms en seis pares sintéticos. Hubo equivalencia en 1.500 combinaciones
  de ERP, confirmaciones e intervenciones.

- **Compatibilidad.** El total de la página se obtiene del conteo por estado.
  Los filtros de motor, caja y chasis se aplican en la consulta de perfiles,
  incluida la explicación de códigos sin regla. Las variantes recuperan su
  sujeto y palabras clave en la misma consulta. Pasaron las 40 pruebas de
  compatibilidad y mesa con la comprobación de filtro de caja para un código
  sin regla. Queda por medir la latencia con el volumen operativo.

- **Vida histórica por Sede.** La API agrupa los intervalos seleccionados una vez
  con las mismas claves que usa el worker. Antes recorría todos los intervalos
  por cada resumen publicado. En cuatro pares de ensayos con 5.000 intervalos
  y 332 grupos coincidieron cantidad, medianas, percentiles y ausencias. La
  mediana de ese tramo pasó de 218,2 a 60,8 ms. Una evidencia antigua sin
  cantidades conserva las estadísticas de kilometraje.

- **Frecuencias y Análisis.** El adaptador de frecuencias agrupa los códigos por
  componente una vez por ejecución. El detalle de Análisis usa el conteo de salidas
  de sus propios indicadores para paginar. Las pruebas comprueban una segunda
  aplicación sobre la misma configuración y el total del detalle publicado.

- **Tarjeta de demanda proyectada.** La tarjeta agrupa las necesidades resueltas
  y pendientes en una lectura para obtener precios, cantidades y ausencias. Antes
  recorría tres veces la selección. Con tablas temporales de PostgreSQL, 5.000
  necesidades y 1.000 pendientes, el resultado coincidió en cuatro filtros.
  En seis pares de ensayos, la mediana de la tarjeta para toda la muestra pasó
  de 56,69 a 35,96 ms. Una selección sin coincidencias pasó de 44,00 a 26,70 ms.

- **Estado de fuentes de oficina.** Consultar las tres fuentes automáticas pasó
  de seis viajes a la base a uno. Cada fuente conserva su captura más reciente
  y su última captura exitosa. La respuesta consulta solo los campos visibles
  y evita cargar los manifiestos y las rutas de los paquetes.

- **Distancias de Líquidos.** En cuatro vehículos, tanto en frío como con datos
  en caché, se pasó de ocho evaluaciones del índice diario a cuatro. Tres
  consultas sucesivas de detalle y flota requirieron tres copias en lugar de
  cuatro. Todas se hicieron fuera del bloqueo que comparten las otras solicitudes.
  Las pruebas también modificaron una respuesta para verificar que la siguiente
  conservaba sus valores originales.

- **Comparación de vehículos en Líquidos, por medir.** Se recorren los vehículos
  para escoger las referencias de cada padrón. En nueve ensayos con cinco familias,
  las medianas fueron 2,39 ms para 100 vehículos, 21,18 ms para 300 y 185,63 ms
  para 900. Medir si agrupar las referencias por familia y flota permite conservar
  los empates, el redondeo y la exclusión del propio padrón con menos recorridos.

- **Cuotas instaladas y configuración de Catálogo.** El cálculo de cuotas
  reutiliza el índice de odómetro y acumula una vez la evidencia de cada episodio.
  En siete pares de ensayos, 500 eventos pasaron de 104,16 a 3,91 ms y 2.000
  eventos de 2.213,17 a 20,88 ms. En Catálogo se reutiliza el resultado de
  cada perfil técnico y se conserva el detalle de los padrones afectados.
  Con 2.000 vehículos del mismo perfil, la mediana pasó de 10,11 a 5,23 ms.
  Coincidieron 440 series de cuotas y 2.200 configuraciones completas.

- **Preparación de Preventivos.** La instantánea operativa se guarda una vez,
  con todas sus dependencias, en la transacción de publicación. Se evitaron
  dos actualizaciones y una segunda resolución del perfil técnico. Las firmas
  conservan su representación canónica. Codificar 500 filas con 6.000 claves
  de texto pasó de 19,54 a 12,34 ms. PostgreSQL 17 reprodujo los cálculos
  completo y parcial para cinco tipos de cambio operativo.

- **Mesa de componentes.** Abrir la configuración consulta las frecuencias
  sin recuperar las palabras clave de cada variante. La bandeja obtiene las
  palabras clave en una consulta cuando tiene códigos candidatos. El detalle
  indexa las frecuencias heredadas por código y las asignaciones se limitan
  al componente abierto.

- **Lectura de vehículos.** Ficha y Preventivos obtienen el vehículo y su
  estado publicado en una consulta, incluso cuando el vehículo todavía carece
  de resultado. Las pruebas HTTP comprueban el padrón devuelto y el número
  de lecturas en ambas rutas.

- **Huellas de frecuencias.** Al preparar las vistas preventivas, los vehículos
  con el mismo mapa de frecuencias reutilizan su huella. Con 1.000 vehículos,
  1.000 frecuencias y cinco vehículos con excepciones, la construcción de huellas
  pasó de 1.000 serializaciones a seis y de 3.708,68 a 22,13 ms. Coincidieron
  las huellas efectivas, incluidas las excepciones que anulan un cambio general.

- **Contextos de vehículos.** Combinar 70.000 eventos para 2.000 padrones pasó de
  229,18 a 211,61 ms en siete pares de ensayos. Se comprobaron 300 fusiones
  de contextos con intervalos opcionales y evidencia ordenada.

- **Preparación de salidas ERP.** El cálculo reutiliza la frecuencia resuelta
  para una misma familia, código y componente. Con 18.000 movimientos netos,
  la mediana de siete pares pasó de 344,74 a 289,50 ms sin materializar hechos
  y de 637,37 a 535,46 ms al materializarlos. Coincidieron las siete salidas
  del cálculo y sus evidencias en 2.560 comparaciones.

- **Gráficos y lecturas de Flota.** El gráfico de Líquidos prepara la serie
  antes de mover el puntero. Ficha separa las consultas de Salidas ERP y Trabajos
  según el panel abierto. El cambio de Sede distingue las opciones provistas por
  el lector de las que requieren consultar el catálogo de sedes.

- **Marcadores de Demanda y Líquidos.** Un marcador de Demanda con identidad
  incompleta pasó de generar dos peticiones de desglose a cero en la prueba
  de navegador. La publicación nueva de Líquidos se consulta una vez con el
  filtro vigente. El tamaño comprimido del bloque de Demanda pasó de 3,05 a
  3,42 kB al unificar los estados y la recuperación de páginas antiguas.

- **Validación de destinos y frecuencias.** A partir de 18.000 filas de
  Catálogo y 100 destinos de trabajos, la mediana de la validación pasó de
  163,87 a 5,44 ms en siete pares de ensayos. En el adaptador operativo,
  un índice por familia permitió contrastar 108.000 frecuencias efectivas
  de 1.800 vehículos y 900 códigos en 61,39 ms frente a 531,88 ms.
  Los ensayos compararon resultados y comprobaron el rechazo de discrepancias.

- **Frecuencias operativas y Sede.** El lector de frecuencias pasó de tres
  consultas a una si la configuración carece de variantes y a dos cuando
  necesita comprobar una variante. Al preparar Sede para Histórico y
  Repeticiones con el mismo origen se pasó de diez consultas a tres. Se
  comprobaron ambos resultados en SQLite y PostgreSQL 17. El cambio de
  preparación de Sede invalida una vez los bloques de Análisis cuya firma
  incluye ese módulo.

- **Integridad de bloques de Análisis.** Al reutilizar un bloque, el worker
  verifica la huella del contenido descomprimido y reconstruye los padrones
  cuyo bloque cambió. En SQLite, el reúso de 8.192 movimientos en 128 bloques
  conservó una consulta, los bytes y un pico mediano de memoria Python de
  13,42 MB. Las medianas de 51,10 y 51,05 ms quedaron dentro de la dispersión
  de siete pares. El cambio del módulo invalida una vez las firmas de entradas.
  En la muestra de tres padrones, la primera ejecución reconstruyó los tres
  con las mismas huellas de contenido. La siguiente conservó dos y reconstruyó
  el único padrón que cambió.

- **Costo de casos en el Panel.** Se leen movimientos de los padrones que
  coinciden con el caso o filtro publicado. Antes se cargaban los movimientos
  de todo el origen. La prueba conserva el costo de la evidencia y de la OT
  aunque otro padrón tenga la misma orden. Las tarjetas que prescinden de
  costos ya omiten la consulta de origen de movimientos.

- **Catálogo, Stock e Histórico.** La búsqueda de alias en 3.200 filas de
  Maestro y 900 alias pasó de 1.847,01 a 24,03 ms al indexar candidatos.
  En Stock, 4.500 posiciones y 1.500 grupos pasaron de 142,23 a 118,77 ms
  al compartir saldos. Calcular Vida histórica para 16.000 eventos pasó de
  1.227,88 a 1.113,89 ms. Las matrices compararon resultados y orden.

- **Lecturas preparadas y panel.** Preparar las dimensiones de Análisis
  transfiere dos filas agrupadas en una muestra que antes transfería 40.
  El filtro de Líquidos por Sede materializa cuatro filas en una muestra de
  49 y conserva la clasificación de todas las sedes de la ventana admitida.
  Los dos ensayos pasaron en SQLite y PostgreSQL 17. El Panel agrupó
  40.000 hechos sintéticos en 101,28 ms frente a 217,54 ms en once pares.

- **Firma de conciliación ERP.** Tres lecturas dentro de una ejecución
  calculan la firma de reglas una vez y reutilizan el índice. El contraste
  parcial y completo conservó las cancelaciones y sus unidades en PostgreSQL.
  Con 1.024 órdenes sintéticas en SQLite, el reúso conservó el resultado, dos
  `SELECT` y un pico mediano de memoria Python de 3,34 MB. Una entrada con una
  fila inexistente se recuperó con dos `SELECT` y un `UPDATE` del índice publicado.
  Se reconstruyó esa orden y se conservaron las otras 1.023. Como el módulo
  participa en la firma de reglas, el primer cálculo con el cambio vuelve a
  conciliar las órdenes de la firma anterior.
  Queda por medir la oportunidad de compartir la lectura y decodificación del
  mismo artefacto cuando la consulta del último índice y la del guardado eligen
  la misma firma. El guardado debe seguir recuperando índices dañados.

- **Sugerencias de variantes.** En la prueba de Maestro y ERP se transfirió
  una fila de política en lugar de nueve y dos variantes en lugar de tres.
  Sin coincidencias se omiten las dos consultas. SQLite y PostgreSQL 17
  conservaron la versión, la procedencia y los nombres de los solapamientos.

- **Versiones operativas y configuración vigente.** Un flush que cambia cinco
  dominios pasó de cinco escrituras a un UPSERT ordenado. SQLite y PostgreSQL 17
  comprobaron la reversión y PostgreSQL conservó dos incrementos concurrentes.
  La configuración vigente comparte una sola lectura del catálogo técnico entre
  perfiles y declaraciones. El presupuesto de consulta pasó de tres a una.

- **Escritura y lectura de compatibilidad.** Guardar una regla pasó de dos lecturas
  del catálogo técnico a una. Una variante con dos asignaciones pasó de cuatro a una.
  Consultar declaraciones solía hacer seis lecturas incluso si no había coincidencias.
  Un filtro explícitamente vacío ahora requiere cero, un código inexistente requiere
  una y un catálogo sin configuración requiere dos. Se verificaron las respuestas
  SQL y HTTP con 44 pruebas.

- **Evidencia de compatibilidad.** El cálculo reúne en una sola llamada la
  evidencia que corresponde a cada alternativa. En 24 rondas rotadas de
  16.800 evaluaciones, la mediana de CPU pasó de 265,62 a 234,38 ms frente al
  primer refactor. La versión previa a ese refactor midió 250,00 ms. Las
  1.400 comparaciones conservaron el resultado y la evidencia completos.

- **Decodificación de la caché de fases.** Los cuatro conversores de valores
  tipados se preparan una vez por proceso. En once pares de ensayos con
  72.000 valores tipados, la mediana de CPU pasó de 171,88 a 140,62 ms
  durante la decodificación. Se conservaron los bytes canónicos y el
  resultado completo. El lector de fases anteriores se verificó con dos
  orígenes publicados y tiempos de lectura y decodificación de la muestra.
  Una prueba posterior con 8.192 registros sintéticos en SQLite comprobó
  que validar la forma de los campos conserva los bytes, un `SELECT` y una
  mediana de 10.587.027 bytes de memoria Python en lecturas sanas. Al cargar
  un artefacto con campos inválidos, el worker recupera el resultado con un
  `SELECT` y un `UPDATE` y conserva la publicación de origen.

- **Selector de componentes del Panel.** Abrir el selector, ampliar la lista
  y navegar entre opciones deja de repetir la búsqueda. En un catálogo
  sintético de 502 componentes, el recorrido de abrir, ampliar, buscar y
  navegar pasó de 2.510 a 502 normalizaciones. La prueba conservó comodines,
  acentos, selección exacta de sistema y navegación con teclado.

- **Propuestas de aceite.** La consulta de políticas aplica en SQL el alcance
  de los códigos de aceite del catálogo activo. En SQLite y PostgreSQL 17
  pasó de 34 a 2 filas con la misma respuesta. Se comprobó con Salidas crudas
  y con el resumen ERP preparado, incluyendo políticas inactivas y códigos
  que todavía carecen de política.

- **Asignación de variantes.** PostgreSQL 17 pasó de cinco a tres consultas
  con bloqueo para el mismo cambio. Se conserva el orden de bloqueo de
  sujeto, variante y política. La asignación relee la versión de la fila al
  obtener su bloqueo. La prueba concurrente rechazó la versión anterior
  después de esperar al escritor que confirmó el cambio.

- **Preparación local y paridad del avance.** El chequeo de artefactos web
  recorre el árbol del frontend y los contratos JSON que usa, y comprueba el
  manifiesto con una sustitución atómica. El comparador de avance usa el
  lector batido de kilometraje y una sola consulta en la prueba con varios
  vehículos. Selecciona el cálculo preventivo aunque exista una publicación
  de Alertas posterior, y adopta el corte publicado.

- **Comprobaciones operativas.** La medición de salud aislada pasa de
  consultar publicación y flota a medir solo `/health`. La activación inicial
  de Alertas pasa de dos lecturas del catálogo técnico a una y selecciona
  únicamente el corte de las fichas. El verificador de reutilización calcula
  una huella por fila del cursor y conserva esas huellas para ordenarlas.

- **Lecturas de flota y Mesa.** Ejecutar una intervención pasó de dos lecturas
  de última publicación a una. En la Mesa, una página de una fila pasó de
  evaluar siete frecuencias a una. El ensayo conservó el orden y el total.
  La reutilización de Stock entre horizontes pasó de tres lecturas de cada
  par de posición y ámbito a una en el ensayo sintético.

- **Configuración y archivos del worker.** Cuatro ciclos del worker pasaron
  de seis lecturas de la configuración a cuatro y conservan el orden de
  atención. La importación resuelve el tipo de normalización una vez por
  fuente. En Compatibilidad, aprobar reglas de aceite pasó de consultar el
  catálogo tres veces a una, y se leen las variantes de dos grados juntas.
  El historial conserva la huella de sus cadenas. El cambio de módulos
  firmados de Eventos supone recomponer sus artefactos una vez.

- **Proyección heredada.** La búsqueda en la muestra de 12.000 vehículos
  pasó de preparar 8.228 patrones a uno. Coincidieron 72 recorridos con
  entradas sintéticas. En 13 pares de ensayos, la mediana del tramo pasó
  de 10,83 a 10,82 ms de tiempo transcurrido y se mantuvo en 11,72 ms de
  CPU. La medición comprueba el ahorro de operaciones.

- **Panel y Mesa de Componentes.** Abrir y exportar una tabla del Panel
  pasó de 245 nuevas creaciones de formateadores decimales y monetarios
  a cero. El CSV de 25 filas coincidió. Agrupar códigos en la Mesa antes
  de buscar pasó de 218 a 26 lecturas de políticas en el caso sintético
  de 24 códigos y ocho variantes. Las asociaciones contradictorias
  siguen visibles en el componente.

- **Planes, próximo MP y Alertas.** Abrir el detalle de un plan reutiliza
  la búsqueda preparada. Alternar entre las pestañas y abrir un repuesto
  de Próximo MP pasó de cuatro ordenamientos a uno. Después de cambiar
  de publicación con la evidencia de una alerta abierta, el recorrido
  pasó de cuatro solicitudes a tres y leyó la primera página de la nueva
  publicación. Filtrar entre 1.000 componentes de Alertas prepara un
  patrón por render para una búsqueda no vacía. Coincidieron 21 recorridos
  sintéticos, incluidos comodines, tildes y selecciones activas.

- **Paridad de próximo MP.** El comando pasa un diccionario de flota vacío
  a la referencia versionada. Esta consulta usa PlanComponentes, Maestro y
  PlanSecuencia, con listas vacías de salidas y eventos. En una muestra
  sintética de 309 padrones, el diccionario pasó de 309 entradas y 6.576 B
  de tamaño superficial a cero entradas y 64 B. Los 309 paquetes se
  generaron con una guarda que falla ante cualquier acceso al diccionario.
  Los informes JSON coincidieron byte a byte y los códigos de salida
  fueron 0, 1 y 1 para paridad, paquete ausente y paquete distinto.

- **Compatibilidad técnica.** Se agrupan por clave las etiquetas, opciones
  de catálogo y declaraciones de código que consultan el editor y los
  resultados. Queda por medir su latencia con conjuntos representativos.

- **Listado de vehículos en Ficha.** Aplicar una búsqueda con comodín desde
  la segunda página pasó de tres lecturas a dos. La tabla evita mostrar
  filas ajenas al filtro y conserva el rango de los datos visibles mientras
  cambia de página. El paquete de Ficha pasó de 3,23 a 3,63 kB comprimidos.

- **Demanda histórica por producto.** Al agrupar las necesidades se crea un acumulador
  la primera vez que aparece cada combinación de código y unidad. En seis pares de ensayos sobre 45.000
  necesidades y 63 códigos, el tramo medido pasó de 198,72 a 123,02 ms.
  Los 180 grupos dieron resultados equivalentes.

- **Presentación web.** Al retirar exports y estilos sin lectores en la interfaz
  vigente, la compilación redujo el CSS de inicio de 135,69 a 132,71 kB y el de
  Catálogo de 38,73 a 37,71 kB. Quitar la rama clásica de Líquidos redujo su
  JavaScript de 36,69 a 36,12 kB. Las mediciones son tamaños de compilación.

- **Demanda histórica en el worker, por medir.** La agrupación de observaciones
  prepara un valor provisional para `events.setdefault` aunque exista el evento.
  Medir asignaciones y tiempo en una muestra con eventos repetidos para decidir
  si compensa especializar la inserción.

- **Reutilización de resúmenes ERP.** En PostgreSQL, copiar 1.001 códigos
  conservados pasó de cuatro inserciones a dos, una por tabla. El cálculo
  completo y el parcial coincidieron para 1.002 códigos en resúmenes, conteos,
  huellas y primera evidencia, con índice de revisión y sin él. SQLite conserva
  lotes compatibles con su límite de parámetros. Queda por medir la doble
  normalización de descripciones al preparar las huellas y los resúmenes.

- **Revisión de ERP con índice sin códigos (2026-11-26).** Un índice de
  revisión que ya reúne las huellas y fechas de Salidas permite publicar
  el resumen vacío sin volver a leer esas filas. Un lote sintético con
  2.500 filas sin código pasó de un `SELECT` y 2.500 filas materializadas a
  cero. Coincidieron el resumen vacío, la marca de preparación y las
  huellas. La preparación completa sin índice conserva el recorrido
  necesario para calcular esas huellas. Ver [pruebas de preparación de
  ERP](../../tests/worker/test_erp_summary.py).

- **Lectura de recibos ERP.** Salidas y Stock comparten una lectura por archivo
  y seleccionan por separado el último intento aplicable. Con 1.024 recibos
  sintéticos, las lecturas ERP bajaron de 2.048 a 1.024 y la mediana de cinco
  pasadas bajó de 543 a 320 ms. Las capturas válidas conservaron los tres
  `SELECT` de SQLite, las identidades y los cortes. El pico mediano de memoria
  Python fue de 3,57 MB antes y 3,56 MB después. Un inicio de seguimiento posterior
  al corte deja Salidas pendiente y se rechaza con dos `SELECT`.

- **Preparación de Sede por medir.** La firma de bloques de Análisis incluye el
  módulo completo de Sede. Medir qué publicaciones invalida un cambio que solo
  afecte a preparar evidencias de Sede.

- **Tablas Excel.** La importación reutiliza el índice del ZIP durante la
  búsqueda de una tabla. Al buscar en la última de 500 hojas sintéticas, la
  mediana de ocho pares pasó de 14,58 a 7,14 ms. Con diez hojas rondó 0,5 ms.

- **Huella del Stock manual.** La revisión comprueba la huella de carga al
  comenzar y al terminar de leer el archivo. Con 1.001 filas sintéticas se
  conservaron las dos lecturas SHA y el mismo informe cuando el archivo seguía
  intacto. Sustituir el libro durante la lectura dejó el trabajo fallido aunque
  el nuevo libro tuviera el mismo número de filas.

- **Lectura de ámbitos de Stock en PostgreSQL 17.** En una muestra de
  120.000 filas de producto, el ámbito consultado tenía 1.000 filas. Con
  colación `C`, el prefijo literal conserva el recorrido del índice y
  los 1.023 bloques de búfer. La mediana de cinco consultas pasó de 1,42
  a 2,03 ms. Con ICU `es-PE`, el rango anterior devolvía cero filas. La
  lectura corregida devuelve las 1.000 en 35,18 ms, con recorrido de tabla
  y 1.672 bloques de búfer. La comparación con `substr` devolvió las
  mismas filas en 37,58 ms. Una oportunidad concreta es medir un índice
  compatible con el prefijo literal en instalaciones ICU que publiquen
  muchos ámbitos. La corrección usa las claves almacenadas actualmente.
  Ver [pruebas de lectura de Stock](../../tests/api/test_stock_view.py).

- **Prefijos de Proyección y Ficha en PostgreSQL 17.** El lector conserva
  el padrón exacto al consultar un detalle y usa prefijos literales para
  cada selección publicada. En una tabla con 240.000 filas sintéticas,
  el producto seleccionado tenía 60.000 y el período consultado 120.
  Con colación `C`, ambas lecturas devuelven las 120 filas con un recorrido
  de índice y siete bloques de búfer locales. La mediana pasó de 0,062 a
  0,066 ms. Con ICU `es-PE`, el rango anterior devolvía cero filas. El
  prefijo devuelve las 120 en 14,85 ms, con 1.115 bloques de búfer locales
  y 60.000 filas examinadas dentro del producto. `LIKE` y `substr`
  examinaron las mismas filas y bloques. Los ensayos de ambas colaciones
  incluyen padrones con signos literales y sistemas con el mismo nombre
  de componente. Ver [pruebas de consultas publicadas](../../tests/worker/test_published_projection_queries.py).

- **Análisis por componente.** El total de movimientos recientes usa el
  conteo de salidas calculado por los indicadores de la misma selección. Se
  conserva el límite de 40 movimientos en la lista. Los filtros normalizan
  cada selección una vez. Análisis General y por componente comparten la
  consulta de evolución y el ranking.

- **Recorrido desde el último MP (2026-11-24).** La publicación preventiva
  registra el kilometraje aplicable al último MP también ante un extraordinario
  vencido. El núcleo reutiliza la búsqueda binaria sobre el historial diario que
  ya tiene preparado; Programación y Ficha leen las columnas vigentes sin una
  consulta adicional por padrón. El hito y la diferencia al objetivo siguen
  disponibles para ordenar por atraso y evaluar Alertas y Proyección.
  En la copia 8002/5434 los 309 buses conservaron el estado, el tipo de MP y la
  diferencia al hito de la publicación anterior. Se obtuvo el recorrido para
  219 de los 222 extraordinarios vencidos. La fase de estado tomó 4,25 s, dentro
  de una publicación de unos 10 minutos. Eventos base (73,51 s), Eventos (84,34 s)
  y Sedes (70,62 s) volvieron a prepararse. Queda por contrastar las firmas y
  orígenes de ambas publicaciones para identificar qué trabajo podría reutilizarse
  en cambios que solo amplían los datos del estado preventivo.

- **Salidas recientes (2026-11-23).** Para comparar pocos días de calendario se
  leen cantidades preparadas por publicación, líquido y rango con el índice
  existente, y se consulta el kilometraje del padrón por separado. Los ceros se
  completan en memoria. Esto evita recorrer ventanas de 15.000 km por cada día
  o publicar copias de los hechos. La vista carga el padrón y su serie al entrar
  y consulta la evidencia paginada solo al abrir las salidas del día. Las claves
  de consulta conservan publicación, líquido, padrón y período. En una comprobación
  HTTP de cada plazo con la copia 8002/5434 y 309 buses, la serie de aceite de
  motor tardó 39 ms para 7 días y 32 ms para 14 días. Los totales diarios y
  acumulados del padrón contrastado coincidieron con la evidencia ERP paginada.
  El ranking suma los mismos galones netos por padrón que el comparativo, a
  partir de los días con salidas. La entrada pagina los totales y omite el kilometraje,
  series diarias de comparación y órdenes ERP hasta abrir el detalle pertinente.
  Con los mismos 309 buses, la primera página de 25 puestos de aceite de motor
  para 14 días respondió con 1.943 bytes JSON. La mediana de cinco lecturas HTTP
  locales fue 61 ms. Los tres primeros totales coincidieron con sus comparativos
  y la búsqueda conservó el puesto y el total a 7 y 14 días.

- **Registro en campañas (2026-11-23).** El formulario corto usa los trabajos ya
  definidos en la plantilla. Carga el kilometraje del padrón y deja la vista
  previa de frecuencias por componente para «Ajustar trabajos». El guardado sigue
  usando el mismo resolutor y valida la plantilla y la versión en el servidor.
  La prueba del registro corto verifica el mismo contenido de los trabajos y
  ninguna consulta de vista previa antes de guardar. En la copia 8002 se
  comprobó una campaña de dos trabajos: cero consultas de frecuencia en la
  vista corta y dos al abrir el editor de trabajos.

- **Aplicada el 2026-11-23.** Repeticiones convierte una vez cada volumen a la
  unidad del control general. El mismo valor alimenta la ventana y la referencia.
  Una prueba compara litros y galones en la misma familia y conserva las cantidades
  y unidades originales de la evidencia. Los cinco cambios de configuración se
  agruparon en un solo recálculo preventivo con sus cinco disparadores. Al verificar
  la publicación con 309 buses, coincidieron el volumen, el kilometraje, las fechas
  y el estado de las 1.518 filas individuales ya comparables, y se incorporó una fila
  de Aceite motor. Un caso publicado de Repeticiones combinó cantidades originales
  en litros y mostró el acumulado en galones.
- **Aplicada el 2026-11-23.** El worker filtra en PostgreSQL las cuotas por familia
  desplazadas por un control general, con el mismo corte de vigencia. En la copia
  de 309 buses carga 1 de las 81 filas que antes leía. El conjunto efectivo
  coincide con el del filtro anterior en Python. Catálogo retira cinco variantes de
  formulario sin entradas en navegación y prepara las opciones de familia una vez
  cuando se abre el editor que las necesita.
- **Aplicada el 2026-11-23.** Alertas reutiliza la publicación del mismo lote si
  coincide la firma de sus fuentes, revisiones, umbrales, fechas de vigencia,
  versiones de reglas y día de Lima. Comprueba además la instantánea técnica
  vigente. La solicitud para el lote actual y la publicación con lote fijo
  conservan sus disparadores y su identidad en la cola. La comprobación temprana
  evita leer observaciones, volver a calcular casos o insertar otra publicación.
  En la copia 8002/5434 con 309 buses, el trabajo duplicado pasó de 13,3 s en la
  ejecución de referencia a 0,039 s. El trabajo inicial duró 19,045 s. Ambos
  apuntaron a un solo cálculo y coincidieron las 2.829 alertas y 3.097 filas de
  evidencia con la publicación anterior. Las pruebas verifican que un cambio de
  severidad publica resultados nuevos.
- **Aplicada el 2026-11-23.** Consumo incorpora padrones a partir de los rellenos
  ERP con clasificación inequívoca en la misma pasada que ya prepara las salidas
  netas por unidad. El mínimo de cambio sigue en el reconocimiento de
  mantenimiento. Se versionó solo el producto de hechos de Consumo. En la copia
  con 309 buses, su preparación y guardado duraron 21,62 s. En una familia, la
  muestra de Refrigerante pasó de 6 a 17 padrones comparables y volvió a tener
  promedio familiar. Se comprobó una salida neta que cuenta como consumo y sigue
  por debajo del mínimo de cambio. Ver [DEC-092](092-liquid-missing-km.md).
- **Aplicada el 2026-11-23.** Consumo forma el conjunto de padrones a partir
  de la flota y los controles de líquidos. La firma del producto prescinde de la
  ficha como entrada. El lector obtiene el cero de una ventana sin salidas
  atribuibles usando los hechos dispersos, sin generar movimientos sintéticos.
  En la copia local, los cinco líquidos pasaron a tener 309 padrones comparables
  y los cinco casos antes omitidos mostraron 0 GLN sin filas de evidencia. La
  preparación y el guardado del producto tardaron 17,07 s. Ver
  [DEC-092](092-liquid-missing-km.md#padrones-sin-salidas-del-líquido).
- **Aplicada el 2026-11-23.** El orden de menor consumo se aplica a las filas
  comparables ya preparadas, después de los filtros y antes de paginar. El
  orden pertenece a la consulta del ranking y conserva la misma ventana,
  referencias y publicación. Así la interfaz puede mostrar los ceros válidos
  sin descargar todas las páginas ni volver a calcular el producto.
- **Aplicada el 2026-11-23.** Consumo y Alertas comparten la referencia
  familiar desde cuatro buses comparables en total. El promedio excluye
  el padrón consultado y Flota conserva el tamaño de muestra configurado.
  La versión nueva de la ventana separa la caché anterior y reutiliza
  los hechos diarios. Se verificaron los cinco líquidos en familias de
  cuatro y cinco buses y el rechazo de una familia de dos.
- **Aplicada el 2026-11-24.** El histórico de Líquidos distingue los meses sin
  recorrido usando la misma pasada que delimita los últimos 15.000 km. Si el
  corte alcanza la distancia dentro del mes, hay recorrido. Si la pasada cruza
  todo el mes sin distancia positiva ni lecturas inválidas, el mes puede
  mostrarse con 0. La marca viaja en la consulta existente y evita otra lectura
  de kilómetros por mes o por padrón. La cantidad y los promedios de la
  ventana publicada conservan sus valores.
- **Aplicada el 2026-11-24.** El ranking de 15.000 km usa el último día
  con recorrido positivo válido detectado en esa misma pasada. Aplica el
  filtro de actividad antes de los puestos, conteos y páginas y conserva
  la muestra original para los promedios publicados. No consulta otra
  serie de kilómetros ni ejecuta lecturas por bus.

- **Aplicada el 2026-11-26.** La corrección agrupada de Componentes conserva
  las políticas familiares de consumo cuando el formulario omite la lista. Si
  el nombre permanece y no se envían versiones, evita la consulta con bloqueo.
  En el guardado HTTP de una agrupación sintética con un cupo activo en SQLite,
  las consultas a la tabla de políticas bajaron de 2 `SELECT` y 1 `UPDATE` a
  1 `SELECT` de respuesta. Con versiones vigentes y la lista omitida, ejecuta
  2 `SELECT` y prescinde de escrituras de consumo. Una versión desactualizada
  devuelve 409 y revierte la edición. La lista vacía explícita conserva la baja
  y el incremento de versión. En el renombre con lista omitida se reutiliza la
  fila de cada política vigente y se audita su cambio de nombre y versión. Para
  un cupo, el renombre ejecuta 3 `SELECT` y 1 `UPDATE` sobre la tabla de políticas,
  el mismo conteo de la lista explícita. La detección de una clave de destino
  ya ocupada devuelve 409 tras 2 `SELECT` y evita las escrituras de consumo.

### Capacidad y retención de pruebas (2026-11-20)

- **Aplicada.** Se retiró el esquema aislado del benchmark de 309 buses. Los
  informes y las fuentes de referencia siguen disponibles. La base pasó de 95,17
  a 82,29 GiB sin reconstruir tablas y conservó los conteos de publicaciones de
  `public`. La política verifica procedencia, dependencias y conexiones antes de
  retirar cada copia. Los probes reservan espacio antes de restaurar y mantienen
  los archivos de exportación de prueba en una carpeta temporal. El comando local
  de pytest mantiene sus temporales separados de los de otros proyectos. Ver
  [retención local](../retencion-local.md).
- **Aplicada el 2026-11-22.** Se retiraron seis copias de prueba detenidas y las
  carpetas expandidas de Oficina 1.0.0, 1.1.1 y 1.2.0. Los archivos de los paquetes
  coincidían por SHA-256 con sus ZIP y los XLSX de prueba con las fuentes conservadas.
  Se guardaron los informes y logs de los probes. C: pasó de 52,32 a 64,18 GiB libres
  entre el inicio de la eliminación y su verificación. Se trabajó sobre archivos
  regulares en rutas verificadas y se retiraron los directorios una vez vacíos.

### Operación masiva de Componentes (2026-12-01)

- Desasociar todos los códigos valida el grupo una sola vez, aplica las
  clasificaciones en una transacción y encola un conjunto de recálculos por
  componente. La escritura devuelve el total aplicado y el cliente actualiza
  las consultas visibles. Las correcciones de clasificación se coordinan con
  un bloqueo transaccional de PostgreSQL desde la validación hasta el guardado.

### Filtros de Vida histórica (2026-12-01)

- Las comparaciones por componente reutilizan los resúmenes publicados y
  omiten las opciones de selección en sus consultas. El detalle obtiene
  descripciones del resumen ERP del lote o del Maestro, en una consulta por
  conjunto de códigos. La selección de varios códigos lee intervalos del
  componente y sistema exactos y limita la consulta a los códigos elegidos.

### Acceso de oficina (2026-12-02)

- El formulario conserva una referencia de intento pendiente además del estado
  visible. Un doble clic inmediato envía una sola solicitud de autenticación,
  evitando repetir innecesariamente la verificación de contraseña. Al resolver
  la solicitud se habilita de nuevo el botón y se distingue un rechazo 401 del
  estado inicial. La prueba de navegador comprueba el conteo y el mensaje sin
  usar cuentas ni datos de oficina.

### Selector de contenido del Panel de análisis (2026-12-07)

- El detalle de la selección usa el catálogo y las reglas de compatibilidad
  locales. Las seis variantes de Mayor número de salidas comparten una fila
  de selección y cada variante conserva su lector, que se activa al aplicar.
  La miniatura usa ejemplos locales y no añade solicitudes. El borrador vacío
  no monta lectores de tarjetas hasta añadir contenido. Al retirar la paleta
  lateral, el catálogo solo se recorre al abrir el selector.
  Las explicaciones de las opciones viajan con el selector diferido y se
  consultan por ID únicamente para el detalle seleccionado.

### Oportunidades pendientes

- **Caché de tarjeta y Sede en Análisis.** `analysis_panel.card` atiende
  `GET /analisis/panel/tarjeta` y `routes.analysis.site_options` atiende
  `GET /analisis/sedes`. Ambos lectores usan `cached_publication_read` y
  devuelven un diccionario con la clave `calculation_id`. El decorador
  comprueba ese identificador como atributo y ambas lecturas vuelven a
  ejecutar sus consultas. En SQLite sintético, dos solicitudes idénticas
  ejecutaron 4 consultas cada una para la tarjeta histórica y 3 cada una
  para Sede. El resumen tipado registró una carga de caché con 9 consultas
  y un acierto posterior con 2. Evaluar que el decorador acepte la clave
  del diccionario cuando coincide con la publicación solicitada y conserve
  la copia profunda al guardar y recuperar. Una referencia mutable
  compartida permitiría que una respuesta altere las siguientes.
- **Historial de Stock del formato anterior.** `public.published_query_data` ocupa
  62,91 GiB, incluidos 10,19 GiB de su clave primaria. Las diez publicaciones
  antiguas registran 48.944.873 filas en conjunto. En una muestra física del 0,10%,
  representaron el 81,6% del tamaño de las tuplas muestreadas, equivalente a unos
  43 GiB del heap por extrapolación. Es una estimación del espacio ocupado, no del
  ahorro. En una publicación antigua coincidieron 1.536 de 1.536 filas en tres
  tramos de posiciones del horizonte de 30 días entre dos ámbitos.
  Las dos publicaciones recientes ya separan `stock-review-global` y registran
  335.948 filas cada una, frente a 6.334.616 en las dos anteriores más grandes.
  La intervención pendiente es compactar el historial, conservando los IDs y
  referencias del lector. Validar todas las filas por publicación, horizonte y
  ámbito, incluidos orden y paginación, antes de sustituir o archivar datos.
  Medir por separado el espacio reutilizable de PostgreSQL y el devuelto al host.
- **Contraste de almacenamiento de Stock del 2026-11-30.** La tabla principal
  y sus índices ocupan 63,58 GiB de 84,72 GiB de la base. En las tres ventanas
  de la mayor publicación antigua, coincidieron 5.998.668 revisiones globales
  repetidas con su equivalente del ámbito general. Las tuplas sumaron
  5,13 GiB. Validar las otras publicaciones y medir una restauración compactada
  antes de aplicar el cambio. En «Por revisar», separar las ramas de revisión
  local y global y acotar sus claves aprovechó el índice actual. Tres consultas
  conservaron conteo, contenido y orden. La validación de Windows se describe
  en la entrada siguiente. Queda pendiente el contraste bajo carga comparable.
  Ver [auditoría de almacenamiento](../reviews/storage-audit-2026-11-30.md).
- **Lectura de Stock y copia compactada.** «Por revisar» combina las ramas
  local y global con `UNION ALL` y acota el índice por los ordinales que
  genera Stock. Mantiene el filtro exacto de prefijo, el orden y las páginas.
  En la copia, el verificador compartió únicamente los bloques globales con
  JSON y ordinales idénticos en todos los ámbitos de cada horizonte. Conservó
  los resultados locales, las publicaciones y sus referencias. La prueba
  encontró 46.288.047 copias idénticas en los 30 horizontes de diez publicaciones.
  PostgreSQL 17 en Windows (`Spanish_Spain.1252`) restauró 69 tablas y reconstruyó
  sus índices y restricciones. El tamaño lógico bajó de 84,72 a 33,01 GiB.
  `alembic check` pasó y coincidieron las huellas de 270 páginas de Stock y
  de las necesidades calculadas para los tres horizontes del corte reciente.
  En tres pares alternados, las medianas de carga de entradas y cálculo de
  necesidades fueron 11,83 s en Docker y 13,92 s en PostgreSQL nativo de
  Windows con la copia de pruebas comprimida por NTFS. Ambas pruebas usaron
  el mismo código de cálculo. Queda pendiente medir el recálculo completo en
  un entorno comparable. El instalador actualiza las estadísticas tras la
  restauración inicial.
  Ver [instalación 1.3.1](../deployment/INSTALAR-1.3.1.md).
- **Reserva de disco para operación de oficina.** El ensayo nativo en Windows
  con 309 buses y las fuentes reales de KM y Salidas registró picos adicionales
  de 2,76 GiB para importar, recalcular y publicar el flujo diario y de 1,93 GiB
  para repetir el recálculo completo. En secuencia, el pico adicional fue
  4,54 GiB. Coincidieron estado de buses, Vida histórica, Proyección y Alertas
  MP en los grupos comprobados. Stock reutilizó la cobertura diaria. En 1.3.2,
  el worker y la entrada de oficina aplican 16 GiB libres antes de tomar trabajo.
  El actualizador conserva la estimación de mantenimiento. Queda validar el
  historial completo en la laptop de destino y registrar los recálculos del
  mismo lote en la previsión de crecimiento.
  Ver [ensayo de capacidad](../reviews/storage-audit-2026-11-30.md#reserva-para-importar-y-recalcular-en-oficina).
- **Publicación de Vida histórica.** La escritura tomó entre 35,36 y 41,18 s
  tras ordenar solo las claves, una reducción entre 4,9 % y 5,4 % en ensayos pareados.
  Para ahorrar la copia de 250.586 de 267.999 intervalos por referencia,
  evaluar el costo de resolver el origen al leer y conservar la identidad
  con la que se enlaza Sede. Ver [perfil de publicación](#publicación-de-vida-histórica).
- **Confirmación de Salidas y KM.** COPY de texto conserva el menor tiempo medido.
  Los índices añadieron 1,29 s en el ensayo de tablas temporales. Si se retoma
  esta etapa, perfilar la escritura con WAL y claves foráneas activas para
  explicar el resto del costo en el flujo real. Ver [contraste de KM](#contraste-de-escritura-de-km).
- **Eventos base.** El perfil refinado atribuyó el costo a las huellas y dejó
  0,69 s sin atribuir después de optimizarlas. La conciliación todavía insumió
  16,11 s, incluidos 5,70 s al decodificar su caché anterior. Perfilar ese
  costo por separado antes de cambiar el formato de conciliación. Ver
  [perfil de huellas](#huellas-de-eventos-base).
- **Análisis y Sede.** La publicación con COPY directo conserva las identidades
  que esperan los lectores. Una referencia parcial en Análisis requeriría
  resolver los bloques de distintos orígenes en agregaciones, detalles, Alertas
  y Stock, y preservar el vínculo con la atribución. Antes de adoptarla,
  comparar el ahorro de escritura con el costo de esas lecturas. Ver
  [ensayo de publicación](#publicación-de-análisis-y-sede).

## Operación

Migraciones aditivas 0024–0027. La preparación de datos es un comando idempotente del
worker, separado de Alembic: `uv run python -m allin_worker.main prepare-queries`.
Los modelos de consulta y resultados anteriores se conservan. No hay borrado de auditoría,
archivo histórico ni modificaciones de Excel.

Los engines de sondeo se reutilizan por proceso. El estado pequeño de publicaciones
reemplaza el sondeo de documentos completos. Se mantienen cancelación, concurrencia
optimista y ausencia de reintentos automáticos de escrituras inciertas.

La aplicación integrada incorpora gzip, políticas explícitas de caché y Server-Timing.
Las métricas omiten SQL, parámetros, rutas concretas de vehículos y documentos. Los logs
de acceso completos de Uvicorn se desactivan en el supervisor local. PostgreSQL de esta
copia habilita pg_stat_statements, sin modificar la otra instalación.

`prepare_app.ps1` prepara dependencias, esquema y build; `start_app.ps1` reutiliza esa
preparación cuando coinciden las huellas de contenido y esquema. Los archivos de estado,
capturas, mediciones e informes con datos reales permanecen en `data/local`, fuera de Git.

## Verificación

Pruebas de equivalencia, paginación, fuentes corruptas, versiones, agrupación y recuperación;
comparación completa/reutilizada y smoke de los cinco módulos. Los presupuestos de tiempo
se comprueban en un equipo controlado; las pruebas ordinarias verifican estructura y bytes.
`tests/worker/test_partial_recalculation.py` ejecuta ambos cambios individualmente,
primero por la cola y después con recálculo completo sobre cada configuración.
Compara productos y consultas publicadas, incluyendo atribución y evidencia por sede.

Comprobación del 17 de noviembre de 2026 con 28 buses y 36 600 filas de Salidas
en un esquema aislado de PostgreSQL. Primero se corrió cada cambio parcial y luego
cada configuración con `--full`. Coincidieron los 36 conjuntos de resultados por
comparación. Con la base preparada, Activo en Ficha tomó 16,87 s frente a 123,68 s
del completo. Cantidad mínima tomó 63,52 s frente a 128,16 s. Los tiempos excluyen
cola y verificación. El informe queda en `data/local/partial-recalculation-20261117.json`.

El 18 de noviembre se repitió la comparación de 36 conjuntos con la misma muestra.
El cambio de mínimo reutilizó la demanda histórica incluso al variar la proyección.
Tomó 45,31 s frente a 101,78 s del completo. Activo en Ficha tomó 8,95 s frente
a 109,45 s. Son tiempos de esa ejecución, excluida la cola. Una prueba separada
cambia la cantidad planificada de 2 a 7 y compara las filas de la demanda
actualizada con las del completo. Evidencia en `data/local/demand-performance-verification/`.

Con la reutilización de Vida histórica, el mismo cambio de mínimo duró 19,22 s
frente a 92,51 s del completo. Coincidieron los 36 conjuntos, incluidos los
25.446 intervalos. Preparar la firma, resolver el historial y preparar sedes
sumó 2,43 s en el parcial. Al retirar una salida intermedia en la prueba del
worker, los dos intervalos anteriores se unieron y la evidencia conservó las
sedes de ambos extremos. Evidencia en `data/local/historical-reuse-verification/`.

La reversión de una pantalla puede utilizar los adaptadores anteriores, conservando
el backend que resuelve referencias de productos. Un backend anterior a DEC-068 no
puede leer publicaciones reutilizadas y no constituye una reversión segura. Consultar
el [informe de implementación](../reviews/performance-optimization-2026-10-22.md).

### Verificación integral con 309 buses

En el esquema aislado de la copia 8002/5434 se ejecutó el recálculo completo
y se repitió el mismo lote por la ruta normal con caché. La comprobación de
fuentes del recálculo completo coincidió con las huellas de Salidas y KM del
lote importado. Se compararon las publicaciones efectivas resolviendo sus
referencias y traduciendo los identificadores de fila a su contenido.

Coincidieron los 38 grupos de resultados y evidencia, con 3.209.005 registros
entre tablas y consultas preparadas. La comparación cubrió Ficha y MP,
Análisis, Repeticiones, Vida histórica, Líquidos, Proyección, Demanda
histórica, Alertas MP y Sede. También se comprobó el orden publicado de
los 373.025 movimientos y los 267.999 intervalos. El ensayo con caché usó
las mismas entradas y comprobó su reutilización. Las pruebas de recálculo
parcial del worker contrastan además ediciones individuales con el modo
completo. Evidencia privada en `verify-all-calculations-309.json`.

Los 11.638 cambios planificados de MP del lote archivado coincidieron con
el generador de Excel al aplicar las clasificaciones operativas guardadas.
Estas explicaron las diferencias de componente y sistema en 18 paquetes.
Evidencia privada en `verify-legacy-next-mp-309.json`.

Stock recibió la misma huella de entrada de ambos recálculos. La escritura
nueva generó 335.948 registros y la segunda asociación reutilizó esa
cobertura. El contraste independiente con la cobertura archivada verificó
30 páginas de revisión y las filas de inventario, posiciones, necesidades,
productos y alternativas. Se revirtieron las escrituras de la prueba
integral. Evidencia privada en `verify-all-calculations-309.json` y
`verify-archived-stock.log`.

### Referencia de la copia 8002/5434 con 309 buses

Ensayos del 18 y 19 de noviembre de 2026 en un esquema aislado de PostgreSQL.
Cada fila corresponde a su propio alcance y versión de referencia. Los tiempos
son segundos de ese ensayo. Hay fases anidadas y cambios sucesivos, así que
para obtener un tiempo de punta a punta hace falta medir el flujo completo.

| Bloque medido | Antes (s) | Después (s) | Informe local |
|---|---:|---:|---|
| Cambio de regla de Líquidos con el mismo lote, recálculo | 1.396,97 | 160,03 | `results.json` |
| Confirmación de Salidas y KM hasta iniciar el cálculo | 278,52 | 247,72 | `results.json` |
| Confirmación de Salidas y KM hasta publicar, primera medición conjunta | 1.657,46 | 1.921,54 | `results.json` |
| Publicación de movimientos y atribuciones, flujo original a escritura masiva | 334,86 | 54,04 | `optimization-daily-blocks.json`, `optimization-publication-blocks.json` |
| Preparación de Sede, ensayo de copia y escritura de evidencia | 85,46 | 52,85 | `optimization-next-blocks.json` |
| Cálculo de Repeticiones con reutilización por padrón | 37,77 | 20,03 | `optimization-next-blocks.json` |
| Vida histórica, cálculo e índice con bloques por cadena | 80,06 | 52,27 | `optimization-publication-blocks.json` |
| Vida histórica, escritura de intervalos y resúmenes | 57,49 | 41,87 | `optimization-next-blocks.json` |
| Eventos, separación de Eventos base y serie de KM por padrón | 180,08 | 121,99 | `optimization-event-analysis-20261119.json` |
| Análisis, índice de Salidas compartido con Eventos | 147,37 | 135,79 | `optimization-event-analysis-20261119.json` |
| Ajuste de mínimos de Eventos y su artefacto, excluida la fase base | 56,39 | 11,02 | `optimization-analysis-minimums-20261119.json` |
| Análisis, eliminación de la segunda codificación del producto | 140,27 | 104,91 | `optimization-analysis-minimums-20261119.json` |
| Análisis neto con bloques por padrón | 103,47 | 46,17 | `optimization-net-blocks-events-profile-20261119.json` |
| Demanda histórica, cálculo aislado, mediana de dos ejecuciones por versión | 36,89 | 24,07 | `profile-historical-demand-calculation-309.json` |
| Demanda histórica, escritura con filas preparadas | 22,78 | 11,49 | `optimization-demand-liquid-write-20261119.json` |
| Consumo de líquidos, escritura con filas preparadas | 42,53 | 21,35 | `optimization-demand-liquid-write-20261119.json` |
| Eventos base, codificación y compresión de artefactos | 28,25 | 7,62 | `optimization-event-artifact-codec-20261119.json` |
| Eventos base, guardado de artefactos | 0,92 | 0,72 | `optimization-event-artifact-codec-20261119.json` |
| Eventos base, suma de codificación, compresión y guardado | 29,16 | 8,34 | `optimization-event-artifact-codec-20261119.json` |
| Stock, preparación de cobertura nueva | 983,73 | 53,25 | `optimization-stock.json` |

La revisión de Salidas y KM abrió las dos tablas seleccionadas y tomó 171,71 s.
La primera medición conjunta redujo la lectura de KM de 309 consultas a una.
La asociación posterior de una cobertura de Stock equivalente tomó 0,032 s.
En el último ensayo de Eventos base se reutilizaron 95 referencias de evidencia,
se codificaron 214 bloques nuevos de evidencia y 309 series de KM, y se restauró
el contexto completo con igualdad exacta en ambas versiones. La preparación y
la comprobación quedaron fuera del cronómetro. Se verificó la reversión de las
escrituras del ensayo. El ensayo intermedio con COPY binario a una tabla temporal
midió 1,06 s y 1,08 s de guardado, respectivamente. Esta referencia permite distinguir
el ahorro de codificación del ahorro de la inserción binaria directa.

Los informes y scripts reproducibles de esta ronda están bajo
`data/local/performance-309-20261118/`, excluido de Git. La serie conjunta inicial
de `results.json` precede las mediciones aisladas posteriores. Conservar una
referencia comparable cuando se actualice esta tabla y registrar la comprobación
de equivalencia junto a cada resultado nuevo.

### Perfil de confirmación diaria de Salidas y KM

Medición del 19 de noviembre de 2026 con los mismos 309 buses y los mismos archivos,
filas revisadas y lote anterior del ensayo de referencia. Se reprodujo la confirmación
en PostgreSQL 5434, en un esquema temporal de la copia 8002/5434, con las transacciones
del importador. El reloj empezó al tomar el trabajo confirmado y se detuvo en el
punto de llamada al recálculo. La revisión inicial, la espera en cola y la comparación
de resultados quedaron fuera. Es una ejecución instrumentada para localizar costos.

| Tramo | Segundos | Porcentaje del total |
|---|---:|---:|
| Inserciones de Salidas y KM | 97,23 | 74,5 % |
| Preparación del resumen ERP | 15,67 | 12,0 % |
| Lectura y decodificación de filas preparadas | 7,94 | 6,1 % |
| Construcción de filas crudas y normalización | 4,71 | 3,6 % |
| Copia de fuentes heredadas | 0,25 | 0,2 % |
| Verificación de manifiestos y archivos preparados de filas | 0,12 | 0,1 % |
| Resto del tramo y costo de instrumentación | 4,64 | 3,6 % |
| **Total** | **130,56** | **100 %** |

**Escritura de fuentes modificadas.** Se hicieron 1.772 ejecuciones de INSERT por
lotes de hasta 1.000 filas. KM ocupó 76,77 s, de los cuales 39,84 s fueron para
671.937 filas crudas y 36,93 s para sus lecturas normalizadas. Salidas ocupó
20,46 s para 427.234 filas crudas. El reloj de inserción incluye adaptación de
parámetros, envío y ejecución en PostgreSQL. El siguiente contraste es medir
COPY y los INSERT actuales sobre los mismos datos, conservando la fila de origen,
los tipos, los duplicados y la reversión si falla el lote.

**Lectura para el resumen ERP.** De 6.038 códigos se reutilizaron 5.738. La lectura
y entrega a Python de 128.532 filas de los códigos afectados consumió 14,31 de
los 15,67 s del resumen. Recuperar únicamente las filas afectadas ya evita leer
el resto de Salidas. Conviene comparar una lectura por conjunto y una proyección
con solo los campos que usa el resumen, midiendo consultas y datos transferidos
y verificando conteos, descripciones y primera fila de origen.

El worker consumió ambos preparados y abrió cero tablas de Excel durante la
confirmación. Se verificaron las 1.107.079 filas crudas, las filas normalizadas
y los resúmenes ERP contra el lote de referencia. El lote de prueba quedó en
`staged`, no se inició el recálculo y se eliminó el esquema temporal.
El detalle y la reproducción privada están en `profile-daily-import-309.json`
y `profile-daily-import-309.py` dentro del directorio de esta ronda.

### Optimización de la confirmación diaria

Se repitió el mismo tramo con los archivos preparados, el lote anterior y los 309
buses del perfil. COPY directo a las tablas de destino reduce las llamadas de
inserción de 1.772 a 179. Los lotes de hasta 10.000 filas permiten alternar la
escritura cruda y normalizada de KM durante el mismo recorrido, con memoria
acotada y una transacción común. Se conserva la numeración de origen y se comprobó
que un duplicado revierte también las escrituras previas del tramo transaccional
afectado.

Para el resumen ERP, PostgreSQL recibe los números de fila afectados como un
solo parámetro de arreglo. La consulta devuelve el código, la descripción y la
fecha con sus tipos JSON y conserva el orden por número de fila. Esto evita
repetir la consulta por grupos de 1.000 y transferir datos que el resumen no
consume. Cuando hace falta reconstruir las huellas, se lee el JSON completo para
incluir también las columnas ajenas al resumen. Las consultas SELECT dentro de
la preparación ERP pasaron de 133 a 5, incluidas las consultas de control.

| Tramo | Antes (s) | Después (s) |
|---|---:|---:|
| Escritura de Salidas y KM | 97,23 | 39,17 |
| Escritura de KM, incluida en la fila anterior | 76,77 | 28,10 |
| Preparación del resumen ERP | 15,67 | 2,96 |
| Lectura de filas ERP, incluida en la fila anterior | 14,31 | 1,85 |
| **Confirmación hasta el recálculo** | **130,56** | **55,99** |

La confirmación se redujo un 57,1 %. Las 1.107.079 filas crudas, las filas
normalizadas, las huellas y los resúmenes ERP coincidieron con la referencia.
El ensayo terminó en `staged` y se eliminó el esquema temporal. El registro
privado está en `profile-optimized-daily-import-309.json`, con reproducción en
`profile-optimized-daily-import-309.py`.

### Huellas de Eventos base

Con los mismos 309 buses y la misma referencia preparada, se midió solo Eventos
base con el formato compacto vigente en ambas variantes. Se cronometraron
la preparación del índice y las huellas de Salidas, las huellas del prefijo
de KM, la serialización del ámbito, las lecturas, la conciliación y la
recomposición del contexto.

| Tramo | Antes (s) | Después (s) |
|---|---:|---:|
| Huellas de Salidas | 11,43 | 10,12 |
| Huellas de prefijos de KM | 4,74 | 1,17 |
| Preparación total de huellas | 16,64 | 11,79 |
| **Eventos base completo** | **88,60** | **82,37** |

La ruta rápida de KM emite la misma fecha ISO, representación de la distancia
finita y fila de origen que la codificación canónica. Los demás valores usan el
codificador compartido con las mismas opciones. Se conservaron 95 padrones y se
reconstruyeron 214 en ambas variantes. Los contextos resultantes coincidieron con
el archivado, y se verificó la reversión de las escrituras de prueba.
Evidencia en `profile-events-fingerprints-309.json`.

### Publicación de Análisis y Sede

Se midieron dos tramos por separado con los mismos 309 buses y resultados
preparados. En Análisis se mantiene la materialización porque los lectores
consultan el lote de publicación y enlazan atribuciones por el identificador
del movimiento. Reservar esos identificadores permite cargar directamente los
movimientos nuevos y luego sus atribuciones. La copia de padrones usa un mapa
estrecho de identificadores y conserva la procedencia. En Sede se limita el
emparejamiento a los padrones conservados en ambos orígenes y se cargan en
conjunto la evidencia nueva y sus membresías mediante COPY directo.

| Tramo | Antes (s) | Después (s) |
|---|---:|---:|
| Publicación de movimientos y atribuciones de Análisis | 41,96 | 41,31 |
| Preparación y publicación de Sede | 55,27 | 33,89 |
| Identificación y copia de evidencia de Sede, incluido en la fila anterior | 17,87 | 7,30 |

En Análisis la diferencia total fue pequeña y el tramo de copiar movimientos
conservados quedó cerca de 13,8 s. La eliminación de las tablas intermedias
simplifica la escritura manteniendo los lectores existentes. Coincidieron el
orden y los valores de 373.025 movimientos, sus 373.026 atribuciones, la
evidencia de Sede y todas sus membresías. La comparación usó una base de firmas
preparada para conservar los mismos 95 padrones en ambas variantes.
Evidencia en `profile-publication-direct-309.json`.

### Contraste de escritura de KM

Se probaron tres formas de transmitir las filas crudas y normalizadas del mismo
lote. COPY de texto tomó 28,10 s en la escritura de KM, el binario 28,53 s y
el CSV preparado 39,66 s. Preparar el CSV consumió 9,96 s del total de esa
variante. Las tres conservaron el contenido del lote. Dado que los cambios
de formato no mostraron ahorro, la importación conserva COPY de texto.

También se compararon tablas temporales con los índices de destino y sin
ellos, con las mismas 671.937 filas de cada tabla. Este ensayo acota el
efecto de los índices en esa carga. Las tablas temporales tienen condiciones
distintas de WAL y claves foráneas respecto del destino permanente.

| Escritura de KM en tablas temporales | Con índices (s) | Sin índices (s) |
|---|---:|---:|
| Filas crudas | 3,48 | 3,24 |
| Lecturas normalizadas | 2,93 | 1,87 |
| **Total** | **6,41** | **5,12** |

Se verificó la equivalencia en ambas variantes de tablas temporales y se
revirtieron las escrituras de todos los ensayos. Evidencia privada en
`profile-optimized-daily-import-309.json`, `profile-binary-copy-daily-import-309.json`,
`profile-buffered-copy-daily-import-309.json` y `profile-copy-km-indexes-309.json`.

Las [oportunidades pendientes](#oportunidades-pendientes) recogen los tramos de esta
copia que requieren otro perfil.

### Revisión diaria de Salidas y KM en paralelo

Se repitió la revisión previa a la confirmación con los mismos 309 buses, el
mismo lote anterior y los dos libros del día. La prueba usó el esquema de
ensayo de PostgreSQL 5434 en solo lectura. Se midió la revisión con el flujo
secuencial y con un prototipo que abre un proceso por libro modificado.
La carga inicial de los archivos y la comprobación de equivalencia quedaron
fuera del cronómetro.

| Orden del ensayo | Secuencial (s) | Dos procesos (s) | Reducción |
|---|---:|---:|---:|
| Secuencial primero | 119,95 | 54,12 | 54,9 % |
| Paralelo primero | 78,80 | 49,92 | 36,7 % |

La lectura de filas XLSX tomó 63,44 s y la preparación de huellas 28,93 s
en la primera referencia secuencial. Cada libro se puede validar y preparar
por separado porque ambos usan la misma base anterior de solo lectura. Se
combinan los informes al terminar ambos, siguiendo el orden habitual de
las fuentes. Así se solapa la parte costosa sin cambiar la validación ni
el formato de los archivos preparados.

En ambas comparaciones coincidieron las 1.099.171 filas preparadas y su
orden, los índices de origen, las huellas del contenido descomprimido y
el informe de revisión. Se verificaron también las huellas individuales
de los archivos comprimidos y se eliminaron los directorios temporales.
Evidencia del prototipo en `profile-daily-review-309.json`,
`profile-daily-review-309-reverse.json` y `profile-daily-review-309.py`.

En la ruta integrada del worker, la revisión tomó **79,09 s frente a
124,90 s** en secuencial, una reducción de **36,7 %** en el mismo tramo.
El pico observado al sumar los conjuntos de trabajo de Windows pasó de
245,4 a 439,0 MiB, incluyendo páginas compartidas. Se verificaron dos
procesos, los mismos 309 buses, las 1.099.171 filas preparadas, los índices
y el informe completo. Los ensayos se ejecutaron en solo lectura y sus
directorios temporales se eliminaron.

Cada intento prepara en una carpeta temporal propia. Los preparados
pasan a la carpeta del trabajo tras completar las dos revisiones, antes
de que el worker pueda marcarlo listo. Se verificó que un libro dañado
impida publicar los preparados del intento y que un fallo del grupo de procesos
permita repetir la revisión en modo secuencial. La ruta secuencial
atiende las cargas con un solo libro modificado o con otras fuentes
pendientes de revisar. Evidencia en `profile-integrated-daily-review-309.json`.

### Cálculo de Demanda histórica

Se usó el mismo lote archivado de 309 buses en la copia 8002/5434, con corte
al 17 de noviembre de 2026. El worker preparó las entradas una vez y cada
ejecución partió del mismo estado de elecciones de repuesto. El reloj cubrió
solo `build_historical_demand` y excluyó la preparación, la escritura de
Demanda histórica y las comprobaciones.

| Orden del ensayo | Antes (s) | Después (s) | Reducción |
|---|---:|---:|---:|
| Referencia primero | 33,98 | 24,06 | 29,2 % |
| Variante optimizada primero | 39,80 | 24,08 | 39,5 % |

En las cuatro ejecuciones coincidieron las 326.760 filas y los 19.245 eventos
de evidencia con el producto archivado, incluidos el orden, las cantidades,
los motivos y las referencias de MP. Se comprobó la reversión de la ejecución
de prueba en el esquema aislado. Evidencia privada en
`profile-historical-demand-calculation-309.json` y
`profile-historical-demand-calculation-309.py`.

### Huellas de Vida histórica

Las publicaciones previas al índice por cadena pueden conservar un artefacto
`historical` con un marcador JSON nulo. Cuando cambia la firma y se requiere
un recálculo, ese marcador deja la caché de cadenas vacía y el worker la
reconstruye a partir de las entradas fijadas. Así se pueden actualizar lotes
ya publicados con ese formato y abrir sus publicaciones anteriores.

Un bloque de cadena dañado se reconstruye a partir de las mismas entradas y
conserva su origen publicado. En SQLite sintético, el camino parcial con
bloques sanos mantuvo las firmas, cuatro `SELECT` y dos `INSERT` de artefactos.
Con el bloque dañado, el parcial coincidió con el cálculo completo y añadió
un solo `UPDATE` de reparación. El ensayo aislado con 8.192 intervalos conservó
los bytes comprimidos y un pico mediano de memoria Python de 15,08 MB. Las
medianas de decodificación de 69,43 y 67,44 ms quedaron dentro de la dispersión
de siete pares de mediciones.

Se reprodujo la generación de la huella de fase con un prefijo común y de las
huellas de las 67.925 cadenas sobre los mismos 335.924 eventos de los 309
buses. El ensayo leyó las entradas archivadas de la copia 8002/5434 en una
transacción de solo lectura. El reloj incluyó la codificación y el hash, con
la preparación y la comparación fuera del reloj.

| Orden del ensayo | Codificador actual (s) | Prototipo (s) | Ahorro (s) |
|---|---:|---:|---:|
| Actual primero | 9,96 | 7,31 | 2,65 |
| Prototipo primero | 15,99 | 7,07 | 8,92 |

El prototipo recorre directamente los campos escalares de cada evento y
reutiliza el codificador general para fechas y otros tipos. Conserva las
etiquetas y el orden de la representación canónica. Todas las huellas
coincidieron en los cuatro ensayos. El resultado mide ese tramo aislado.
Evidencia privada en `profile-historical-signatures-309.json` y
`profile-historical-signatures-309.py`.

El codificador integrado se comparó en la fase de cálculo del worker con
los mismos 309 buses. Cada ejecución partió de la misma caché del lote
anterior, generada por el codificador original. La fase cronometrada
incluye la consulta de caché, la reconstrucción y el guardado de artefactos.
La preparación, la publicación de intervalos y la verificación quedaron
fuera del reloj.

| Orden del ensayo | Fase anterior (s) | Fase optimizada (s) | Huella de fase y comparación de cadenas antes (s) | Después (s) |
|---|---:|---:|---:|---:|
| Versión optimizada primero | 40,11 | 38,75 | 10,28 | 10,22 |
| Versión anterior primero | 34,99 | 35,80 | 11,74 | 7,52 |

La mediana del tramo de huellas y cadenas pasó de 11,01 a 8,87 s.
La fase completa fue más rápida en un par y más lenta en el otro.
Coincidieron la firma de fase, el artefacto byte a byte, los 267.999
intervalos en orden y los 940 resúmenes. Se conservaron 67.106 cadenas y se
reconstruyeron 819 en cada ensayo. La versión nueva reutilizó una fase
publicada por el codificador anterior. Se verificaron también la evidencia
y las membresías de Sede para los 267.999 intervalos y se revirtieron las
escrituras del ensayo. Evidencia privada en
`profile-integrated-historical-signatures-309.json` y
`profile-integrated-historical-signatures-309.py`.

### Publicación de Vida histórica

Se usaron las cadenas y los resultados archivados de los 309 buses en
8002/5434. La publicación incluyó 267.999 intervalos, de los cuales 250.586
procedían de 38.911 cadenas conservadas, además de 940 resúmenes y el
marcador. El reloj cubrió la escritura y dejó fuera la preparación de
entradas y la comprobación. La inserción final tomó 35,83 s de los 37,17 s
de la primera referencia, así que el cambio se concentró en esa consulta.

| Orden del ensayo con la configuración habitual | Antes (s) | Después (s) | Reducción |
|---|---:|---:|---:|
| Referencia primero | 37,17 | 35,36 | 4,9 % |
| Variante optimizada primero | 43,52 | 41,18 | 5,4 % |

Ordenar solo las claves de cadena y los identificadores de origen evita que
el ordenamiento cargue los JSON de evidencia. Los identificadores definitivos
se asignan en el mismo orden y cada fila se recupera por su identificador de
origen. Se conserva la materialización porque el detalle, la paginación y
Sede usan esos identificadores en sus consultas. Un contraste con 64 MB
de memoria local para la consulta produjo 39,89 s y 40,95 s. Se conservó
la configuración habitual.

Coincidieron los valores, el orden y los resúmenes del recálculo. También
se reprodujeron las evidencias y membresías por Sede de los 267.999
intervalos. Se revirtieron los ensayos en el esquema aislado. Evidencia
privada en `profile-historical-publication-309.json`,
`profile-historical-publication-reverse-309.json` y
`profile-historical-publication-planner-309.json`.
