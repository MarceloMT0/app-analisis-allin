# Auditoría de rendimiento de Allin

Fecha: 22 de octubre de 2026, hora de Lima. Alcance: aplicación local integrada, cinco módulos, API, PostgreSQL, worker y recursos web. Estado: diagnóstico y propuestas; las optimizaciones de este informe todavía no se han implementado.

## Conclusión

La lentitud tiene causas concretas y distintas según la pantalla. **Componentes dedica demasiado trabajo de servidor a reconstruir información que ya conoce; Proyección envía y representa demasiados detalles juntos.** La navegación lateral no aparece como el cuello de botella principal.

El detalle de Componentes tarda 2,42 segundos de mediana y el panel Sin clasificar 2,85 segundos. En el recorrido completo del navegador, este último comienza después del detalle: la carga inicial alcanza aproximadamente 6,58 segundos, incluyendo 500 ms de espera para comprobar que terminó la actividad de red. En cambio, la ficha de un vehículo responde en unos 13 ms.

Proyección devuelve 4,43 MB de JSON, con 309 vehículos y 10.129 líneas de repuestos. La pantalla genera 16.171 elementos HTML y se observó una tarea del navegador de 576 ms. En Inicio, las cinco ilustraciones pesan juntas 6,62 MB. Estos son objetivos de mejora comprobados, no una necesidad demostrada de cambiar de stack o aumentar el servidor.

La auditoría registra **28 hallazgos: 7 de prioridad alta, 14 media y 7 baja**. Recomiendo comenzar con las consultas de Componentes y el detalle progresivo de Proyección; después, transporte y recursos, y finalmente mejoras de cálculo y escala.

## Cómo se comprobó

- Aplicación compilada de producción en `127.0.0.1:8002`; PostgreSQL 17.11 en 5434. No se midió Vite de desarrollo ni la otra instalación de Allin.
- Revisión del código React, FastAPI, SQLAlchemy, reglas y procesos del worker. Referencia de Git: `5b98e80`, con cambios locales; la evidencia corresponde al árbol de trabajo y a los assets compilados, no solo a ese commit.
- 28 operaciones HTTP válidas, con tres muestras por operación. Las lecturas se midieron secuencialmente; se hizo además un grupo limitado de tres lecturas simultáneas del editor.
- Nueve recorridos de navegador y dos comprobaciones adicionales en un contexto limpio. Se recogieron red, DOM, tareas largas, cambios de disposición y muestreo de CPU.
- Siete handlers Python perfilados dos veces en un proceso aislado. Sus conexiones PostgreSQL fueron de solo lectura. Sus tiempos incluyen el coste del perfilador y no deben compararse directamente con los HTTP sin instrumentación.
- Inventario de índices y estadísticas, y tres planes `EXPLAIN (ANALYZE, BUFFERS)` exclusivamente de consultas SELECT. No se crearon índices, no se alteró la configuración y no se ejecutaron importaciones ni recálculos para producir resultados de prueba.
- La única operación POST medida fue la simulación de compatibilidad, que no guarda declaraciones.

La base contiene 417.934 filas de Salidas y 659.938 de Kilometraje en el lote actual. El volumen es suficiente para que reconstruir catálogos o transferir JSON completo resulte visible, aunque solo haya 309 vehículos. Las mediciones son de laboratorio local, sin limitación artificial de CPU/red. Tres muestras permiten comparar medianas; **no acreditan un p95, una capacidad multiusuario ni el INP real de los usuarios**. La espera de red inicial tampoco equivale a LCP o tiempo exacto hasta interacción.

Las evidencias crudas, planes con identificadores, perfiles y capturas permanecen fuera de Git en `data/local/performance-audit-20261022`. Este informe conserva resultados agregados y referencias de código.

## Resultados medidos

### Consultas y operaciones

Tiempos en milisegundos, cuerpo recibido sin cabeceras. MB y kB usan base decimal. Las respuestas válidas de esta tabla devolvieron HTTP 200.

| Operación | Mediana ms | Mínimo–máximo ms | Cuerpo kB |
| --- | ---: | ---: | ---: |
| Componentes · búsqueda sin coincidencias | 2885 | 2855–3326 | 3.4 |
| Componentes · Sin clasificar | 2849 | 2009–4974 | 3.4 |
| Componentes · detalle de aceite motor | 2415 | 2088–2577 | 27.9 |
| Componentes · plan por familia | 2231 | 1959–3324 | 66.2 |
| Componentes · buscar aceite | 1459 | 1090–1489 | 67.7 |
| Compatibilidad · consulta | 1385 | 1348–1430 | 23.8 |
| Ficha · componentes en flota | 1224 | 1042–1244 | 14.6 |
| Ficha · comparación crítica | 803 | 799–817 | 35.2 |
| Componentes · códigos (50) | 790 | 784–965 | 64.3 |
| Análisis · resumen | 632 | 628–652 | 13.6 |
| Compatibilidad · simulación (POST) | 527 | 469–560 | 19.6 |
| Análisis · componente | 481 | 481–528 | 28.0 |
| Preventivos · alertas | 341 | 310–359 | 61.6 |
| Preventivos · paquete de MP | 214 | 155–234 | 27.5 |
| Proyección · snapshot completo | 173 | 172–183 | 4433.8 |
| Análisis · salidas repetidas | 162 | 153–170 | 74.9 |
| Ficha · lista de vehículos | 68 | 63–125 | 7.2 |
| Preventivos · lista | 66 | 63–72 | 6.0 |
| Ficha · datos técnicos | 39 | 38–112 | 8.9 |
| Preventivos · vehículo | 22 | 21–39 | 33.2 |
| Análisis · vida histórica | 20 | 20–21 | 16.4 |
| Ficha · vehículo | 13 | 12–14 | 44.0 |
| Catálogo técnico | 11 | 10–11 | 10.3 |
| Componentes · historial (100) | 10 | 10–15 | 98.4 |
| Componentes · últimas salidas | 9 | 8–10 | 1.7 |
| Componentes · lista agrupada | 9 | 8–9 | 11.7 |
| Importaciones · catálogo | 6 | 6–21 | 3.9 |
| Salud de la API | 2 | 1–2 | 0.1 |

Los tres accesos principales del editor, ejecutados simultáneamente, tardaron 3,71 s, 3,86 s y 3,23 s. Abrir más peticiones en paralelo no elimina el coste: compiten por catálogos, CPU y lecturas similares. El objetivo debe ser compartir o evitar trabajo antes de multiplicar concurrencia.

### Pantallas del navegador

La columna de espera inicial incluye el periodo de 500 ms sin actividad de red. DOM cuenta elementos actuales del documento; no incluye una estimación de todos los objetos React ni nodos desconectados.

| Pantalla | Espera inicial ms | Elementos DOM | Tareas mayores de 50 ms |
| --- | ---: | ---: | ---: |
| Inicio | 665 | 151 | 0 |
| Componentes · lista | 572 | 783 | 0 |
| Componentes · editor | 6579 | 1,760 | 0 |
| Ficha · lista | 619 | 609 | 0 |
| Ficha · componentes | 1929 | 1,133 | 0 |
| Análisis · resumen | 1036 | 767 | 0 |
| Análisis · vida histórica | 581 | 643 | 0 |
| Preventivos · lista | 627 | 576 | 0 |
| Proyección | 777 | 16,171 | 1 |

En Componentes se observaron cinco peticiones iniciales. El detalle comenzó a los 34 ms y terminó alrededor de los 3.394 ms; Sin clasificar empezó a los 3.405 ms y necesitó otros 2.655 ms. Este encadenamiento se explica por la dependencia del sistema del componente en el cliente.

En un contexto limpio, Inicio transfirió unos 7,37 MB entre código, estilos, logo e ilustraciones. Proyección produjo unos 450 ms de ejecución de scripts en otra captura con muestreo de CPU. El formateador de moneda fue una de las funciones con más muestras. Los tiempos de capturas distintas no se suman ni describen exactamente la misma ejecución.

### Trabajo interno del servidor

Segunda llamada de cada handler en el proceso instrumentado:

| Lectura | Consultas SQL | Filas devueltas por cursores | Observación |
| --- | ---: | ---: | --- |
| Detalle del componente | 22 | 57.639 | Reconstruye catálogo dos veces y obtiene evidencia ERP completa. |
| Sin clasificar | 36 | 58.073 | Invoca el mismo detalle pesado antes de buscar pendientes. |
| Compatibilidad | 32 | 25.564 | Repite catálogo efectivo y cálculo de propuestas. |
| Catálogo de códigos, 50 resultados | 3 | 27.923 | Pocas consultas, pero demasiadas filas y deserialización. |
| Componentes en flota | 3 | 311 | Pocas filas con documentos JSON grandes de toda la flota. |
| Análisis general | 10 | 516 | Predomina el tiempo de SQL y agregaciones repetidas. |
| Proyección | 3 | 3 | Pocas filas; una contiene un documento grande. |

Contar consultas no basta: tres consultas pueden transportar 27.923 registros o un JSON de 4,43 MB. El tiempo de `cursor.execute` tampoco incluye toda la obtención y conversión de resultados. SQLAlchemy recomienda distinguir esos costes al perfilar. [Referencia de perfilado](https://docs.sqlalchemy.org/en/20/faq/performance.html).

## Hallazgos de prioridad alta

### H01 El detalle reconstruye el catálogo completo y repite la resolución de frecuencias

**Comprobado.** `components.py:220,388` llama a `_controlled_group_rows` y `_catalog`; `operational_frequencies` vuelve a obtener `effective_catalog`. El perfil detecta dos llamadas a `build_component_catalog` para un solo detalle. La lista general usa caché y responde en 9 ms, mientras el detalle la evita y tarda 2,42 s.

**Propuesta:** construir una sola representación efectiva por lote y revisión operativa, pasarla entre adaptadores y consultar después el componente solicitado. Compartir la resolución de frecuencias. La clave debe incluir clasificación, disponibilidad, frecuencias y pertenencias pertinentes. **Verificar:** mantener los contratos y evitar la segunda construcción en una petición; medir tiempo y filas, además del número de consultas.

### H02 La evidencia ERP se agrega después de cargar miles de movimientos

**Comprobado.** `_erp_descriptions_for_codes`, en `components.py:291`, obtiene cada payload ERP y agrupa en Python. Para mostrar 50 códigos se recuperaron 27.922 filas de evidencia; para el componente de aceite, 31.746. El perfil de códigos atribuye casi todo el handler a esta función, lectura y conversión de JSON.

**Propuesta:** publicar o mantener un índice de consulta por lote, código normalizado y descripción, con cantidad y última fecha. Conservar el desempate actual y el acceso al movimiento original bajo demanda. La normalización debe reutilizar `allin_core`. **Verificar:** mismos textos, conteos y fechas; dejar de devolver movimientos individuales para construir un resumen.

### H03 Buscar en Sin clasificar obliga a reconstruir el detalle del componente

**Comprobado.** `component_workspace.py:131` empieza por `_controlled_detail`, aunque la petición solo cambie búsqueda, pestaña o página del panel. Una búsqueda sin coincidencias siguió tardando 2,88 s. Recuperar cero códigos no evita el trabajo principal.

**Propuesta:** separar la lectura estable del componente de la consulta paginada de pendientes; reutilizar el catálogo efectivo y cargar solamente las descripciones candidatas. **Verificar:** buscar, paginar o cambiar Sugeridos/Todos/Descartados sin volver a reconstruir frecuencias ni evidencia de todos los códigos ya clasificados.

### H04 Falta acceso específico para la búsqueda habitual de código dentro del JSON ERP

**Comprobado mediante EXPLAIN.** El índice existente cubre lote y alias. Buscar tres códigos todavía inspecciona el conjunto de 417.934 salidas; el filtro descarta alrededor de 415.803 registros. La prueba tardó 112–116 ms solo en PostgreSQL y leyó unos 24.000 bloques compartidos entre aciertos y lecturas.

**Propuesta:** priorizar el modelo de consulta de H02; como alternativa o complemento, evaluar un índice parcial por lote y expresión exacta del código normalizado en Salidas. No basta añadir un GIN genérico al JSON. Las búsquedas de texto con comodines necesitan otro análisis. **Verificar:** antes/después con EXPLAIN, buffers, selectividad y coste de importación; cualquier cambio de esquema requiere Alembic. [Índices por expresión](https://www.postgresql.org/docs/17/indexes-expressional.html).

### H05 Ficha por componente recupera documentos completos de toda la flota

**Comprobado.** `ficha.py:41,92,130` lee objetos `DerivedPreventiveStatus` completos, incluidas fichas y paquetes JSON, para construir índices y comparaciones en Python. Componentes en flota tarda 1,22 s, frente a 13 ms de una ficha individual. El perfil muestra un coste considerable al convertir JSON de esas 309 filas.

**Propuesta:** publicar el índice por componente junto al cálculo o cachearlo por `calculation_id`; proyectar solo las columnas necesarias. Hacer lo mismo con comparaciones críticas, respetando filtros y clasificación de estados del núcleo. **Verificar:** mismos totales y estados; paginar la representación de consulta en lugar de reconstruir toda la flota en cada búsqueda.

### H06 Proyección envía todos los detalles junto con el resumen

**Comprobado.** `projection.py:14` devuelve el snapshot completo. La respuesta ocupa 4.433.806 bytes e incluye las 10.129 líneas de 309 vehículos, aunque el usuario todavía no haya abierto ninguno. Su latencia de servidor es moderada; su tamaño y coste en cliente son el problema principal.

**Propuesta:** separar indicadores/demanda, lista de vehículos paginada y detalle de un padrón. Mantener una única publicación de referencia y devolver `calculation_id` en cada contrato. **Verificar:** el resumen no incluye todas las líneas y abrir un detalle conserva exactamente el cálculo de origen.

### H07 Los detalles cerrados de Proyección siguen generando todo su contenido HTML

**Comprobado.** `Projection.tsx:199,218` representa las listas dentro de todos los `<details>` visibles, aunque estén cerrados. La página alcanzó 16.171 elementos y una tarea larga de 576 ms. Un `<details>` cerrado oculta contenido, pero no evita construirlo.

**Propuesta:** montar y consultar las líneas solo al abrir un vehículo, paginar vehículos y demanda; considerar virtualización si sigue habiendo listas extensas. **Verificar:** reducir el DOM inicial y las tareas mayores de 50 ms, con teclado y accesibilidad conservados. La tarea de 576 ms no se presenta como una medición de INP. [Tareas largas](https://web.dev/articles/optimize-long-tasks), [listas extensas](https://web.dev/articles/virtualize-long-lists-react-window).

## Hallazgos de prioridad media

| ID | Hallazgo y evidencia | Mejora concreta y comprobación |
| --- | --- | --- |
| H08 | **Formateadores internacionales creados por celda.** `api.ts:746,752` y `Projection.tsx:55` construyen `Intl.NumberFormat` y `Intl.DateTimeFormat` repetidamente. El muestreo identificó el formateador de moneda entre los mayores consumidores de CPU de Proyección. | Reutilizar instancias por idioma/formato. Comparar el resultado exacto y perfilar de nuevo después de reducir el DOM. No hace falta memorizar cada celda. |
| H09 | **Peticiones encadenadas al abrir un componente.** `ComponentWorkspace.tsx:59,100,114` espera al detalle para conocer el sistema y habilitar el panel. La cascada de red supera seis segundos. | Proporcionar identidad mínima desde la lista o una lectura inicial pequeña. Compartir datos antes de paralelizar: las tres lecturas simultáneas ya aumentaron sus tiempos individuales. |
| H10 | **Compatibilidad reúne demasiadas responsabilidades en una lectura.** `compatibility.py:351,524,526` devuelve reglas/resultados y vuelve a calcular propuestas de aceite y sugerencias. Se observaron dos catálogos efectivos y 32 consultas. | Separar configuración, estado de publicación, resultados y propuestas. Cachear propuestas por lote y evidencia; consultarlas cuando se soliciten. Conservar la revisión humana y la explicación de cada resultado. |
| H11 | **Caché del catálogo invalidada por cualquier auditoría.** `components.py:375` usa el conteo global de `AuditEvent` y mantiene el bloqueo durante la reconstrucción. Un cambio técnico ajeno puede enfriar la lista. El conteo en sí tardó solo 0,15 ms. | Revisiones específicas de catálogo y construcción compartida fuera del bloqueo largo. Comprobar consistencia ante importaciones y dos escrituras simultáneas. No dedicar esfuerzo a acelerar ese COUNT pequeño. |
| H12 | **Opciones de Análisis agregadas repetidamente.** `analysis.py:77` consulta dimensiones y fechas por publicación en cada informe. Análisis general hizo diez consultas y tardó 633 ms por HTTP. | Publicar/cachear opciones y rangos por `calculation_id`; conservar SQL para agregaciones filtradas. Medir planes de los agregados restantes antes de añadir índices compuestos. |
| H13 | **Respuestas y assets sin compresión de transporte.** No hay `Content-Encoding` aun solicitando gzip/br. Ensayo fuera de producción: Proyección 4,43 MB → 136 kB gzip; JS 543 kB → 155 kB; CSS 179 kB → 33 kB. | Evaluar gzip/Brotli en servidor o proxy con umbral y coste de CPU medido. Son reducciones de bytes obtenidas en un ensayo, no mejoras de latencia ya implementadas. La compresión no resuelve el DOM ni la lógica repetida. |
| H14 | **Ilustraciones iniciales demasiado pesadas.** `ModuleHome.tsx:44` carga cinco PNG de 0,95–1,69 MB, sin variantes de tamaño ni formato moderno. Total: 6,62 MB. | Generar WebP/AVIF y tamaños acordes a su presentación; reservar dimensiones y diferir solo imágenes fuera de pantalla. Verificar calidad visual y LCP. En localhost no explican por sí solas la demora del editor. [Optimización de LCP](https://web.dev/articles/optimize-lcp). |
| H15 | **Todos los módulos se descargan como un solo bloque.** `App.tsx:31–34` importa las vistas de forma estática. El build contiene un JS de 543 kB y CSS de 179 kB. | Carga por módulo con `React.lazy` y límites de carga adecuados; luego medir código compartido. Evitar una fragmentación excesiva de archivos diminutos. [React lazy](https://react.dev/reference/react/lazy), [build de Vite](https://vite.dev/guide/build.html). |
| H16 | **Sondeo periódico más costoso de lo necesario.** Preventivos consulta cada 5 s, alertas cada 10 s e importaciones cada 3 s. Compatibilidad sigue consultando cada 4 s incluso cuando su estado es `failed`. | Consultar un estado pequeño mientras haya trabajos; detener o espaciar errores terminales, y refrescar datos grandes cuando cambia la publicación. Mantener actualización manual y recuperación visible. |
| H17 | **El límite HTTP no se combina con la cancelación.** `api.ts:708` elige `options.signal` o el timeout de 20 s. Las consultas que aportan señal ya no reciben ese límite. Cancelar fetch tampoco garantiza detener SQL o Python iniciados. | Combinar señales cuando el navegador lo permita, distinguir cancelación de error y fijar límites específicos de consultas en servidor. No imponer el mismo límite al worker ni reintentar escrituras inciertas. |
| H18 | **Cambios pequeños pueden solicitar un cálculo preventivo completo.** `calculate_preventivos.py:693–920` vuelve a preparar salidas, análisis, vida histórica, fichas y proyección. Publicaciones preventivas registradas: 185–227 s; compatibilidad independiente: 2,2–4,8 s. | Medir fases y reutilizar hechos inmutables por lote. Separar trabajos según dependencias reales, conservando versiones y publicación atómica. No se ejecutó un cálculo nuevo para esta auditoría ni se afirma cuál es su fase dominante. |
| H19 | **No se agrupan recálculos sucesivos equivalentes.** Cada guardado puede crear otro trabajo; `run_next_job` procesa el primero pendiente. Con cambios rápidos puede repetirse el mismo cálculo completo. La cola estaba vacía al medir. | Agrupar trabajos pendientes por lote/tipo y conservar todos los disparadores auditados. Resolver carreras con importaciones y nuevas versiones; no descartar cambios ni declarar actualizado un cálculo anterior. |
| H20 | **No hay observabilidad suficiente para una regresión de rendimiento.** No se encontraron tiempos HTTP/SQL por fase, `Server-Timing`, métricas de cliente o presupuestos automáticos. Las pruebas existentes comprueban comportamiento. | Medir ruta, duración, cantidad/tiempo de SQL, filas y revisión, con identificador de petición y datos sensibles omitidos. Añadir pruebas de presupuestos y una línea base reproducible. [Medición de INP](https://web.dev/articles/optimize-inp). |
| H21 | **La búsqueda de pendientes comparte respuesta con configuración estable.** La clave de `ComponentWorkspace.tsx:100` incluye búsqueda/página/vista, pero la respuesta también trae frecuencias y ajustes. Durante una búsqueda nueva desaparece temporalmente `configuration` y se deshabilitan controles. | Separar ajustes y pendientes; mantener resultados anteriores mientras llega la lista nueva, sin habilitar asociaciones con versiones o lotes obsoletos. Acotar invalidaciones a entidades afectadas. Revisar `staleTime` por tipo de dato. [Valores de TanStack Query](https://tanstack.com/query/latest/docs/framework/react/guides/important-defaults). |

## Hallazgos de prioridad baja y riesgos de crecimiento

| ID | Hallazgo y alcance | Recomendación |
| --- | --- | --- |
| H22 | **CSS global acumulado y sin división.** Hay estilos generales, modernos y específicos superpuestos. No se observó que el cálculo de estilos fuera el coste dominante. | Consolidar después de los puntos altos, eliminar reglas obsoletas con comparación visual y dividir recursos por módulo cuando aporte una mejora medible. |
| H23 | **Búsquedas lineales y contenido de frecuencia oculto montado.** `WorkspaceFrequencies.tsx` repite filtros y `find` de políticas por código. Sus filas existen bajo contenedores cerrados y la pestaña se monta aun desde Productos. No se observaron tareas largas en el editor actual de 19 códigos. | Mapas por código/variante y montaje progresivo, conservando borradores. Prioridad subordinada al servidor; medir con cientos de códigos antes de añadir memorización generalizada. |
| H24 | **Duplicación y crecimiento de snapshots.** Cada pareja vehículo/código de compatibilidad conserva explicación, regla y perfil. Las publicaciones anteriores ocupan espacio; esto también aporta trazabilidad. | Medir crecimiento por publicación, estudiar referencias compartidas versionadas y acordar retención/archivo. No borrar auditoría ni resultados anteriores automáticamente. No se ha demostrado bloat físico. |
| H25 | **Posible patrón N+1 al crecer los registros de mantenimiento.** `_record_read` consulta ítems de ejecución por registro. Es un riesgo estático; el volumen medido no lo mostró como cuello de botella. | Obtener los ítems del conjunto de registros en una lectura y agruparlos. Probar una ficha con historial operativo extenso, sin alterar su orden ni evidencia. |
| H26 | **Engines/conexiones del worker recreados en sondeos.** `run_next_job` construye y elimina un engine; el ciclo revisa trabajos cada 3 s. No hay saturación de conexiones comprobada. | Reutilizar un engine por proceso y cerrarlo al apagar; observar conexiones y recuperación. No aumentar pool o workers sin medir el presupuesto de PostgreSQL. |
| H27 | **Diagnóstico PostgreSQL limitado.** Solo está instalada `plpgsql`; `pg_stat_statements` no está habilitado. Hay métricas de tablas importadas con cero filas vivas y fechas de análisis ausentes, aunque existen datos. Esto no prueba que autovacuum esté desactivado ni que el plan sea malo. | Revisar procedencia/reset de estadísticas y configuración; habilitar seguimiento de consultas de forma controlada. `pg_stat_statements` requiere configuración y reinicio, por lo que no se activó aquí. El índice de lote/alias sí se utilizó. [Documentación PostgreSQL](https://www.postgresql.org/docs/17/pgstatstatements.html). |
| H28 | **Arranque con preparación completa cada vez.** `start_app.ps1` ejecuta sincronización, migraciones, `npm ci` y build al iniciar una app detenida. Afecta al tiempo de encendido, no a cada clic. | Diferenciar preparación/actualización del arranque ordinario y validar que el build corresponde al código. Mantener una ruta de recuperación reproducible; no arrancar assets antiguos silenciosamente. |

## Qué ya está bien y conviene conservar

- Importaciones y cálculos extensos viven en un worker; HTTP consulta publicaciones y audita operaciones.
- Hay paginación en varias listas y orden/filtros explícitos; el historial de Componentes tiene límite de 100 y máximo 200, no una descarga ilimitada.
- El catálogo agrupado usa caché y responde rápido una vez construido. Vida histórica publicada respondió en 20 ms: es un buen ejemplo del modelo de consulta que puede ampliarse.
- Clasificaciones, reglas y correcciones tienen identidades/versiones, auditoría y respuestas 409 ante conflictos. Los caches deben respetar esta separación.
- Hay inserciones por bloques, publicación transaccional y resultados anteriores disponibles durante cálculos.
- React Query ya comparte consultas y la aplicación utiliza debounce de búsqueda, `enabled`, cancelación al abandonar consultas y resultados anteriores en varias listas. No hace falta sustituir la librería.
- Los assets tienen ETag/Last-Modified y se observaron revalidaciones 304; falta una política explícita de caché, no toda forma de caché. Para recursos con hash puede estudiarse `immutable`; el documento HTML debe poder revalidarse y los datos operativos no deben almacenarse públicamente. [Caché HTTP](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching).
- No hubo errores visibles en los nueve recorridos ni bloqueos de base demostrados; se registraron cero deadlocks acumulados. La barra lateral no produjo una tarea larga en las pruebas realizadas.

## Orden recomendado de implementación

| Etapa | Trabajo | Criterio de salida |
| --- | --- | --- |
| 1. Lecturas de Componentes | H01–H04 y H09–H11: representación efectiva compartida, evidencia resumida, consultas separadas y revisión de índices. | Ningún resumen obtiene decenas de miles de payloads; no se reconstruye dos veces el catálogo en una petición. Misma clasificación, descripciones y versiones; caída medible de la espera del editor. |
| 2. Proyección y Ficha | H05–H08: contratos de resumen/lista/detalle, montaje al abrir, paginación y formateadores reutilizados. | Primera respuesta de Proyección sin todas las líneas, menos DOM inicial y sin la tarea de 576 ms en el mismo ensayo. Totales y detalle del mismo cálculo. |
| 3. Transporte y refrescos | H12–H17 y H21: metadatos por publicación, recursos comprimidos, imágenes, carga por módulo, sondeo pequeño y límites correctos. | Menos bytes y llamadas al estar inactivo; ningún estado obsoleto ni guardado perdido; carga inicial y búsquedas más estables. |
| 4. Cálculo y crecimiento | H18–H20 y H22–H28: tiempos por fase, reutilización de hechos, agrupación de trabajos y seguimiento continuo. | Una ráfaga de ediciones no repite cálculos equivalentes; memoria y tiempos de fases conocidos; retención y despliegue con criterios explícitos. |

No recomiendo comenzar cambiando a `async` todos los endpoints, añadiendo Redis o microservicios, aumentando indiscriminadamente el pool, ni memorizando todos los componentes React. Los handlers actuales síncronos se ejecutan fuera del bucle principal de FastAPI; eso no elimina su trabajo de CPU. Primero se reduce el trabajo repetido y se comprueba el plan SQL. [Concurrencia en FastAPI](https://fastapi.tiangolo.com/async/), [EXPLAIN en PostgreSQL 17](https://www.postgresql.org/docs/17/using-explain.html).

## Presupuestos propuestos para validar la mejora

Son objetivos iniciales de proyecto, todavía no garantías ni resultados obtenidos:

- Consultas pequeñas y estables: mediana local inferior a 100 ms; resúmenes/listas habituales inferiores a 300 ms cuando el volumen lo permita.
- Editor de Componentes utilizable en aproximadamente 1 s con caché caliente, bajo el mismo lote y equipo. Registrar además primera visita y un pequeño conjunto de lecturas simultáneas.
- Respuesta inicial de Proyección inferior a 250 kB sin comprimir, sin todas las líneas; cargar detalle al solicitarlo. Revisar el presupuesto con el nuevo contrato real.
- DOM inicial de listas principales alrededor de 2.000–3.000 elementos o menos; ninguna tarea del renderizado habitual mayor de 50 ms en el ensayo de referencia. Son presupuestos técnicos, no límites universales de HTML.
- Para calidad de uso real, medir LCP/INP/CLS en dispositivos representativos. Los valores de laboratorio de esta auditoría no reemplazan datos de campo ni pruebas móviles con CPU y red limitadas.
- Comparar las mismas publicaciones, filtros y operaciones; agregar medidas de filas/bytes y pruebas de concurrencia. El p95 requiere una campaña con suficientes observaciones y condiciones documentadas.

## Precauciones de implementación

Los modelos de consulta y caches deben conservar lote, publicación y revisiones relevantes. La compatibilidad debe continuar en `allin_core`, con sus alternativas/exclusiones y precedencia; SQL no debe inventar reglas de negocio. Renombres, importaciones, códigos fuera de uso y correcciones vigentes deben invalidar solo lo pertinente sin perder datos.

Las optimizaciones de esquema requieren migraciones y comparación de planes. Los cambios en worker deben mantener publicación atómica, recuperación tras fallos y evidencia histórica. Una respuesta más pequeña debe conservar un camino para consultar su origen. No se deben convertir las sustituciones o coincidencias de texto en compatibilidades automáticas para ahorrar cálculos.

La siguiente entrega debería partir de las etapas 1 y 2, con comprobación antes/después y pruebas funcionales. El diagnóstico actual no exige rediseñar nuevamente la interfaz ni alterar los Excel.

## Evidencia y reproducibilidad

En `data/local/performance-audit-20261022` quedan `http.json`, `http-extras.json`, `http-additional.json`, `simultaneous.json`, `profiles.json`, `database.json`, `database-first.json`, `browser.json`, `browser-cold.json` y `transfers.json`. Los scripts `data/local/audit_performance_*.py` y `data/local/audit_performance_*.js` documentan el ensayo y permanecen excluidos de Git. Los probes SQL validan el puerto/base esperados y abren conexiones de solo lectura; no son una herramienta para ejecutar indiscriminadamente en otro entorno.

Las recomendaciones externas se contrastaron con documentación primaria de PostgreSQL 17, FastAPI, SQLAlchemy, React, TanStack Query, Vite, web.dev y MDN. Cada referencia respalda el criterio técnico correspondiente; los tiempos y tamaños proceden de Allin local.
