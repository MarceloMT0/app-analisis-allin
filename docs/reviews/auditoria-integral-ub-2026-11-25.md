# Auditoría integral de Allin · 25 de noviembre de 2026

La revisión parte de `ac8fcd5` y se integra en `codex/auditoria-integral-ub`.
La publicación conjunta queda pendiente hasta el cierre. El historial de commits
de la rama registra las correcciones y sus comprobaciones. Las mediciones, las
copias instrumentadas y las trazas permanecen en el almacenamiento local.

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

| Revisiones de Alembic | Similitud | Qué hace cada revisión |
| --- | ---: | --- |
| 0004 y 0008 | 1,00 | Al retroceder, quitan columnas diferentes de la tabla de estado preventivo. Un grupo guarda el paquete del próximo MP y el otro la Ficha del vehículo. |
| 0009 y 0010 | 1,00 | Al retroceder, cada una quita el índice y la tabla que creó. Una corresponde a intervalos de secuencia y la otra a políticas de componentes independientes. |
| 0007 y 0010 | 0,87 | Crean tablas operativas con sus índices. La primera guarda clasificaciones y frecuencias. La segunda guarda controles independientes. |
| 0031 y 0032 | 0,87 | Al retroceder, quitan índices y tablas propios de dos áreas diferentes, cuentas y sesiones de oficina por un lado y capturas de fuentes por el otro. |
| 0023 y 0029 | 0,84 | La primera crea los ajustes de la mesa de componentes. La segunda crea los mínimos heredados. Ambas registran al actor que actualiza los ajustes. |
| 0007 y 0009 | 0,81 | Crean registros editables con índices de actividad. La primera gestiona clasificaciones y frecuencias y la segunda los intervalos entre mantenimientos. |
| 0011 y 0012 | 0,81 | Al retroceder, la primera retira los movimientos de Análisis. La segunda retira los casos repetidos, sus políticas y las columnas que añadió a movimientos. |
