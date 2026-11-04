# Optimización de Allin: implementación y contraste

Auditoría de referencia: [22 de octubre](performance-audit-2026-10-22.md).
Implementación iniciada el 22; verificación final continuada el **23 de octubre de 2026**
(America/Lima). Decisión: [DEC-068](../decisions/068-performance-publications.md).

## Alcance conservado

Se implementaron las seis etapas y las correcciones de los 28 hallazgos. Se mantienen
la distribución, barra lateral, colores, reglas del núcleo, correcciones sobre Excel,
publicación transaccional y todos los cálculos/auditorías anteriores. No se archivó ni
eliminó historia ni se escribió en Excel. Los servicios intervenidos pertenecen a esta
copia: API 8002, PostgreSQL 5434, Compose `appallin-analisis`.

Los resultados temporales son observaciones de localhost, no garantías de producción.
La auditoría original usó tres muestras; el contraste HTTP usa 20 por operación y 100
en cuatro lecturas principales, con dos lecturas de preparación. Los percentiles solo
se informan para esas 100 muestras. Primera petición no equivale siempre a caché fría:
algunas rutas comparten catálogo; se registra también el arranque con caché de proceso nueva.
Las publicaciones nuevas de contraste tienen las mismas entradas y productos que la
publicación de referencia. Se verificó mediante hashes y conteos, no solo por apariencia.

## Consultas y cliente

La evidencia privada reproducible queda en `data/local/performance-optimization-20261022/`.
Los scripts versionados son `scripts/benchmark_performance.py`,
`apps/web/scripts/benchmark-performance.mjs`, `apps/web/scripts/benchmark-navigation.mjs`
y `scripts/check_calculation_reuse.py`.
No se incorporan sus respuestas, identificadores, capturas ni datos reales a Git.

| Operación | Antes, mediana ms | Después, mediana ms | p95 ms (100 muestras) |
| --- | ---: | ---: | ---: |
| Detalle de componente | 2415.3 | 26.0 | 32.1 |
| Sin clasificar (bandeja) | 2848.6 | 33.6 | 43.0 |
| Códigos ERP | 790.1 | 28.1 | — |
| Búsqueda de códigos | 1458.5 | 38.1 | — |
| Planes por familia | 2231.4 | 62.6 | — |
| Compatibilidad (adaptador completo) | 1385.4 | 96.1 | — |
| Ficha por componente | 1223.6 | 20.2 | 27.0 |
| Comparación crítica | 803.4 | 85.1 | — |
| Análisis general (caliente) | 632.5 | 12.9 | — |

La configuración separada de compatibilidad responde en 64.1 ms (p95 84.6); las propuestas en 12.1 ms.
La simulación final reutiliza el catálogo efectivo: mediana 90.7 ms
en 20 muestras y dos preparaciones (527,3 ms en la auditoría). Sus resultados siguen
procediendo del mismo evaluador del núcleo. La serie final está en simulation-final.json;
la serie HTTP previa a este último ajuste conserva su medición anterior.
El estado pequeño responde en 26.6 ms. Tres consultas simultáneas de Componentes devolvieron HTTP 200;
sus tiempos se conservan en el informe privado y no acreditan capacidad multiusuario.

| Estructura / descarga | Antes | Después |
| --- | ---: | ---: |
| Datos iniciales de Proyección, sin comprimir | 4.433.806 B | 16.470 B |
| DOM inicial de Proyección | 16.171 elementos | 614 elementos |
| JavaScript inicial | 543,0 kB | 309,9 kB |
| CSS inicial | 178,6 kB | 128,6 kB |

Resumen (790 B), primera página de vehículos (6.482 B) y demanda (9.198 B) componen
los 16.470 B de Proyección; los repuestos se recuperan aparte. Los tamaños de JS/CSS
son del recurso inicial, no la suma de todos los módulos diferidos. Los originales de
las ilustraciones permanecen guardados; la respuesta HTML obliga a revalidar, los assets
con hash son inmutables y los datos operativos se sirven private, no-store.

Tras reiniciar el proceso, la primera lectura del detalle de Componentes tomó 1.059,9 ms
y la mediana de las 20 siguientes 29,2 ms. Análisis general tomó 602,6 ms en primera
petición y 13,9 ms después. Por ello, los tiempos calientes no se presentan como tiempos
de primera visita. El arranque sin preparar de nuevo, con PostgreSQL ya saludable,
tomó 12,3 s y omitió instalación, migración y build; arrancar Docker frío tiene otro coste.

La revisión adicional de Alertas redujo su mediana de 437,0 a 30.6 ms en esta campaña.
El paquete MP individual conserva trabajo propio: mediana 358.3 ms; no es una lectura de configuración de Componentes.

Las aperturas repetidas midieron:

| Recorrido | Muestras calientes | Mediana utilizable, ms | p95, ms | Muestras con tareas >50 ms |
| --- | ---: | ---: | ---: | ---: |
| home | 20 | 77.4 | — | 0 |
| workspace | 100 | 296.9 | 324.7 | 0 |
| ficha-components | 20 | 187.5 | — | 0 |
| analysis | 20 | 173.7 | — | 0 |
| preventive | 20 | 195.2 | — | 0 |
| projection | 100 | 262.9 | 328.8 | 0 |

La transferencia total de recursos de Inicio fue 221.242 B, frente a 7.372.572 B de la auditoría.
El navegador usa rutas bloqueadas para impedir escrituras; Playwright desactiva con ello
la caché HTTP del navegador. Las repeticiones calientan cachés del servidor y no simulan
un dispositivo móvil lento ni una red de producción. Cada recorrido tiene además una
primera visita separada de su mediana. Utilizable significa contenido real visible,
incluidos códigos en la mesa; networkidle incluye una espera adicional de 500 ms y no
se usa como tiempo de renderizado.

La pasada final de nueve pantallas y los 280 recorridos repetidos no registraron tareas
mayores de 50 ms. Una pasada previa de Inicio sí registró 75 y 59 ms; la repetición sin
esos eventos no acredita un límite universal. Las capturas de Inicio, Componentes y
Proyección a 390 px no tuvieron desbordamiento horizontal. Proyección hizo cero
consultas de repuestos antes de abrir y una al desplegar el primer vehículo.
Al cerrar volvió de 647 a 614 elementos y al reabrir conservó una sola
consulta: el detalle se reutilizó desde la caché.

Proyección conserva los indicadores y demanda del lote completo; los filtros afectan
solo su lista/contador de vehículos. Las páginas fijan `calculation_id`; una publicación
nueva ofrece actualizar toda la vista. No se consultan repuestos antes de desplegar
un vehículo. Cerrar desmonta su contenido y mantiene los datos en caché.

La mesa separa configuración/bandeja y mantiene formularios durante búsquedas. Los
resultados anteriores se conservan mientras llega otra consulta; las acciones sensibles
al lote y revisión no se habilitan sobre una respuesta obsoleta. Propuestas de aceite se
consultan al abrirlas y se cachean por lote, evidencia y revisiones de catálogo/declaraciones.

## Cálculo, equivalencia y crecimiento

Dos ejecuciones sucesivas con las mismas entradas dieron:

| Ejecución | Tiempo | Comportamiento |
| --- | ---: | --- |
| Completa forzada | 184,31 s | Calcula todas las fases y publica productos nuevos |
| Reutilizada | 33,46 s | Referencia Análisis, Histórico, Salidas Repetidas y Proyección |

La reducción de esta ejecución reutilizable fue del 81,8 %. No significa que cualquier
edición tarde 33 segundos: las dependencias modificadas invalidan sus fases y una
importación nueva requiere lectura/cálculo. El cálculo completo anterior rondaba
185–227 s; no se presenta una mejora general del cálculo frío como ya conseguida.

Se contrastaron seis productos completos: estado preventivo, movimientos de Análisis,
intervalos históricos, resúmenes históricos, casos de salidas repetidas y proyección.
Coincidieron sus hashes/conteos, tanto entre completa/reutilizada como con el resultado
anterior a la optimización. Las explicaciones públicas de compatibilidad también coincidieron.

Las entradas se capturan con REPEATABLE READ y una instantánea inmutable. Las firmas
incluyen fuentes realmente leídas, operaciones pertinentes y versiones del núcleo/worker.
Los artefactos usan JSON tipado con lista cerrada de tipos y gzip; no usan pickle.
Los productos reutilizados conservan referencias explícitas a su publicación original.
Los consumidores no consultan el último resultado independiente de cada tabla.

La ejecución completa registró: lectura 7,34 s; eventos 19,88 s; Análisis 13,84 s;
salidas repetidas 44,32 s; Histórico 8,67 s; inserción/modelos de consulta 65,77 s.
En la reutilizada, referencias de salidas repetidas e Histórico costaron unos 7 y 4 ms,
sin descargar/descomprimir sus artefactos. Inserción/preparación bajó a 4,84 s.
El pico de memoria del proceso fue 2,68 GiB, acumulado durante el ensayo; no se dispone
de un pico anterior comparable y no se afirma una reducción de memoria ni ausencia de fugas.

Compatibilidad comparte perfil por padrón y declaración por código, manteniendo evidencia
específica por cruce. En el primer contraste, el JSON de las filas de resultados bajó
de 8.641.149 a 5.621.920 bytes (34,9 %). Es tamaño de payload, no espacio total de tablas,
índices, perfiles y declaraciones. Las publicaciones antiguas conservan su formato y lector.
En la última publicación compacta, los 5.562 cruces ocupan 5.621.920 B de JSONB,
los 309 perfiles 470.455 B y las 18 declaraciones compartidas 18.986 B: 6.111.361 B
en esos tres payloads, excluyendo columnas restantes, índices y overhead físico.
No hay política de borrado/retención automática. La nueva compatibilidad medida tomó
aproximadamente 1,52 s entre captura, evaluación y publicación.

## Cobertura de los 28 hallazgos

| Hallazgo | Corrección aplicada y verificación |
| --- | --- |
| H01 | Catálogo efectivo único por lectura; frecuencias reciben el catálogo ya construido. Mapas por código/componente/sujeto. |
| H02 | Resumen ERP por lote con descripciones, conteos, fechas y procedencia; preparado en worker, usando normalización/orden del núcleo. Equivalencia e idempotencia probadas. |
| H03 | Bandeja independiente sin detalle pesado ni frecuencias; prueba que impide llamar al constructor de detalle. |
| H04 | Códigos observados y evidencia se leen de tablas resumidas con clave lote/código; las búsquedas no recorren movimientos originales. |
| H05 | Ficha publica filas/resúmenes por componente/padrón, con filtros y paginación SQL; comparación lee solo componentes elegidos. |
| H06 | Resumen, vehículos, demanda y repuestos separados; páginas 25/50, máximo 100 y publicación explícita. Lector completo anterior conservado. |
| H07 | Repuestos se consultan/montan al abrir y se desmontan al cerrar. Pruebas y navegador confirman ausencia de detalle inicial. |
| H08 | Instancias Intl compartidas para números, moneda y fechas es-PE; conservadas fechas sin hora. |
| H09 | Identidad mínima desde la lista permite iniciar bandeja sin esperar detalle. Un sistema ambiguo sigue exigiendo elección. |
| H10 | Configuración/resultados/propuestas independientes; caché de propuestas por dependencias, consulta bajo demanda y revisión humana. |
| H11 | Revisiones transaccionales por dominio y construcción de catálogo coordinada por clave, sin bloqueo global durante el trabajo. Corrección técnica no invalida catálogo ajeno. |
| H12 | Opciones/rangos de Análisis publicados y agregaciones cacheadas por publicación/filtros; conservados agregados SQL. |
| H13 | Gzip desde 1 kB, nivel 5; negociación, Vary, 304 y exclusión de archivos ya comprimidos probados. Caché HTTP explícita. |
| H14 | Cinco ilustraciones WebP en 384/768 px, con transparencia, srcset y dimensiones; originales retenidos y revisión visual escritorio/móvil. |
| H15 | React.lazy/Suspense por módulo y diálogos pesados; navegación disponible, recuperación de fallo de descarga y foco verificados. |
| H16 | Estado pequeño compartido a 3/30 s y pausa oculto; eliminados intervalos de documentos, incluidos seis de Ficha encontrados en la revisión final. Prueba de reloj confirma reposo y cambio de cálculo. |
| H17 | Cancelación combinada con timeout de 20 s; lectura SQL limitada a 15 s por transacción HTTP y error 504. Worker separado, sin reintentos de escrituras inciertas. |
| H18 | Capturas consistentes, firmas por fase y referencias inmutables a productos; contraste real completa/reutilizada sin diferencias. |
| H19 | Agrupación de pendientes, debounce 2 s máximo 10, disparadores conservados y lote solicitado/efectivo explícitos; probada recuperación con sucesor pendiente. |
| H20 | ID de petición, Server-Timing, SQL/filas conocidas/desconocidas, caché, lote/publicación/revisiones y métricas por fase del worker. Sin SQL ni parámetros en logs de rendimiento. |
| H21 | Configuración no depende de búsqueda/página/vista; keepPreviousData y borradores independientes. |
| H22 | Estilos específicos de Componentes, técnicos, Análisis y Proyección pasan a sus recursos de módulo. CSS inicial baja de 178,6 a 128,6 kB. No se borraron selectores sin demostrar equivalencia visual; el control de duplicados exactos no encontró bloques a eliminar. |
| H23 | Mapas de políticas/frecuencias y montaje solo de pestaña/grupos abiertos. Prueba conserva borrador al cambiar pestaña y tras HTTP 409. |
| H24 | Perfiles/declaraciones compartidos en publicaciones nuevas; lectura histórica compatible, sin borrar resultados ni auditorías. Tamaño medido con alcance explícito. |
| H25 | Ítems de mantenimiento agrupados en una lectura para el conjunto de registros. La revisión final también eliminó N+1 de últimas acciones de Alertas; prueba mantiene cuatro SELECT para 12 alertas. |
| H26 | Engine/factoría de sondeo creados una vez por proceso, incluyendo importaciones, con sesiones por trabajo y cierre ordenado. |
| H27 | pg_stat_statements habilitado solo en 5434; revisados autovacuum, estadísticas y EXPLAIN. Sin atribuir cifras antiguas a bloat ni desactivación de autovacuum. |
| H28 | Preparación separada y manifiesto con huellas de contenido, dependencias, recursos compilados y esquema. Arranque vigente evita instalación/build. Ruta explícita -Prepare. |

## PostgreSQL y transición

Migraciones aditivas consecutivas 0024–0027 aplicadas; `alembic check` no detecta
diferencias. El backfill es un comando idempotente del worker y no modifica resultados
originales. Marcadores completos activan representaciones; un fallo mantiene el lector
anterior y la publicación válida. No se añadió un GIN genérico al JSON importado.

El EXPLAIN del resumen utilizó `query_erp_descriptions_pkey`: una fila, tres bloques
compartidos en el índice y 0,076 ms de ejecución total en ese ensayo. La consulta anterior
de tres códigos recorría 417.934 movimientos y tardaba unos 112–116 ms; no son idénticas
consultas y no se presenta su cociente como aceleración universal. El cambio estructural
es que la nueva lectura de evidencia no recupera movimientos individuales.

PostgreSQL 17.11 tiene autovacuum y track_counts activos, track_io_timing desactivado,
pg_stat_statements cargado y extensión instalada. Tras el arranque se observaron estimaciones
estadísticas vacías; ANALYZE actualizó las cuatro tablas relevantes y se guardó su estado
antes/después. Esto no demuestra bloat, avería de autovacuum ni conserva una línea histórica
de estadísticas del servidor anterior. No se reseteó pg_stat_statements para ocultar datos.

Los adaptadores HTTP anteriores permanecen disponibles para contrastar respuestas y
publicaciones sin preparar. Revertir una pantalla puede usar esos adaptadores. **No bajar
a un backend anterior a DEC-068** después de publicar referencias de productos: ese código
no sabe resolverlas. Una reversión completa exige primero materializar los productos
referenciados con una herramienta verificada; no se realizó ni se necesita para esta entrega.
No degradar el esquema ni borrar las tablas aditivas como mecanismo de reversión.

## Verificación y límites

- 265 pruebas Python pasan; tras el último ajuste de lectura compartida, 31 pruebas
  focalizadas de compatibilidad/rendimiento también pasan.
- 67 pruebas Playwright pasan con cuatro workers. Una ejecución de 16 workers bajo
  carga agotó tiempos de cinco pruebas; se repitió completa con cuatro, sin ampliar
  tiempos ni introducir reintentos para ocultar fallos.
- Ruff, formato web, build, migraciones y Alembic check pasan.
- Smoke real de Preventivos, Ficha, Análisis, Componentes y compatibilidad pasa en
  escritorio/móvil, con escrituras operativas bloqueadas. Proyección está incluida
  en las mediciones reales y en la prueba de publicación fija/detalle progresivo.
- Pruebas específicas cubren HTTP 409, borradores retenidos, coincidencias/viscosidades,
  referencias históricas, fallo de publicación, fuentes corruptas, agrupación de trabajos,
  recuperación con sucesor pendiente y ausencia de consultas N+1 en Alertas.
- El test de reposo usa reloj controlado: Ficha no repite documentos a los 10 s;
  consulta estado y actualiza la lista cuando cambia el cálculo.
- Se conserva la carpeta legacy y los originales PNG/XLSX. Las evidencias, capturas,
  manifiestos, logs y datos reales permanecen ignorados por Git.


Los presupuestos son de laboratorio y dependen de hardware, carga concurrente y caché.
No se midió INP/LCP/CLS de usuarios reales ni capacidad multiusuario de producción.
La primera agregación de Análisis sigue teniendo trabajo SQL mayor que una lectura caliente.
Las importaciones y cálculos completos siguen siendo operaciones de varios minutos;
la mejora medida de reutilización solo aplica cuando coinciden las firmas pertinentes.
Las capturas y los JSON privados permiten repetir y comparar sin versionar datos reales.
