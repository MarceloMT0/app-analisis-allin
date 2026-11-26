# Auditoría integral de Allin · 25 de noviembre de 2026

La primera etapa parte de `ac8fcd5` y se desarrolló en
`codex/auditoria-integral-ub`. La ronda de cierre continúa en
`codex/ub-mode-cierre`, con la publicación conjunta en `main` condicionada
al resultado global de `$ub-mode`. El historial de commits registra las
correcciones y sus comprobaciones. Las mediciones, las copias instrumentadas
y las trazas permanecen en el almacenamiento local.

## Cierre del 26 de noviembre de 2026

El corte `58438a9` fija las fuentes productivas de la entrega. Los commits
posteriores de esta rama amplían pruebas y documentación. La suite integral
de `229f85b` pasó 1.997 pruebas de Python en cinco grupos instrumentados.
El archivo de pruebas de Componentes pasó sus 33 casos en `2693449`, con
las últimas comprobaciones de historial, clasificación y herencia.

| Verificación | Resultado |
| --- | --- |
| Crapper | 3.961 funciones por debajo de 10, con máximo 9,375. Las 86 funciones web identificadas en la ronda de cierre cumplen el umbral. |
| Mutator | 14.787 candidatos clasificados, con 14.390 detectados, 375 equivalentes demostrados, 22 sustituciones sintácticamente inválidas y cero pendientes. |
| Dryer | Diez coincidencias. Siete corresponden a las migraciones históricas que se acordó conservar. Las otras tres señalan estructuras parecidas en decisiones de interfaz independientes. |
| Web | 553 pruebas de Chromium, compilación y formato aprobados en `509b54f`. El árbol web de la entrega coincide con el de ese corte. |
| PostgreSQL | PostgreSQL 17.11 aplicó, revirtió y volvió a aplicar las 42 revisiones. Las dos verificaciones de esquema pasaron sobre el corte productivo. |

El registro de Mutator está indexado por sitio y SHA-256 de la fuente.
Para las cuatro fuentes de la corrección de colación y el archivo de
Componentes, se reutilizaron 440 comprobaciones cuya función completa y
sustitución efectiva eran idénticas. Los 164 sitios nuevos, modificados o
pendientes de esas fuentes recibieron una comprobación propia.

El cierre incluyó lecturas reales de Ficha, Proyección y Stock en
PostgreSQL 17 con colaciones `C` e ICU `es-PE`. En Componentes, omitir
los cupos conserva su configuración. Al renombrar un componente se
trasladan con su identidad y auditoría. Una clave de destino ocupada
devuelve un conflicto y revierte la edición. Las mediciones y la
oportunidad de indexación con ICU están en la
[memoria de rendimiento](../decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades).

## Alcance y medición

Se inventariaron la web, API, worker, cuatro paquetes Python, migraciones y
scripts operativos. Crapper y Mutator analizaron Python y TypeScript/JavaScript.
Los 28 archivos PowerShell pasaron el análisis sintáctico de PowerShell.
Los ensayos funcionales usaron datos sintéticos y los recursos de paridad
versionados. El inventario inicial de Mutator identificó 17.275 lugares posibles
en 362 archivos. El inventario cuenta candidatos. Cada prueba de mutación
efectivamente ejecutada se registra por separado.

| Medida | Referencia | Primer corte | Segundo corte, `7b552d0` | Tercer corte, `b9cd4ce` |
| --- | ---: | ---: | ---: | ---: |
| Funciones medidas por Crapper | 1.396 | 1.441 | 1.580 | 1.698 |
| Funciones con complejidad ciclomática de 10 o más | 338 | 354 | 336 | 299 |
| Funciones con CRAP de 10 o más | 442, provisional | 426 | 410 | 382 |
| Pares señalados por Dryer desde 0,80 | 39 | 9 | 9 | 7 |
| Pruebas Python en una copia estable | — | 749 aprobadas | 784 aprobadas | 835 aprobadas |
| Pruebas Playwright con instrumentación de navegador habilitada | — | 290 aprobadas | 297 aprobadas | 300 aprobadas de 301 |

La cobertura Python procede de cinco grupos disjuntos y la de la web de cada
página de cada prueba Playwright. La primera medición de CRAP usó una cobertura
parcial recogida durante cambios. La resta entre columnas no mide por sí sola
la mejora. Una extracción puede reducir la complejidad máxima y dejar varias
funciones por encima del umbral. Los tres cortes son intermedios. El segundo se
obtuvo de los archivos del commit, con los procesos de prueba aislados del
árbol en edición. De 16.838 sitios de mutación, 6.489 coincidían con líneas
marcadas como ejecutadas en LCOV. Este cruce no prueba que una prueba detecte
un cambio de comportamiento. El LCOV de navegador registra las líneas de inicio
de las instrucciones instrumentadas.

En el tercer corte, Dryer señaló exclusivamente los siete pares de migraciones
históricas que se detallan más abajo. En el navegador falló el cierre del detalle
de Trabajos al pulsar fuera del diálogo inmediatamente después de abrirlo con el
teclado. El fallo se reprodujo una vez en seis intentos aislados y luego de
forma determinista al detener el reloj del navegador tras abrir el diálogo.
La corrección en `9cde0d1` pasó 20 repeticiones normales y 20 instrumentadas.
Mutator inventarió 16.761 sitios en este corte.

En el cuarto corte, `358b11d`, pasaron las 851 pruebas Python y las 303 de
navegador. Se añadió la cobertura del recorrido de las 42 migraciones en
PostgreSQL temporal. Crapper midió 1.769 funciones, de las que 372 seguían
con CRAP de 10 o más y 290 tenían complejidad ciclomática de al menos 10.
Dryer volvió a señalar únicamente los siete pares históricos. Mutator inventarió
16.720 sitios. El análisis exhaustivo de mutaciones sigue pendiente.

En búsqueda se compararon 42 casos compartidos y cuatro casos de columnas y
JSON con PostgreSQL 17.11. Los 46 coincidieron. Una comprobación adicional
identificó una diferencia fuera de esos ejemplos. Con la configuración local,
buscar «STRASSE» coincide con «straße» en Python y SQLite, mientras que PostgreSQL
distingue esas dos formas.

## Segunda auditoría de verificación

Se contrastó la base `ac8fcd5` con la revisión de la rama. El análisis de la API
comparó el documento OpenAPI completo. Las 137 rutas y sus esquemas coincidieron.
También coincidieron 144 respuestas HTTP con datos sintéticos en Análisis, Ficha,
Preventivos y Stock. La matriz incluyó filtros, sedes, publicaciones reutilizadas,
identidades inválidas y consultas sobre publicaciones preparadas y anteriores.

El núcleo conservó el resultado en 1.205 comparaciones de movimientos ERP,
redondeo, Catálogo y demanda. En una prueba de publicación, se inyectó un fallo
después de escribir la instantánea de Stock y antes de confirmar. Otra sesión
continuó leyendo la publicación anterior. El rollback descartó los cambios
incompletos y el reintento publicó el lote completo.
En PostgreSQL 17 coincidieron 31 superficies publicadas en el contraste entre
las dos revisiones y los recálculos completo y parcial, incluidos el marcador de
Stock, la compatibilidad, las huellas canónicas y los kilometrajes.

### Comprobaciones del conjunto

- Sobre `ca4c4f0` pasaron 884 pruebas Python y 323 de navegador instrumentadas.
  Se reutilizó la cobertura de la instalación y reversión de las 42 migraciones
  porque el historial de Alembic es idéntico en ambos cortes.
- Crapper midió 1.951 funciones en `ca4c4f0`. De ellas, 356 tenían CRAP de 10
  o más y 269 alcanzaban complejidad ciclomática de 10 o más. Mutator inventarió
  16.446 sitios. Las 6.591 coincidencias con líneas ejecutadas en LCOV
  representan cobertura de líneas. La verificación exhaustiva sigue pendiente.
- Dryer señaló los mismos siete pares históricos en `ca4c4f0` y `b22a35c`.
  Alembic comprobó el esquema PostgreSQL local. También pasaron Ruff, la
  compilación de la web y la revisión de formato.
- En la suite normal de `b22a35c`, 325 pruebas pasaron y una perdió un recurso
  de Chromium con `ERR_NO_BUFFER_SPACE`. La prueba pasó cinco veces seguidas
  al repetirla sola en el mismo commit.
- La web de `7346232` pasó las 327 pruebas normales y el build de producción.
  El commit `2bda456` conserva ese árbol web y añade la corrección de
  importaciones. En esa revisión también pasaron 17 pruebas de importación,
  capturas, recuperación y publicación.

### Hallazgos

- **Ficha.** Si el usuario editaba un dato técnico y luego buscaba en Salidas ERP
  del mismo vehículo, la protección de cambios pendientes bloqueaba el filtro.
  La prueba pasó en el código previo y falló en `b22a35c`. La corrección
  `7346232` aplica el filtro dentro de Ficha, conserva el borrador y pide
  confirmación si el usuario sale. Pasaron 52 pruebas instrumentadas de
  Ficha, compatibilidad e historial.
- **Importaciones.** La detección de un archivo modificado con el mismo
  identificador rechaza correctamente la operación. En esa salida anticipada
  el worker dejaba abierto el motor de base de datos. La corrección
  `2bda456` libera el motor tanto en lotes preparados como publicados.
  Pasaron ocho pruebas focalizadas de importación y recuperación.
- **Recuperación del worker.** Un artefacto comprimido con cabecera válida y
  contenido dañado puede producir `zlib.error` y abortar el cálculo antes de
  reconstruir la caché. Se reprodujo también en `ac8fcd5`.
- **Marcador de Demanda.** Un enlace de producto que contiene un objeto vacío
  genera una consulta de necesidades con los valores literales `undefined`
  para código y unidad. Se reprodujo también en `ac8fcd5`. La lista puede
  permanecer vacía aunque se haya enviado la petición.
- **Selección de Líquidos.** Una respuesta tardía a «Actualizar datos» puede
  restaurar la selección que estaba activa al iniciar la consulta. El ensayo
  eligió otro líquido mientras esperaba la respuesta y la nueva publicación
  volvió a elegir el anterior pese a ofrecer ambos. También se reproduce en
  `ac8fcd5`.
- **Bloqueo de publicación.** Si se produce una excepción entre la adquisición
  del bloqueo en PostgreSQL y la entrada del cliente al bloque de liberación,
  otra conexión no puede adquirirlo hasta que termine la primera sesión. Se
  comprobó inyectando la excepción tras la consulta de adquisición. El caso
  se reproduce en ambas revisiones.

## Corrección de los cuatro defectos

| Defecto | Corrección comprobada | Commit |
| --- | --- | --- |
| Artefacto DEFLATE dañado | Los tres lectores reconocen el error y aplican la recuperación existente. La caché puede reconstruir el artefacto cuando hace falta. | `55103c2` |
| Adquisición de bloqueo interrumpida | Se descarta la conexión cuya adquisición quedó sin confirmar. PostgreSQL 17 mostró que un segundo pool puede adquirir el bloqueo, que la exclusión se conserva y que el primero se recupera. | `2ca888f` |
| Marcador de Demanda inválido | El lector valida código y unidad antes de pedir el desglose. Los enlaces válidos con campos en orden diferente restauran el mismo producto y conservan la página. | `48672d5` |
| Respuesta tardía en Líquidos | Al llegar una publicación nueva se aplica a la selección que el usuario tiene en ese momento. Si la publicación ya no ofrece ese líquido, se usa la selección predeterminada y se valida la fecha. | `98dc2b8` |

En el primer corte que contiene las cuatro correcciones, `98dc2b8`, pasaron
898 pruebas Python y 337 de navegador instrumentadas. Mutator detectó los
cinco cambios simulados en la recuperación del worker y los 16 de los dos
lectores web corregidos. El contraste completo y parcial de Preventivos
pasó en PostgreSQL 17 después de las correcciones del worker.

El barrido completo de los dos módulos del worker ejecutó todas las
mutaciones que inventarió, incluidas las de líneas sin cobertura previa.
En el bloqueo las pruebas detectaron 4 de 4 y en la caché detectaron 26
de 63. Las cuatro del decodificador quedaron detectadas. Quedaron 37
supervivientes en el módulo de caché, entre ellos cambios en tiempos,
contadores y selección de artefactos. Aún requieren clasificación.

### Verificación posterior

| Corte | Pruebas Python | Playwright instrumentado | CRAP ≥10 | Pares de Dryer ≥0,80 |
| --- | ---: | ---: | ---: | ---: |
| `ca4c4f0` | 884 | 323 | 356 | 7 |
| `98dc2b8` | 898 | 337 | 349 | 7 |
| `a941580` | 911 | 340 | 328 | 7 |
| `64a5102` | 926 | 346 | 314 | 7 |
| `79fb642` | 946 | 348 de 350 | 289 | 7 |

En `79fb642`, 347 casos de navegador pasaron en la ejecución inicial y uno
más pasó al repetir los tres fallidos. Los dos restantes agotaron el tiempo
de navegación en ambas ejecuciones instrumentadas. Esos tres casos pasaron
en el build web de `e87787f`. En ese árbol web se ejecutaron los 351 casos
en Vite y se aprobaron 340 en la primera pasada y 11 en un reintento serial
tras tiempos de espera de navegación inicial. El build y el formato de
ese mismo árbol pasaron.

En `3206b95` pasaron las 953 pruebas Python de la suite instrumentada.
En `1fe7051` pasaron las 958 pruebas de la suite sin instrumentación. El
último cambio de pruebas añade tres casos al indicador de kilometraje y el
archivo completo que los contiene pasó sus 26 pruebas. Para `d048af2` se
consolidó esa cobertura con los resultados dirigidos de Compatibilidad,
respaldo, Panel, worker y navegador, usando solo archivos de código fuente
idénticos a los ejecutados. De 2.302 funciones, 263 marcaron CRAP 10 o más.
Se distribuyen entre web (151), API (53), scripts y migraciones (34),
worker (23) y persistencia (2). Todas las funciones del núcleo quedaron
por debajo de 10 en la medición consolidada. Dryer conservó solo las siete
coincidencias históricas documentadas.

En `3dc0b2a`, el contrato OpenAPI conservó las 137 rutas y los esquemas
respecto de `ac8fcd5`. Coincidieron las 144 respuestas de la matriz HTTP
sintética. En Compatibilidad pasaron 26 pruebas y cuatro mutantes dirigidos
se detectaron. En `1fe7051`, las siete pruebas de respaldo de oficina
llevaron `backup`, `safe_extract` y `verify_bundle` por debajo de CRAP 10.
Detectaron 26 de 27 mutaciones dirigidas del respaldo. La restante cambia
la creación de carpetas padre, que ya existen en una oficina configurada
con `shared/config`. El contraste usa datos sintéticos y cifrado local.
El indicador de kilometraje del Panel pasó de CRAP 12,2 a 4,0 en
`d048af2`. Las pruebas preservan la diferencia entre cero, ausencia y
valores contradictorios y detectaron las cuatro mutaciones del indicador.

Se registró cobertura por prueba de Python en `6fd1efe`. De 6.943 cambios
inventariados en Python, 5.834 tenían al menos una prueba asociada a la línea.
Se ejecutaron 312 cambios simulados de publicaciones, filtros, lectores HTTP
y funciones de núcleo, contratos e importación. Las pruebas detectaron 178 y
dejaron 134 supervivientes en ese corte. Reejecutar los casos de Ficha con las
nuevas pruebas detectó cuatro supervivientes adicionales. Los comparadores de
límite de las claves de Ficha se conservan porque el escritor solo genera
identidades con un sufijo válido, dentro de los límites del prefijo.

En el contraste de filtros del Panel, Mutator detectó 29 de 31 cambios.
Los dos restantes conservan el orden para todas las filas admitidas. Uno
cambia el número usado para todas las distancias ausentes. El otro cambia
la primera prioridad numérica sin alterar su posición relativa.

En `d048af2`, Mutator inventarió 16.109 cambios posibles. La cobertura
registró ejecución en las líneas de 6.791 y dejó 9.318 sin ejecución
registrada en el conjunto usado para medir. En el mismo corte, 193 funciones
conservaban complejidad ciclomática de al menos 10.
Estos resultados dejan abierta la verificación global de `$ub-mode`, tanto
para el umbral por función como para la ejecución y clasificación exhaustiva
de mutaciones.

Los ensayos de rendimiento de los tramos posteriores se anotaron en
DEC-068. Las métricas y trazas reproducibles del corte y de las ejecuciones
dirigidas permanecen bajo `data/local/ub-mode`.

### Optimización previa a la integración en `main`

| Cambio | Verificación | Commit |
| --- | --- | --- |
| Validación del tamaño declarado en el paquete de oficina | Cuatro casos fallaron antes de exigir un entero positivo. Pasaron 12 pruebas y las siete mutaciones dirigidas quedaron detectadas. | `88c90fd` |
| Lectura de políticas para propuestas de aceite | La lectura pasó de 34 a 2 filas en SQLite y PostgreSQL 17 con la misma respuesta. `oil_proposals` quedó en CRAP 8. | `a7f640d` |
| Búsqueda en el selector de componentes del Panel | 2.510 → 502 normalizaciones en el mismo recorrido. Pasaron 16 pruebas focales, seis instrumentadas y las seis mutaciones seleccionadas. El selector quedó en CRAP 9. | `1d2a86b` |
| Decodificación de la caché de fases | 171,88 → 140,62 ms de mediana de CPU con 72.000 valores tipados y los mismos bytes canónicos. Pasaron 13 pruebas y se detectaron las cinco mutaciones de origen y tiempos. | `8ac76da` |
| Asignación de un código a una variante | Cinco → tres consultas con bloqueo. PostgreSQL 17 conservó el orden y rechazó una versión desactualizada después de esperar al escritor concurrente. Pasaron 40 pruebas de Compatibilidad y el módulo de persistencia quedó por debajo de CRAP 10. | `0053a01` |

En el corte `0053a01` se conservaron las mediciones anteriores de los archivos
idénticos y se usó cobertura nueva para los cuatro archivos de aplicación y
scripts modificados. De 2.306 funciones, 260 quedaron en CRAP 10 o más y 191
conservaron complejidad ciclomática de 10 o más. Dryer encontró únicamente
los siete pares históricos documentados. Mutator inventarió 16.115 candidatos
y 9.316 quedaron en líneas sin cobertura registrada. El umbral de Crapper y
la validación exhaustiva con Mutator siguen abiertos para la aplicación.

### Revisión posterior a la primera integración

Esta ronda parte de `0f0186b`. Se comprobaron 976 pruebas Python en ese
commit y 1.049 en el punto intermedio `8c5c073`. Las comprobaciones
dirigidas bajaron de CRAP 10 las 53 funciones originales de la API y las
24 del worker inventariadas al inicio de esta ronda. El barrido global
incluye también las funciones extraídas durante la refactorización y
cualquier función cuyo alcance quedó sin probar en esas comprobaciones.

| Área | Corrección comprobada | Evidencia |
| --- | --- | --- |
| Publicaciones y API | Intervenciones reutiliza la publicación de la solicitud. Mesa calcula las frecuencias visibles después de paginar. Proyección reutiliza el patrón de búsqueda. | Respuestas sintéticas equivalentes, recuentos de consultas y cobertura exacta de los archivos medidos. |
| Worker | Mantiene las huellas de Historial y reutiliza el tipo de normalización por fuente, las lecturas de Stock y el catálogo de aceite. | Pruebas por módulo y comparación de recálculo parcial y completo en PostgreSQL aislado. |
| Web | Stock delimita los resultados provisionales por ámbito y evita una consulta de importación sin identificador. Planes bloquea recorridos por encima del límite de la API. Alertas conserva el borrador y la apertura de evidencia al cambiar de publicación. | 21 casos focales de Stock, siete de Planes y recorrido de Alertas primero fallido y después aprobado. |
| Herramientas de operación | El comparador de avance recuperó su lector de kilometraje y toma la publicación preventiva adecuada. La preparación de oficina libera conexiones y detiene sus procesos de prueba al fallar un arranque. La adaptación histórica rechaza una base remota antes de abrir una sesión. | Pruebas de error y recuperación, paridad de avance y restauración de un paquete sintético en PostgreSQL 17. |

En el corte `a3aea9d` se midieron 2.795 funciones con cobertura
consolidada. Quedaron 124 en CRAP 10 o más, distribuidas entre web
(91), API (26) y scripts (7). En 89 se registró complejidad
ciclomática de 10 o más. Mutator inventarió 15.790 candidatos, 7.389
en líneas ejecutadas y 8.401 sin ejecución registrada.

Dryer señaló nueve parecidos en ese corte. Se conservan las siete
coincidencias de migraciones explicadas abajo. El parser de paginación
de Campañas y Planes se compartió en `c5b038b`, con nueve pruebas
focales. El par de Compatibilidad tiene decisiones diferentes. Con una
versión de sujeto 7, una variante de versión 3 y sin alternativas y
una política de código con alternativas, el bloqueo optimista usa 7
y el editor respeta la lista vacía de la variante.

La muestra inicial de 450 cambios simulados registró 254 detecciones,
195 supervivientes y un error de recolección. La prueba de límites
de consumo ahora verifica el cálculo durante la ejecución de la
prueba. La repetición dirigida detectó esa mutación y las otras tres
de la misma condición. Pasaron también las 33 mutaciones dirigidas a
demanda histórica y 40 dirigidas a reglas de Alertas. Estas pruebas
focales se registran aparte de la muestra inicial.

La suite instrumentada del código Python en `3584eb4` pasó 1.073
pruebas. Se conservaron las 137 rutas y el esquema OpenAPI del
punto de partida. Coincidieron las 144 respuestas del contraste HTTP
sintético. El build TypeScript/Vite y Prettier pasaron en
`5bc39af`. Ficha aisló el listado y su entrada. Pasaron 11 casos
instrumentados, con CRAP máximo 9 en el alcance y 11 mutaciones
detectadas en su modelo. Las pruebas del Panel detectaron las 34
mutaciones dirigidas, frente a 8 antes de añadir los casos de
histogramas, dispersión, indicadores, comparación y Pareto.

La auditoría consolidada de `5bc39af` antes de recopilar la suite de
navegador registró 92 funciones con CRAP de 10 o más entre 2.878.
Quedaron 86 en la web y seis en herramientas. Todas las del núcleo,
la API y el worker quedaron por debajo de 10. Se registraron 83
funciones con complejidad ciclomática de al menos 10. Mutator
inventarió 15.721 candidatos, con 7.474 en líneas ejecutadas y
8.247 en líneas sin ejecución registrada. Dryer conservó siete
parecidos de migración y la similitud sintáctica de Compatibilidad.
La aplicación todavía tiene pendientes en el umbral por función y
la ejecución exhaustiva de mutaciones.

Con la cobertura del navegador y las pruebas de herramientas reunidas
en `dcd23bc`, Crapper señaló 86 de 2.889 funciones, todas en web.
De ellas, 82 tienen complejidad ciclomática de al menos 10.
Mutator inventarió 15.726 candidatos. Las líneas de 7.629 registraron
ejecución y las de 8.097 siguen sin cobertura registrada. Se
conservaron las mismas ocho coincidencias de Dryer. El inventario
se reprodujo en `cbe8501` tras actualizar los smoke. La evidencia
consolidada permanece en `data/local/ub-mode` e incluye un
inventario por función, cobertura por archivo y resultados dirigidos.

### Continuación web del 26 de noviembre

El corte intermedio `2dc728c` midió 3.463 funciones. Crapper señaló 40
funciones de web con al menos 10, incluidas funciones auxiliares nuevas y
lecturas cuya cobertura aún debía ampliarse. Mutator enumeró 15.248 candidatos,
con 7.934 en líneas ejecutadas y 7.314 sin ejecución registrada. Los conteos de
inventario no constituyen una ejecución de las mutaciones.

En Flota pasaron 28 recorridos instrumentados, incluidos resultados fijados,
restauración de filtros y un regreso desde un enlace de detalle incompleto.
Los casos de Node comprueban formatos de API, rutas y orden de inventario. El
recorrido de historial de navegador verifica que un borrador técnico se
conserva al continuar editando y se descarta al autorizar el retorno.

Las 28 funciones originales de Catálogo, Workspace y criterios de Alertas
pasaron Crapper en el corte de su equipo, con un máximo de 9,2362 en sus
fuentes. Entre los cambios, la función de entrada de la mesa bajó de 866,8202
a 2 y el historial general del catálogo de 336,834 a 8. Se compartió el
encabezado de Alertas que Dryer señaló en `2dc728c`.

La instalación desde cero, la reversión y la nueva instalación de las 42
migraciones pasaron en PostgreSQL 17 temporal el 26 de noviembre. Alembic
comprobó el esquema en ambas instalaciones.

La suite de Python pasó 1.115 pruebas en el corte `0d66573` y 1.129 en
`176d005`. El corte `4bae7c0`, con las correcciones de Demanda y caché de
fases y las pruebas posteriores, aprobó 1.145 pruebas en dos grupos.
La ejecución instrumentada completa de `e6ced0c` aprobó 1.146 pruebas
y conservó los contextos de cobertura de cada caso.
La suite normal de `447b78f`, con el ajuste de orden UTC de Preventivos,
aprobó sus 1.210 pruebas.
En `ba4ec4f` pasaron 1.248 pruebas con las correcciones de Proyección y
archivos preparados de Excel incluidas.
El corte `ca39053`, que incorpora el cambio de episodios de Alertas,
aprobó las 1.313 pruebas de Python.
La ejecución web instrumentada
pasó 486 pruebas en `57338f5` y 511 en `75b1db2`. Los cambios web
posteriores se verifican en sus propios cortes para reunir cobertura
solo de fuentes idénticas. En Oficina, un rechazo con detalle vacío se
confundía con una confirmación y volvía a solicitar el estado de carga.
La corrección muestra el aviso de rechazo y reserva esa lectura para
la confirmación. Las pruebas cubren detalle con texto, vacío, no textual,
respuesta sin JSON y error de transporte.

La cobertura consolidada de Crapper usa las sentencias de Istanbul. Las
campañas de Mutator registran además posiciones de ramas y funciones en
expresiones JSX y parámetros. Se verificó que mezclar esos mapas añadía
posiciones sin contador de sentencia y alteraba el porcentaje de Crapper.
Los informes se reúnen según el instrumento y el archivo de origen.

En `c855acd` se midieron 3.942 funciones con el mapa de sentencias.
Las 86 funciones del inventario original quedaron bajo 10 y todas las
funciones de la aplicación bajaron de complejidad ciclomática 10. Crapper
señaló siete funciones auxiliares con cobertura aún sin confirmar en ese
corte. Mutator inventarió 14.792 sitios, de los cuales 8.230 coinciden con
líneas con ejecución registrada en el mapa de sentencias.
Con la instrumentación exacta de Importaciones y el detalle de Programación,
el corte `892bf8c` alcanzó cero funciones con CRAP de 10 o más. La medición de
`1598282` volvió a pasar en las 3.943 funciones. Tras compartir el aviso de
lectura del vehículo, `f7d336c` pasó en sus 3.942 funciones. La complejidad
ciclomática quedó por debajo de 10 en todos los casos, con CRAP máximo de
9,7879. Dryer señaló diez pares en ese corte. El Panel actualizado de
`3e7886a` también pasó las 3.942 funciones, con CRAP máximo de 9,728.
La cobertura de ramas que se obtuvo solo en pruebas focales queda en un
registro propio para mantener la medición uniforme de sentencias.

Mutator inventarió 14.788 candidatos en `1598282`. Al reunir la cobertura de
sentencias y las posiciones instrumentadas de la suite web, 10.691 candidatos
coincidieron con una línea ejecutada y 4.097 quedaron sin coincidencia, incluidos
860 de la web. Las expresiones repartidas en varias líneas pueden ejecutarse
aunque el contador se registre en la línea de inicio de la sentencia. Las
campañas de ejecución de variantes registran por separado qué cambios detectan
las pruebas.

El registro consolidado de la copia `1598282` cruzó los identificadores
del inventario con los informes de ejecución y la huella de cada archivo.
Pudo confirmar 3.374 detecciones, 46 equivalencias y dos sustituciones
sintácticamente inválidas. Quedaban 11.366 candidatos sin cerrar en ese
registro. Entre ellos había 350 supervivientes, 185 comprobaciones
parciales y 15 resultados por confirmar. Las campañas que comprobaron
un cuerpo idéntico en un archivo con otros cambios conservan su evidencia
por separado. El cierre global de Mutator sigue pendiente.

En el corte `3e7886a` se inventariaron 14.786 candidatos. El cruce por
identificador y archivo exacto confirmó 3.718 detecciones, 109 equivalencias
y dos sustituciones inválidas. Quedaban 10.957 candidatos sin cerrar en el
registro consolidado. Entre ellos, 10.400 carecían de una prueba confirmada
para el archivo exacto, 366 sobrevivieron, 178 tenían una comprobación
parcial y 13 seguían por confirmar.

El corte `f2af445` volvió a inventariar 14.786 candidatos. El registro
confirmó 4.740 detecciones, 110 equivalencias y dos sustituciones inválidas.
Quedaban 9.934 abiertos: 8.798 sin una ejecución registrada para la fuente
exacta, 327 supervivientes, 797 con comprobación parcial y 12 por confirmar.
Los resultados incluyen ejecuciones aisladas de pruebas de reglas del núcleo
con las fuentes fijadas y la línea base validada contra pytest. Solo se
contaron como detecciones las variantes que hicieron fallar esas pruebas.
Se comprobó que algunos casos importaban las reglas vía reexportaciones
del paquete. El ejecutor aislado ahora comprueba que cada reexportación
apunta al código mutado. Las copias físicas de control concordaron con pytest.
Con este ajuste Estado preventivo detectó 138 de 140 variantes en 42
casos, y Salidas repetidas detectó 111 de 122 en 40 casos. Se comprobaron
siete equivalencias en Salidas repetidas y se conservaron cuatro muestras
pendientes. La tanda de otros siete módulos aprobó sus 116 pruebas y
detectó 260 de 400 variantes ejecutadas.

En `865f0dd`, Crapper mantuvo las 3.942 funciones por debajo de 10,
incluidos los procesos hijos del verificador de paridad. Mutator inventarió
14.785 candidatos. Un cruce posterior confirmó 5.226 detecciones, 111
equivalencias y dos sustituciones inválidas. Quedaban 9.446 candidatos
abiertos, incluidos 8.360 sin ejecución para la fuente exacta, 318
supervivientes, 756 con comprobación parcial y 12 por confirmar.

El corte que incorpora la recuperación de Excel, `118490d`, mantuvo las
3.942 funciones por debajo de CRAP 10. Inventarió 14.784 candidatos.
Un primer cruce del registro confirmó 6.942 detecciones, 151 equivalencias
y 20 sustituciones inválidas. Quedaban 7.671 candidatos abiertos en ese
momento. Se repitieron después las 40 detecciones del worker que conservaban
su cuerpo original. Las 129 variantes del cálculo de Preventivos quedaron
detectadas en el archivo exacto de `0340856`.

En `ca39053` el inventario fue de 14.785 candidatos. El cruce acumulado
confirmó 8.372 detecciones, 175 equivalencias y 22 sustituciones con
sintaxis inválida. Quedaban 6.216 abiertos cuando se registró ese corte.
Crapper confirmó las 3.942 funciones por debajo de 10 con las fuentes
exactas y la cobertura ampliada de Alertas.

En `8009c31` se midieron 3.943 funciones. Todas quedaron por debajo
de CRAP 10 y de complejidad ciclomática 10. El inventario de Mutator fue
de 14.784 candidatos, con 8.276 coincidencias de línea con LCOV. El
registro intermedio confirmó 9.187 detecciones, 189 equivalencias y
22 sustituciones inválidas. Quedaban 5.386 casos abiertos, incluidos
4.170 sin ejecución registrada para la fuente exacta, 372 supervivientes,
830 muestras y 14 por confirmar.

Las 1.393 pruebas de Python de `8009c31` pasaron en una copia estable.
En `c50dbba` se midieron 3.944 funciones con CRAP y complejidad por debajo
de 10. Dryer conservó diez coincidencias. Además de los siete pares
históricos, las otras tres corresponden a decisiones independientes
de navegación e historial, precedencia de referencias y estado inicial
de una regla, y avisos y estados de un plan. Mutator inventarió 14.777
candidatos. Un cruce posterior confirmó 9.865 detecciones,
205 equivalencias y 22 sustituciones inválidas. En ese punto quedaban
4.685 abiertos.

Pasaron las 1.475 pruebas de Python de `c50dbba`. El corte web de
`5594b2c` pasó compilación, formato y las 549 pruebas en el servidor de
desarrollo previsto por Playwright. En la vista previa de la compilación
pasaron 544 casos. Los cinco restantes pasaron al repetirlos con el
servidor de desarrollo, incluidos cuatro que dependen de rutas de
fuentes y un caso de render de una gráfica.

En `264ee16`, Crapper verificó 3.945 funciones por debajo de 10 y
Mutator inventarió 14.782 candidatos. El primer cruce de ese corte
registró 10.565 detecciones, 220 equivalencias y 22 sustituciones
inválidas. Restaban 3.975 candidatos abiertos, incluidos 2.799 sin
ejecución registrada para la fuente exacta y 359 supervivientes.

Pasaron las 1.544 pruebas de Python de `264ee16` y las 1.565 del
corte `cd37e39` con cobertura por prueba, repartidas en seis grupos.
En `9b567cd`, el inventario de 14.780 candidatos registró 11.158
detecciones, 229 equivalencias y 22 sustituciones inválidas. Quedaban
3.371 abiertos en ese cruce.

El corte web `8d4091b` pasó compilación, formato y las 550 pruebas de
Playwright. En `35d10d6`, Crapper verificó las 3.946 funciones por debajo
de 10. En ese inventario Mutator registró 11.406 detecciones,
239 equivalencias y 22 sustituciones inválidas. Restaban 3.113 candidatos.

Pasaron las 1.580 pruebas de Python de `8d4091b` y las 1.622 del corte
`98dde6e` con cobertura por prueba. El segundo corte incorporó la prueba
de una importación parcial con 8.192 filas sintéticas en SQLite y PostgreSQL.
Verificó que se elige la misma fecha de ERP al leer fechas como texto o
como números de Excel, tanto desde el origen como desde la copia preparada.
Se clasificaron las 69 variantes de los dos módulos de esa corrección.

En `53d56b8`, Crapper verificó que las 3.948 funciones quedan por debajo
de 10. El primer cruce de los 14.787 candidatos de Mutator reunió 11.753
detecciones, 267 equivalencias y 22 sustituciones inválidas. Restaban 2.745
candidatos, incluidos 1.953 sin ejecución registrada para la fuente exacta.
En ese corte quedó comprobado en Chromium que guardar un alias técnico
con espacios internos repetidos conserva su versión. El archivo de esa
corrección registró 350 variantes detectadas, 25 equivalencias y 12
sustituciones inválidas.

Playwright completó 549 de 550 casos de `53d56b8` en su primera pasada.
El navegador devolvió `ERR_NO_BUFFER_SPACE` al leer el módulo de recarga
de Vite en el caso restante. El catálogo aún no había iniciado su carga.
El mismo caso pasó tres veces con las mismas fuentes en un servidor nuevo.
Compilación y formato pasaron en las dos ejecuciones.

El filtro de Stock por sede devolvió las mismas filas en una prueba de
60.000 posiciones. En las muestras de Cogorno y de ubicaciones sin
asignación, la mediana bajó de 68,94 a 32,75 ms y de 92,36 a 31,78 ms,
respectivamente. La muestra sin filtro de sede pasó de 73,15 a 74,44 ms.
El detalle de la medición consta en [DEC-068](../decisions/068-performance-publications.md).

En `306daa2`, pasaron las 1.676 pruebas de Python con cobertura por prueba,
repartidas en seis grupos. Las 3.948 funciones quedaron por debajo de 10 al incorporar
la cobertura focal de Stock y de la caché de fases. El primer cruce de
los 14.786 candidatos de este corte reunió 12.139 detecciones, 276
equivalencias y 22 sustituciones inválidas. Restaban 2.349 candidatos.
Los precios decimales iguales con grafías distintas ahora conservan el
costo de faltantes de Stock. La caché ignora en lecturas históricas los
artefactos con campos inválidos y reconstruye el contenido cuando se lo
solicita. Los ensayos de esta corrección comprobaron que una lectura sana
conserva el `SELECT` y los bytes del contenido. Mutator detectó 62 de las 64
variantes de la caché y comprobó las dos equivalencias restantes.

El navegador completó las 551 pruebas de `cc88a6f`, repartidas en dos
grupos de 276 y 275 casos. Compilación y formato pasaron. El clic
modificado en Inicio abre otra pestaña y conserva la ficha original,
incluidos sus filtros. La prueba reprodujo el cambio indebido de ruta en
la pestaña original antes de la corrección.

Pasaron las 1.721 pruebas instrumentadas de `1cf36bc`, que incluye el
aislamiento de recibos ERP dañados y la lectura compartida entre Salidas
y Stock. En cinco pasadas con 1.024 recibos sintéticos, las aperturas ERP
bajaron de 2.048 a 1.024 y la mediana de 543,35 a 320,17 ms. Coincidieron
las selecciones y las tres consultas de lectura del recorrido válido.
Mutator detectó las 66 variantes de Captura de Oficina. El corte completo
verificó las 3.953 funciones por debajo de 10. Un cruce de sus 14.790
candidatos reunió 12.800 detecciones, 294 equivalencias y 22 sustituciones
inválidas. Restaban 1.674 candidatos.

En `54a3dbf` pasaron 1.776 pruebas de Python. Una cadena de Vida
histórica con contenido dañado vuelve a coincidir con el cálculo completo
al reconstruir su bloque, con el mismo origen. También se verificó que
Compatibilidad reconoce un grado SAE multigrado con espacios sin
registrar una segunda lectura del grado.

En `574460d` pasaron compilación, formato y las 552 pruebas de Chromium.
Anular MP bloquea el envío después de un conflicto. Seguimiento de
alertas bloquea el reenvío después de un resultado incierto y permite
reintentar cuando el servidor confirma el rechazo. Mutator detectó las
47 variantes del archivo de formularios que contiene las correcciones.

El corte `30aacbd` pasó las 1.817 pruebas instrumentadas de Python.
Crapper verificó sus 3.956 funciones por debajo de 10. El primer cruce
de 14.802 candidatos de Mutator registró 13.381 detecciones, 326
equivalencias y 22 sustituciones inválidas. Restaban 1.073 candidatos.
El resumen de Proyección volvió a abrir publicaciones que aún carecían
del contador de códigos pendientes. Capacidad descarta muestras dañadas,
conserva el cero válido y elige el lote vigente con el mismo criterio
que la API.

En `e4e926f` pasaron las 1.833 pruebas instrumentadas de Python. Las
3.957 funciones medidas quedaron por debajo de CRAP 10. El selector de
casos del Panel propagó todas las sedes, conservó la selección al cambiar
de página y distinguió un sistema vacío de un filtro ausente. El corte
cerró las 86 funciones web identificadas en la ronda de cierre.

El cruce por sitio y huella de archivo de `e4e926f` registró 13.946
detecciones, 369 equivalencias demostradas y 22 sustituciones inválidas
entre 14.804 candidatos. En la web se cerraron los 7.268 sitios, con
6.998 detecciones, 248 equivalencias y las 22 sustituciones inválidas.
Quedaban 467 casos en la API, el worker o los paquetes de Python al
consolidar el corte. Las rondas siguientes incorporan las correcciones
de ERP y de la revisión manual de Stock sobre sus nuevas huellas.

La suite normal de la web pasó las 553 pruebas de `509b54f`, repartidas
en cuatro grupos de 139, 138, 138 y 138. Cada grupo pasó compilación y
formato. El commit actualiza la expectativa del filtro de casos al nombre
que recibe la API. Un fallo anterior de Chromium al cargar un módulo y
la expectativa modificada pasaron dos repeticiones aisladas antes de la
ronda completa.

En `22e4263` pasaron 1.881 pruebas instrumentadas de Python. Crapper
volvió a verificar 3.957 funciones por debajo de 10. La siguiente
suite Python pasó 1.946 pruebas en `b72893d`. Incluyó la corrección que
conserva los cupos vigentes al omitirlos en una edición del grupo.
Después se verificó que un renombre conserva el identificador del cupo,
registra la nueva versión y revierte la edición si hay una colisión.

Las pruebas nativas de PostgreSQL 17 reprodujeron lecturas incompletas
de claves publicadas en Proyección y Stock con la colación `es-PE`.
Ficha y Proyección también reproducían una colisión entre padrones
cuando uno era prefijo de otro seguido de `|`. Las consultas nuevas
aplican el prefijo literal y, donde procede, contrastan el padrón
completo. Los tres recorridos de Stock pasaron con `C` e ICU `es-PE`,
incluidos los límites de ámbito, la paginación y las filas por revisar.
Los tiempos y los planes están en la
[memoria de rendimiento](../decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades).

Una campaña general posterior ejecutó 220 variantes de la API, el worker
y Persistencia en fuentes fijadas. Hubo 149 detecciones y 71
supervivientes. El caso de arranque que primero falló al importar
se reprodujo con la web compilada y falló al pedir las rutas de la SPA,
confirmando el efecto de la variante.

La tanda posterior del worker ejecutó 140 variantes. Detectó 88 y registró
52 supervivientes. La variante que agotaba el tiempo al verificar una
captura avanzaba cero días. El ensayo con SQLite verificó que la lectura
original avanza hasta el día posterior al cierre y que la variante queda
en el primer día.
Las pruebas posteriores cubrieron reutilización de lotes, estados finales,
despacho de la cola y recálculo de un vehículo con kilometraje nuevo.
El cálculo de Preventivos podía seleccionar la OT anterior cuando la
base local entregaba la fecha de confirmación sin zona horaria. El
caso del cambio de hora seleccionaba la de las 02:59 UTC sobre la
confirmada a las 03:00 UTC del mismo día. `0340856` interpreta las
fechas que llegan sin zona como UTC y conserva las fechas que ya traen
su zona. Pasaron 15 pruebas focales y las nueve variantes de los
adaptadores afectados se detectaron con el código corregido.
Una ejecución ampliada de 26 casos dio un CRAP máximo de 8,1 en el
archivo. Once variantes adicionales de preparación de estados volvieron
a detectarse sobre la fuente corregida.
Las pruebas del verificador de paridad de próximo MP comprobaron las 16
variantes de `f606817`: 14 detecciones y dos equivalencias. Una campaña
más amplia de scripts ejecutó 112 variantes que las pruebas cargaron en el
mismo proceso. Hubo 81 detecciones y 31 supervivientes. Para los comandos
que las pruebas lanzan en otro proceso se usan copias físicas aisladas.
La primera campaña con copias físicas registró 80 detecciones y 32
supervivientes. Al ejecutar también la paridad de avance con su
referencia versionada resultaron nueve detecciones y nueve supervivientes.
Se conservaron los identificadores completos de los casos parametrizados.
La optimización de próximo MP en `865f0dd` dejó 15 candidatos: 14
detecciones y una equivalencia. Sus tres informes JSON y códigos de salida
coincidieron con la implementación previa al probar 309 padrones sintéticos.

La campaña completa de Catálogo, Workspace y criterios de Alertas
ejecutó 1.240 variantes en 19 módulos. Detectó 1.177 y comprobó 63
equivalencias para las entradas admitidas. En Análisis y Panel se detectaron las 136
variantes de las 19 funciones originales. En los 27 archivos de ese grupo,
incluidos los auxiliares, se ejecutaron 929 de 1.582 candidatos, con
909 detecciones y 20 equivalencias. Otros 653 quedaron fuera de esa campaña.
La tanda adicional de lectores cubrió por completo los 57 candidatos de
`DataOutputs.tsx`. Las cuatro equivalencias de la tanda corresponden a campos
que el contrato de publicaciones siempre incluye en una respuesta exitosa.

En 13 funciones originales de Flota e interfaz se ejecutaron las 82
variantes y se detectaron 81. La fila de criticidad siempre contiene el
botón que enfoca antes de navegar. En ese contexto se comprobó la única
equivalencia. Se cubrieron las 15 ubicaciones sin ejecución inicial con
pruebas de roles, foco, pestañas, enlaces y datos pendientes.
Las 11 funciones restantes de la misma tanda se verificaron con pruebas de
transporte, adaptadores, estado de filtros, navegación y Oficina. El último
recorrido detectó las 11 variantes pendientes de la sesión y del manejo del
historial, incluido el regreso aprobado mientras se limpia un borrador.
Las pruebas directas de navegación y transporte detectaron 188 variantes
en seis archivos. Tres casos añadidos verificaron el foco al volver,
la alternativa cuando falta el origen y la conservación de los filtros.
Detectaron 16 variantes adicionales frente a esa primera tanda.
En Mantenimiento y Workspace, las 18 pruebas de renderizado aprobaron
la línea base con Vite y se detectaron 129 de 249 variantes. Los registros
guardan el testigo de carga de la variante para cada componente.
Dos variantes del historial se confirmaron además con eventos simulados
sin esperas de Chromium. Una abandona el borrador antes de confirmar.
La otra vuelve a bloquear un regreso ya aprobado.

La primera suite web estándar pasó 516 de 517 casos. El caso restante de
Alertas quedó bloqueado al descargar `main.tsx` por `ERR_NO_BUFFER_SPACE`,
antes de montar la aplicación. El caso pasó seis repeticiones aisladas
y el archivo completo pasó sus 11 pruebas. El corte `1598282` aprobó el
build, el formato y las 524 pruebas estándar con un solo Chromium.
El corte `e6ced0c` aprobó build y formato. Su ejecución estándar registró
543 de 544 casos aprobados. Chromium canceló la navegación del caso restante
antes de recibir la página. En la misma copia pasó las cuatro repeticiones
aisladas, incluida la conservación de geometría, filtros y foco.

Las 15 funciones originales de mantenimiento, importación y operaciones
tenían 78 variantes en sus cuerpos actuales. Se detectaron 72 y se
documentaron seis equivalencias. Las cinco variantes que inicialmente
agotaban el tiempo de espera fallaron después en aserciones concretas
de los controles de Excel y los diálogos de mantenimiento. El cuerpo
actual de `ImportReport` no generó variantes.
Las selecciones adicionales ejecutaron 184 variantes, con 182 detecciones
y dos equivalentes. La comparación
de equivalencia de esos dos casos se limita a valores que son `undefined`
o arreglos, que son verdaderos incluso cuando están vacíos. El archivo
`ExcelImportOperations.ts` se ejecutó completo con 31 variantes. Se
detectaron 30 y se comprobó la equivalencia de la restante para
objetos y valores sin dato.

Una tanda de pruebas sin navegador ejecutó 942 variantes generadas por
Mutator en 43 fuentes de la web. Usó 84 pruebas sin fixtures de Playwright,
con sus aserciones originales, sobre una copia estable. Detectó 667 y
registró 266 que sobrevivieron a esa selección. Otras siete bloquearon
el cálculo de geometría y dos produjeron sintaxis inválida al mezclar
operadores de TypeScript. Una campaña específica de geometría verificó
85 variantes. Detectó 84, incluidas las siete de bloqueo mediante
aserciones concretas, y comprobó una equivalencia de orden. El catálogo
del Panel, sus vistas guardadas y la restauración de filtros cubrieron
otras 16 variantes con ocho pruebas de Node.

Las pruebas de búsqueda, filtros repetidos y paginación ejecutaron 136
variantes sobre seis archivos. Detectaron 133. El cambio de operador en
`textSearch` trata la cadena vacía igual que la ausencia de texto para las
entradas admitidas. Dos cambios de umbral en el offset solo distinguen
entre cero y cero con signo, que representan la misma página al serializar
la consulta. Las cifras de las campañas pueden solaparse por variante.

La búsqueda compartida en Python y su adaptador SQL ejecutaron sus 78
variantes. Las pruebas detectaron 56 en el núcleo, y una comprobación
confirmó que la variante que impide avanzar en el patrón no termina con
un texto no vacío. El adaptador detectó 20. La última variante cambia
la constante seleccionada dentro de `EXISTS`, que depende de la presencia
de filas. Pasaron 68 pruebas, con verificaciones adicionales de arreglos
JSONB en PostgreSQL 17 temporal.

Las pruebas HTTP del Panel comprueban la inclusión de ambos límites de fecha,
la identidad de familia y padrón en el ranking y los filtros admitidos por
dominio. Se detectaron las 11 variantes dirigidas a esas decisiones. En el
archivo de agregación de tarjetas se ejecutaron sus 51 variantes. Se
detectaron 49 y los dos valores por defecto restantes eran equivalentes
porque el código lee otros elementos de esas tuplas.

Las pruebas HTTP detectaron las 43 variantes elegidas de Publicaciones,
Stock y kilometraje de intervención. Cubrieron el estado de importación,
el rechazo de una fuente congelada de otro lote, el reintento de Stock
y los límites de fechas e identidad. Pasaron las 28 pruebas de esos tres
archivos. El worker probó las 48 variantes de `worker_lock`, `main`,
`movement_publication` y `phase_blocks`. Detectó 46 y comprobó las otras dos
por la cardinalidad de los identificadores reservados y de los pares de
bloques. Las 20 pruebas cubrieron también la espera durante el mantenimiento,
las conexiones invalidadas y la reconstrucción selectiva del bloque afectado.

Dos pruebas HTTP posteriores del Panel verificaron los límites inclusivos,
la intersección de filtros, el sistema vacío y la publicación fijada.
Detectaron 11 variantes y dejaron `scope_conditions` en CRAP 7. El worker
detectó diez variantes de reutilización de alertas, con tres pruebas de
huellas y rechazo de evidencia de otro lote o incompleta.
Dos pruebas del plan de componentes detectaron ocho variantes sobre la
familia inicial y las actividades activas con tipo definido.
Cinco consultas de la Mesa verificaron la selección del sistema sin
emitir escrituras. Se detectaron tres variantes y se comprobó que una
cuarta conserva el resultado para los dos formatos de grupo admitidos.
Tres casos de escritura detectaron siete variantes de compatibilidad,
desvinculación y consumo. Verificaron los cambios de versión y que las
reglas de otra variante o componente se conservan.
Las pruebas del recorrido de navegación de los smoke detectaron las
ocho variantes de sus controles de escritorio y móvil.

Una prueba posterior reprodujo el rechazo inesperado de una caché de fases
con un decimal inválido dentro de un artefacto gzip válido. El lector común
ahora lo clasifica como contenido dañado. Cada ruta de lectura puede volver
a calcular, descartar o reparar el artefacto. Pasaron 18 pruebas y Mutator
detectó las 12 variantes seleccionadas en `9d4ed54`.

En una publicación histórica de 90 días, la búsqueda de demanda ignoraba
el filtro de la URL. La corrección `27a8524` aplica el contrato de búsqueda a
código, descripción y componente, antes de contar y paginar. Pasaron ocho
pruebas HTTP. Mutator detectó los siete sitios pendientes seleccionados de
la versión anterior y la variante del ajuste. La función quedó en CRAP 7,0957.
En Proyección, una salida ERP sin unidad o con unidades mezcladas
podía alimentar una necesidad con la unidad del plan. El ajuste
`6098d0f` conserva el código y la evidencia, deja la necesidad en
Por resolver y omite la cantidad resuelta y el costo. La cantidad
y unidad del plan siguen disponibles como contexto HTTP. Pasaron
38 pruebas. Mutator ejecutó los 111 sitios del módulo, con 107
detecciones, tres equivalencias demostradas y una muestra pendiente.
La firma de Proyección, Selección e Histórico incluye el módulo corregido.
En Alertas, una ausencia comprobada podía quedar registrada con el
último estado conocido de detección. La reaparición se asignaba al mismo
episodio. `ca39053` registra la ausencia y su corte. Un retorno con datos
nuevos abre otro episodio, el mismo corte conserva el episodio, y la
indeterminación conserva el último estado comprobado. Pasaron 32 pruebas
instrumentadas. Mutator detectó 104 de 105 variantes del archivo exacto.
La restante es equivalente porque todo episodio publicable es positivo.

En Compatibilidad, una publicación previa con huellas ausentes o con
formato incorrecto podía interrumpir el recálculo. `d938e0e` reconstruye
los resultados que necesitan una huella válida. Con el lote sintético
de 14 evaluaciones se comprobó que se reutilizan las 14 si siguen
vigentes. La ausencia de la huella de un padrón recalcula dos y la
ausencia de la huella de una política recalcula siete. También se
verificó la reconstrucción completa con un mapa ausente o inválido.

En Oficina, `2fbc429` corrige la verificación de las entradas del
respaldo para rechazar también un enlace cuyo destino está dentro de
la misma carpeta. Con archivos sintéticos se verificaron el cifrado,
la huella, la exportación y la recuperación local. Mutator detectó
las 41 variantes de la primera tanda del lector, incluido el contrato
con la API de protección de claves de Windows.

En el Panel, `8009c31` comparte el cálculo de los intervalos de
comparación entre el núcleo y el lector HTTP. Se comprobó que el
primer día representable entra solo en el período actual. Si hay un
solo día anterior disponible se conserva ese día. Los rangos
habituales mantienen ambos intervalos completos. Pasaron 118 pruebas
del Panel. Mutator detectó 301 variantes del núcleo y se comprobaron
tres equivalencias.

La cuadrícula de Análisis cerró sus 265 variantes, con 262 detectadas
y tres equivalentes. Se observaron gestos, cancelación y persistencia
en 23 casos de Node y cuatro recorridos de la app compilada en
Chromium. El navegador reprodujo la detección de cuatro de los
mutantes de gestos. Se cerraron otras 137 variantes de la página de
componente y el selector de tarjetas, con 133 detectadas y cuatro
equivalentes.

El editor de Planes comparaba los códigos unidos con un separador.
`5594b2c` distingue un código con `|` de dos códigos separados y
conserva la comparación sin depender del orden. Se reprodujo el botón
Guardar ausente antes del ajuste. Pasaron seis recorridos de Chromium
normales y seis instrumentados. Mutator detectó las 22 variantes del
lector ampliado del Panel y las 148 del módulo de respaldos de Oficina.

En Líquidos, `453962e` acota al calendario admitido las ventanas del
ranking, histórico y su caché de recorridos. Se verificaron enero del
año 0001, el cierre del año 9999 y los rangos habituales. Pasaron 86
casos de cinco especificaciones y la caché. Se detectaron 203 variantes
del núcleo y las 21 de la caché. La variante restante del núcleo es
equivalente porque la condición anterior ya excluye el cero.

En Stock, `c50dbba` comprueba las fuentes fijadas antes de reutilizar
una cobertura exacta. Los casos de corrida fallida, sin fecha de
publicación o de otro producto se rechazan incluso si existe una
cobertura anterior. Se midieron dos consultas adicionales por clave
primaria en una sesión nueva de SQLite, sin escrituras ni escaneo de
hechos de Stock y Demanda. Las solicitudes que materializan o asocian
una cobertura ya comprobaban esas dos filas.

En Demanda histórica, `66cdce4` aplica a los recorridos inválidos la
misma ventana de 90 días que usa el promedio de Proyección, anclada
en la última lectura vigente. Las publicaciones anteriores se actualizan
al recalcularlas y publicarlas desde el worker. La huella de la fase
incorpora la fuente corregida. Mutator detectó 113 variantes y se
comprobó una equivalencia en el núcleo.

En Paquetes MP, `8f4db3c` reconoce los MP explícitos tras normalizar
los espacios y conserva cada MP una sola vez por fila. Una sola fila
puede seguir aplicando a distintos MP. Los 34 candidatos del módulo
quedaron detectados y pasaron 96 pruebas de Paquetes, Planes y lectores.

En Capturas de Oficina, `4879ae5` exige que cada comprobante diario
corresponda a la fuente y al día de su ranura. Se reprodujo el encolado
de un par con un archivo omitido y de un par con evidencia del día
incorrecto. La consulta usa el mismo índice único por identidad y las
dos lecturas se conservan. En el diagnóstico nativo, `cdfc873` reporta
un error si la API no llega a responder con éxito después de sus
intentos de arranque. Se verificaron rechazo, recuperación y cierre
con procesos y certificados sintéticos.

`01fb21e` excluye el rótulo de clasificación pendiente al inferir
frecuencias iniciales. La prueba del worker pasó de registrar dos
frecuencias y auditorías a una correspondiente a la clasificación
explícita. En Ficha, `9b567cd` conserva la frecuencia operativa exacta
del código planificado aunque exista un control independiente para
otra familia. `35d10d6` aplica el mismo alcance al aviso de frecuencia
en Catálogo. Se verificaron los casos en el núcleo y en los lectores.

Intervenciones podía enviar una segunda anulación al intentar enviar
el formulario tras una respuesta incierta. `8d4091b` aplica la misma
guarda al formulario y al botón. Pasaron diez pruebas instrumentadas,
incluidos el rechazo de un segundo envío y el reintento tras un conflicto.

La API y el worker de Excel comparten el selector de lote base desde
`1bf191b`. Con fechas empatadas, ambos usan el mismo desempate y el
worker sigue consultando una sola clave primaria. `f292686` compara
fechas de Salidas usando la evidencia publicada o las fechas y seriales
distintos de lotes heredados. Con 8.192 filas sintéticas en SQLite y
PostgreSQL, la ruta de legado devolvió tres candidatos y la ruta de
evidencia publicada resolvió la fecha con una consulta.

La comparación de OpenAPI entre `0f0186b` y `f7d336c` conservó las 137 rutas y
sus esquemas. Coincidieron las 144 respuestas de la matriz HTTP sintética
de Análisis, Ficha, Preventivos y Stock.

Un enlace histórico del Panel podía enviar un alcance de componente al
Historial preventivo, que responde con 422. Cambiar un filtro de una
tarjeta también podía borrar el alcance compartido. En `3e7886a` cada
lector compatible hereda el marcador sin expandirlo en la URL. Los
filtros explícitos y el borrador conservan el alcance de las otras
tarjetas al cambiar de vista o guardar. Pasaron diez pruebas de Node
y dos de Chromium, con seis variantes de Mutator detectadas.
La campaña completa del modelo del Panel ejecutó 32 variantes. Detectó
31, incluida la métrica que restaura cada enlace. La selección de período
restante admite solamente cadenas válidas que nunca están vacías.
En las gráficas del Panel se ejecutaron las 228 variantes. Se detectaron
225 y se demostraron tres equivalencias. Los recorridos comprobaron el
texto de los puntos, los umbrales de ancho, el teclado y el cambio de
tamaño cuando la figura aún no existe.
Las pruebas del lector ampliado detectaron sus 15 variantes, incluidas
las que distinguen tablas, cronologías y gráficos de líneas.
El lector ampliado, la evolución mensual, los filtros de tarjeta y
el detalle de Repeticiones se verificaron separadamente. En Alertas
operativas se ejecutaron 148 variantes, con 137 detectadas, siete
equivalentes y cuatro sustituciones con sintaxis inválida. Las pruebas
comprobaron el HTML renderizado y ejecutaron las acciones de guardado
y publicación con respuestas de red y caché simuladas.
El cálculo diario del Panel avisaba de un recorte aunque hubiera
devuelto todos los períodos, cuando había exactamente 500. En
`f2af445` el aviso aparece al omitir períodos. Pasaron 39 pruebas y
se detectaron ocho variantes. Los casos también distinguieron un
mes sin observaciones de un costo registrado en cero o desconocido.
El corte pasó además un caso HTTP de agrupación y volvió a dejar las
3.942 funciones por debajo de CRAP 10 con cobertura de fuente exacta.
En el corte de 73 pruebas instrumentadas del Panel y sus lectores, 72
pasaron en la primera ejecución. Chromium interrumpió la navegación
inicial del caso restante antes de registrar solicitudes HTTP. Ese
recorrido pasó las tres repeticiones aisladas en el mismo código.

Dryer señaló once pares en `1598282`. Siete corresponden a las migraciones
históricas descritas más abajo. Tres pares coinciden en forma y responden a
decisiones independientes. El historial de Catálogo traduce acciones de un
plan y Campañas valida la pestaña de una ruta. Compatibilidad comprueba la
versión de la edición y el estado activo de la regla en funciones separadas.
El aviso de una operación del plan y el estado publicado del MP proceden de
resultados diferentes. El cuarto par se unificó después en `f7d336c`. Ficha
y Programación usan el mismo aviso de lectura y conservan sus propios
títulos y datos al reintentar. Ese corte pasó 80 pruebas instrumentadas de
Ficha, Programación y sus diálogos. Salidas y Repeticiones comparten el grupo de
enlaces de sus detalles desde `e611eca`, verificado con 20 recorridos y 18
variantes detectadas.

El recorrido web instrumentado de `5bc39af` aprobó 379 pruebas.
Tres aserciones fallaron porque Vite inició y canceló una primera
solicitud al montar la vista. En Ficha se pasó a verificar la
secuencia de solicitudes completadas y se siguieron comprobando
los filtros de todos los intentos. En Stock, la captura del
simulador aparece al simular el POST incierto y su recuperación
se verifica mediante el historial. Las tres pruebas corregidas
pasaron tres repeticiones cada una, con un Chromium y sin cambiar
el código de la aplicación.

La segunda ejecución completa de Python pasó 1.103 pruebas en
`16ebfc3`. Después, la prueba dirigida documentó la espera de
salud de la sonda nativa ante errores transitorios. Ruff y Alembic
volvieron a pasar. Se verificó que el diff acumulado conserva las
migraciones, las referencias legacy y los datos fuera de Git.

Los cinco smoke de la copia activa pasaron después de alinearlos
con las rutas canónicas. Se comprobaron Programación, Alertas,
Importaciones, Análisis, Ficha, Catálogo y Compatibilidad con la
compilación web verificada. Los recorridos permitieron GET y HEAD.
Compatibilidad permitió también el POST del simulador que calcula
un resultado sin guardar cambios. Se conservaron los registros y
las capturas fuera de Git.

En la muestra adicional de 20 mutaciones del lector y los
editores de Compatibilidad en `3584eb4` se detectaron 11 y
sobrevivieron nueve. La prueba nueva recorre el catálogo y
los alias mediante HTTP, verifica la identidad guardada y
cubre cinco causas distintas de rechazo y el control de versión.
Las ocho mutaciones dirigidas de esas condiciones quedaron
detectadas.

En las vistas web de Ficha y Componentes críticos se ejecutaron
237 variantes y se comprobó la equivalencia de cinco según el contrato
de publicación. Las demás se detectaron en pruebas de render de React
o de los callbacks con red, caché y foco simulados. En la tarjeta de
próximo MP se ejecutaron 103 variantes. Se detectaron 100, una fue
equivalente para los tipos de grupos permitidos y dos no compilaban.
La prueba de orden comprobó los empates con un algoritmo de ordenación estable.

Una revisión de Excel con cabecera gzip válida y bloque comprimido
inválido podía interrumpir la importación al recuperar filas o índices
preparados. `118490d` vuelve al Excel en el primer caso y descarta el
índice en el segundo. Las dos pruebas fallaron en el código previo y
pasaron tras corregir los lectores. El grupo de Importación aprobó sus
35 pruebas, incluyendo la conservación de fechas, horas y duraciones. El módulo
quedó con 20 detecciones y dos equivalencias de serialización interna
comprobadas por los lectores.

Pasaron las 38 pruebas de contratos. Distinguen los límites inclusivos,
la unicidad de códigos, los tipos de alertas, las identidades de
actividades y la tolerancia de cinco minutos en capturas de Stock. Mutator
detectó las 53 variantes de seis módulos de contratos. Pytest con la
fuente mutada reprodujo las nueve detecciones de Stock.

Se ejecutaron 450 variantes con los casos de cobertura de la API, el worker
y los paquetes. Se detectaron 227 y quedaron 223 supervivientes. En la
pantalla de Compatibilidad se ejecutaron 332 variantes con Chromium y las
respuestas HTTP de las pruebas. Se detectaron 113 y TypeScript confirmó
10 sustituciones inválidas. Las 209 restantes siguen abiertas en esa tanda.

Capturas y Carga detectaron sus 114 variantes. Las pruebas usaron archivos
Excel sintéticos. La comprobación de Capturas mantiene un límite de 4 MiB
al leer el inicio de una hoja. La variante que cargaba el libro completo
asignó 10.078.436 bytes para devolver las mismas filas de ese inicio.
Manifiestos y Tablas detectaron sus 28 variantes.

En diez módulos de la web de Stock se ejecutaron 314 variantes. Se
detectaron 313 con render de React, parámetros y callbacks. Se comprobó
una equivalencia del valor de foco que devuelve `findIndex`.

Las 15 variantes de la caché de Catálogo se detectaron mediante tres
pruebas HTTP. Dos solicitudes de la misma revisión comparten un solo
cálculo. La caché conserva los trabajos anteriores activos, libera
las entradas terminadas y rechaza con 409 si la revisión cambia durante
la lectura. La prueba del Catálogo conserva el orden de búsqueda ERP,
los filtros exactos y la paginación tanto con fuente cruda como preparada.

Las 21 variantes de los lectores del costo de casos y órdenes repetidas
quedaron detectadas. Las pruebas distinguen costo de evidencia, costo de
la última orden, campos desconocidos, multiplicidad, razón y límites
inclusivos del filtro de líquidos.

## Correcciones comprobadas

| Superficie | Problema o cambio | Evidencia |
| --- | --- | --- |
| Ficha, Panel y demás lectores | Los lectores fijados y el estado de publicación reconocen únicamente resultados publicados con fecha. Los filtros de la flota se preparan una vez por petición. | Pruebas HTTP de cobertura, detalle fijado, filtros y totales. |
| Catálogo y compatibilidad | La corrección agrupada separa la validación de los códigos, la reasignación de equivalencias, las frecuencias, los cupos, las variantes y la auditoría. Se conserva la transacción original. | 66 pruebas de los módulos de componentes, preventivos y compatibilidad. |
| Publicaciones y cola | El worker registra la publicación y la finalización del trabajo en la misma transacción. Centraliza la toma del trabajo y recupera interrupciones respetando solicitudes posteriores. | PostgreSQL 17 con recálculo parcial y completo, pruebas de la cola y mutación dirigida. |
| Importación | Los manifiestos rechazan entradas duplicadas. Capturas simultáneas con el mismo recibo reutilizan el paquete. El normalizador reconoce identificadores y cantidades no finitas en la frontera de entrada. | Pruebas de manifiestos, revisiones de Excel y escritura y lectura de filas preparadas. |
| Reglas de negocio | La conciliación indexa las anulaciones. Las tarjetas conservan las identidades de componente, sistema y padrón. | 2.000 comparaciones de conciliación y 1.464 casos de Panel. CRAP 6 para ambas funciones de entrada. |
| Navegador | Cancelar restaura filtros de tarjetas. Cambiar de publicación mantiene las filas vinculadas a la consulta activa. Los retornos contextuales y la paginación tienen una sola implementación. | Suite completa de 290 pruebas antes de la corrección del sondeo. El sondeo que se detenía tras un 503 se comprobó con 23 pruebas focales. |
| Arranque y scripts | Los contratos JSON compartidos invalidan el build web. El inicializador de líquidos sigue el origen publicado de movimientos incluso tras publicar Alertas. | La prueba del inicializador cubre vista previa, aplicación, segunda aplicación y trazabilidad del trabajo solicitado. |

Las cifras de rendimiento, el tamaño de las muestras y las oportunidades
pendientes están en la [memoria de rendimiento](../decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades).

## Coincidencias en la historia de la base de datos

Se conservan los siete pares por decisión del responsable del proyecto. Cada
archivo describe un paso para pasar la base de una versión a otra. Se parecen
porque varias tablas se crean o se retiran con la misma secuencia de operaciones.
Por ejemplo, las revisiones 0009 y 0010 quitan un índice y una tabla al volver
atrás, pero cada una actúa sobre su propia tabla. Conservar estos archivos permite
que una instalación nueva siga los mismos pasos que una instalación anterior.
La comprobación de duplicados seguirá señalando esos siete parecidos.
La comparación con el commit inicial confirmó que se conservaron todos los
archivos de migración. Alembic comprobó el esquema de PostgreSQL local
y no encontró cambios de estructura pendientes.

También se probó el recorrido completo en una base temporal vacía de
PostgreSQL 17. Alembic aplicó las 42 migraciones, revirtió las 42 y volvió
a aplicarlas. Tras cada instalación comprobó que el esquema coincidía con
los modelos de la aplicación. Todo el ensayo se hizo sobre esa base temporal.

La verificación de Mutator ejecutó 657 variantes de las migraciones y de su
configuración de Alembic. Detectó 622 mediante el esquema resultante, el
rechazo de un caso con datos sintéticos o el SQL generado sin conexión.
Se comprobaron 35 equivalencias. En 33, la clave primaria impone que la
columna sea obligatoria. Las otras dos generaban el mismo SQL al cambiar
el valor de referencia de nulabilidad en una conversión entre JSON y JSONB.
El caso con datos sintéticos confirmó que la segunda migración rechaza una
actualización antes de retirar alertas existentes.

| Revisiones de Alembic | Similitud | Qué hace cada revisión |
| --- | ---: | --- |
| 0004 y 0008 | 1,00 | Al retroceder, quitan columnas diferentes de la tabla de estado preventivo. Un grupo guarda el paquete del próximo MP y el otro la Ficha del vehículo. |
| 0009 y 0010 | 1,00 | Al retroceder, cada una quita el índice y la tabla que creó. Una corresponde a intervalos de secuencia y la otra a políticas de componentes independientes. |
| 0007 y 0010 | 0,87 | Crean tablas operativas con sus índices. La primera guarda clasificaciones y frecuencias. La segunda guarda controles independientes. |
| 0031 y 0032 | 0,87 | Al retroceder, quitan índices y tablas propios de dos áreas diferentes, cuentas y sesiones de oficina por un lado y capturas de fuentes por el otro. |
| 0023 y 0029 | 0,84 | La primera crea los ajustes de la mesa de componentes. La segunda crea los mínimos heredados. Ambas registran al actor que actualiza los ajustes. |
| 0007 y 0009 | 0,81 | Crean registros editables con índices de actividad. La primera gestiona clasificaciones y frecuencias y la segunda los intervalos entre mantenimientos. |
| 0011 y 0012 | 0,81 | Al retroceder, la primera retira los movimientos de Análisis. La segunda retira los casos repetidos, sus políticas y las columnas que añadió a movimientos. |
