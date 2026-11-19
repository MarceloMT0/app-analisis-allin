# Estado de piezas: primer recorrido de Flota

Fecha: 2026-11-04. Entrega local autorizada por el usuario después de los ajustes de
Catálogo. Corresponde a una parte adelantada de la etapa 5 de
[reorganización](../plans/active/app-reorganization.md), que permanece abierta.

## Resultado

`/app/flota/estado-piezas` permite buscar componentes y códigos con el contrato `*`
de DEC-075, filtrar sistemas y recorrer el índice en páginas de 25 elementos. Su
detalle muestra buses, estados publicados, último registro, km recorridos,
porcentaje respecto de la frecuencia y km restantes. Las ausencias son explícitas;
no se inventan porcentajes ni se transforman datos faltantes en cero.

Familia, estado y código filtran los buses. Al consultar un código se separan su
último uso, reemplazo y duración del estado actual del componente. No se calcula
vida de un intervalo antiguo usando una frecuencia actual. La evidencia reutiliza
el detalle de Ficha en modo de consulta, con accesos a la ficha canónica del bus,
Salidas y configuración del componente en Catálogo. La URL conserva publicación,
filtros, página y evidencia, también al volver desde otra área tras recargar.

La vista fija una publicación preventiva hasta una actualización explícita. Si
aparece otra, ofrece cambiar a ella. Los lectores existentes admiten
`calculation_id`; `search_codes=true` amplía la búsqueda del índice. El filtro se
aplica antes de contar y paginar sobre resúmenes y opciones publicados, mediante
una caché acotada. No lee Salidas ERP completas ni consulta una vez por bus.
Las publicaciones anteriores conservan su adaptador. Ver
[DEC-079](../decisions/079-fleet-parts-published-view.md).

## Comprobaciones

- Python: 20 pruebas pertinentes de índice, detalle, búsqueda, contratos y Ficha;
  13 pruebas ajenas al filtro no seleccionadas. Otras 51 pruebas de búsquedas y
  lectores preparados aprobadas. Incluyen publicación antigua/nueva, códigos,
  sistemas exactos, paginación, identidad sin distinguir mayúsculas, ausencia de
  lecturas ERP y ausencia de escrituras. No se ejecutó toda la suite Python.
- Navegador automatizado con datos aislados: 94 pruebas de Catálogo y Ficha
  aprobadas, incluidas ocho del nuevo recorrido. Cubren reemplazo de código,
  ausencia de frecuencia, nueva publicación sin sustituir la visible, error y
  reintento, móvil, retorno validado y página fuera de rango. Un timeout anterior
  de un caso de Catálogo pasó aislado y en la última ejecución completa de estas
  dos suites; no se relajaron sus expectativas.
- Ruff, build de producción, formato web y `git diff --check` aprobados.
  `preparation.py check` confirma la preparación vigente.
- Alembic sin operaciones pendientes; revisión `0039_alert_query_indexes`.
  No hay migraciones nuevas.
- Consulta real en esta copia: 90 componentes accesibles en cuatro páginas,
  sin duplicados; un componente de 283 buses accesible en doce páginas.
  Índice con códigos medido en frío: aproximadamente 203 ms en esta ejecución;
  no se atribuye una mejora de rendimiento frente a una medición anterior.
- Playwright sobre la app integrada: búsqueda de código, paginación, evidencia,
  retorno desde bus y Catálogo después de recargar, publicación fija y revisión
  visual a 1440 y 390 px aprobados, sin desbordamiento de la página. Teclado,
  apertura con Enter, Escape, recuperación del foco y Atrás/Adelante aprobados.
  El recorrido no emitió solicitudes de escritura ni errores JavaScript.
- Comparación PostgreSQL antes/después: huellas de las 39 tablas operativas,
  secuencias y revisión de esquema idénticas; no se crearon trabajos, auditorías,
  cambios de clasificación o frecuencias. La publicación preventiva conservada
  es `d9b036ec-db7a-4839-a404-6ace1c593bb9`.

Evidencias, respuestas, huellas y capturas privadas:
`data/local/fleet-parts-20261104/`, excluido de Git. Solo se operó API/web 8002 y
PostgreSQL 5434, base `allin_analisis`, Compose `appallin-analisis`. Se reinició
el supervisor de esta copia para cargar el código y quedó encendido. Durante
el cierre del proceso anterior, el primer intento de arranque encontró el puerto
todavía ocupado; el siguiente arranque normal fue satisfactorio, sin terminar
procesos ajenos. El favicon 404 preexistente y una consulta interrumpida durante
ese reinicio no forman fallos del recorrido final.

## Límites y continuidad

Esta entrega consulta resultados publicados; no acredita instalación física,
paridad completa con XLSM ni reorganización completa de Flota. El índice contiene
componentes de las fichas publicadas, no todos los productos del Catálogo.
Comparación de críticos, históricos, líquidos, catálogos técnicos y los otros
recorridos pendientes mantienen su alcance anterior. Falta validación de uso con
usuarios nuevos. No se modificaron datos operativos, reglas, cálculos ni fuentes;
no se importó, recalculó, escribió en legacy/XLSM, intervino oficina/otra copia ni
configuró un remoto.

La navegación anterior conserva su consulta y operaciones. El cambio puede
revisarse desde el árbol de trabajo sin restaurar PostgreSQL. No se crearon
commits, etiquetas ni ramas adicionales en esta entrega; se conservaron los
cambios previos de `codex/reorganizacion-app`.

## Ajuste visual aprobado: 2026-11-05

Se implementó la opción 1 elegida por el usuario, sin icono de producto: exceso
o km restantes como cifra principal, recorrido y frecuencia secundarios, último
registro con la descripción del producto destacada y el código debajo. Todos los
productos de un registro múltiple se identifican por separado; una descripción
ausente se declara sin sustituirla por el nombre del componente. La consulta de un
código exacto también destaca la descripción y conserva la evidencia del reemplazo.
La referencia no se repite en un porcentaje ni en otra tarjeta. La ausencia de
frecuencia, recorrido o cambio se mantiene explícita. Las intervenciones manuales,
motivos de revisión y observaciones conservan su significado publicado.

El bloque de salidas bajo mínimo desaparece cuando está vacío; con contenido se
abre bajo demanda y conserva paginación, errores y reintento. Los accesos al bus,
historial y configuración mantienen su contexto. La Ficha anterior conserva sus
formularios y presentación. Solo cambian componentes React, estilos, pruebas y
documentación; no se modifican API, esquema, cálculos ni datos operativos.

Comprobaciones de este ajuste: 30 pruebas web de Ficha y Estado de piezas aprobadas,
incluidos exceso, varios productos, descripción ausente, intervención, datos
faltantes, móvil, navegación y teclado. Build, formato, Ruff y Alembic aprobados;
revisión `0039_alert_query_indexes`, sin diferencias. Se revisó la app real a
1440×1000 y 390×844: descripción real, ausencia del bloque vacío, acciones, cierre
por Escape y ausencia de desbordamiento. Un ensayo adicional con respuestas
aisladas en el navegador verificó contenido no vacío, paginación y error/reintento.
No se emitieron escrituras en el recorrido real. Preparación registrada y app
disponible en 8002. No se ejecutó la suite Python para este cambio de presentación.

Capturas, código anterior y registros de comprobación privados:
`data/local/parts-evidence-20261105/`, excluido de Git. La etapa 5 mantiene su alcance
parcial; este ajuste no completa otros recorridos de Flota.

### Apertura desde toda la fila: 2026-11-05

Por solicitud del usuario, todas las columnas de la fila de bus abren el detalle,
incluido el padrón. Se retira «Ver evidencia» y su columna. La descripción de cada
producto del registro aparece destacada, con código, fecha y OT secundarios. Un uso
histórico de otro código también muestra su descripción. Se mantienen la tabla
semántica, filtros y páginas; el padrón ofrece apertura con Enter/Espacio y recibe
el foco tras Escape. El enlace a la ficha del bus queda en el detalle y conserva
el regreso, incluida la evidencia abierta, después de recargar.

31 pruebas web de Ficha/Estado de piezas aprobadas. El recorrido nuevo comprueba
las seis celdas, teclado, foco, URL y recarga; las anteriores cubren código reemplazado,
datos faltantes, varios productos y navegación. Build, formato, Ruff, preparación y
Alembic aprobados; sin cambios de esquema. Prueba real en 8002 sobre las seis
columnas, descripción, móvil y regreso desde el bus: sin errores JavaScript ni
escrituras. Capturas y registros privados en `data/local/parts-rows-20261105/`.
No cambian contratos, datos, reglas ni el alcance parcial de la etapa 5.

### Estilo de fila elegido: 2026-11-05

Se aplica el mockup de cinco columnas: padrón/familia/estado, producto/fecha/OT,
recorrido/frecuencia, porcentaje y restante/exceso. Sin placa ni códigos ERP en las
filas; las búsquedas y detalles conservan sus identificadores. Se retira la barra
saturada del porcentaje. El exceso es el valor absoluto del saldo publicado negativo,
en rojo y etiquetado; un saldo no negativo indica «restantes». No se calcula otra
frecuencia, estado o vida. Se conservan avisos y uso histórico separado, incluidos
productos múltiples o sin descripción. La fila completa y su padrón siguen abriendo
el mismo detalle con teclado, foco, contexto y páginas conservados.

31 pruebas de Ficha/Estado de piezas aprobadas, incluida apertura desde las cinco
celdas, ausencia de placa/código, exceso positivo, restantes y uso de un producto
reemplazado. Build, formato, Ruff, Alembic y preparación aprobados, sin cambios de
esquema. Las capturas y comprobaciones privadas de esta revisión se conservan en
`data/local/parts-row-style-20261105/`. Solo cambia presentación; la etapa 5 continúa
parcial y los datos operativos se conservan.

### Últimas cinco salidas por componente y bus: 2026-11-05

El detalle muestra debajo del último registro hasta cinco salidas ERP netas
publicadas, con descripción, fecha, OT y cantidad/unidad, incluso de otros códigos.
También se ofrece al consultar un uso exacto. Vacío se oculta y error permite
reintentar. Se filtra por padrón/componente/sistema, sin código, sobre el origen de
Análisis referenciado por la publicación preventiva visible. El orden descendente
por fecha/ID es estable; el lector limita a cinco sin conteo ni consultas por fila.
No cambia el último registro, la vida ni la clasificación; no se escriben operaciones.

Comprobaciones: cinco pruebas API de Estado de piezas y siete regresiones API de
Ficha aprobadas; 33 pruebas web de Ficha/Estado de piezas aprobadas. Cubren cinco
códigos distintos, fuente histórica reutilizada, publicación nueva independiente,
otros buses/componentes/sistemas excluidos, sistema vacío, fecha empatada, datos
decimales, límite fijo, validación y ausencia de lecturas ERP/escrituras. Web cubre
otro código al filtrar, móvil, vacío y error/reintento. Build, formato, Ruff,
Alembic y preparación aprobados, sin cambios de esquema ni migraciones.

La app real en 8002 mostró cinco salidas en escritorio y móvil, sin errores
JavaScript, desbordamiento ni escrituras. Consulta medida de un bus: unos 36 ms HTTP
en una ejecución y 13 ms SQL; `EXPLAIN ANALYZE` usó un índice existente de la
publicación. Es una medición puntual, no una garantía para todos los componentes.
Evidencia y planes privados en `data/local/parts-recent-outputs-20261105/`, excluido
de Git. Se reinició solo el supervisor de esta copia para cargar el lector y quedó
encendido. Sin recálculos, modificaciones de fuentes, oficina, otra instalación
ni remotos. La etapa 5 mantiene su alcance parcial.

### Tarjetas de componentes: 2026-11-05

Por preferencia del usuario se recupera la presentación horizontal anterior del
índice de Estado de piezas: icono, componente/sistema, cantidades de padrones y por
atender, frecuencia publicada y estados con colores. La tarjeta completa es un
botón; conserva su identidad, códigos coincidentes y los lectores actuales. Los
ausentes siguen indicando «Sin frecuencia definida» y los rangos se conservan;
no se restauran las frecuencias ni los conteos de las capturas de referencia.

La presentación se reorganiza en anchos intermedios y móvil, sin tabla desplazable
en el índice. El detalle de buses y su evidencia no cambian. Quince pruebas web
existentes de Estado de piezas aprobadas; build y formato aprobados. Se adaptan
las comprobaciones del índice a su semántica de lista, conservando las pruebas de
búsqueda, publicaciones, errores, navegación y páginas.

Navegador real en 8002: tarjetas/conteos/estados coincidentes con la publicación,
frecuencia, apertura desde cualquier zona y por teclado, regreso, segunda página
tras recargar y búsqueda con `*`. Revisión a 1440, 1024, 390 y 320 px, sin
desbordamiento de página, errores JavaScript ni solicitudes de escritura. Evidencia
privada excluida de Git en `data/local/parts-cards-20261105/`. Cambio de presentación
sin API, esquema, reglas, datos operativos o legacy modificados.

### Cierre desde el fondo exterior, 2026-11-05

La evidencia compartida del componente permite cerrar pulsando el fondo exterior.
Pulsar el contenido mantiene abierto el diálogo; Escape y devolución de foco a la
fila siguen funcionando. La opción se limita a esa consulta y conserva el bloqueo
de cierre accidental de los formularios. Diecinueve pruebas web de Estado de piezas
y ficha aprobadas, build y formato aprobados. Navegador real a 1440 y 390 px:
interior, exterior, Escape, foco y limpieza de la selección en URL comprobados,
sin escrituras ni errores JavaScript. Evidencia privada:
`data/local/data-freshness-20261105/outside-browser.log`. Sin cambios de esquema.
