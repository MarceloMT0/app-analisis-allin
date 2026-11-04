# Auditoría de rendimiento de toda la app — 2 de noviembre de 2026

Seguimiento: [mejoras implementadas y mediciones posteriores](full-app-optimization-2026-11-02.md).
Las cifras y observaciones siguientes conservan la línea base previa a esas mejoras.

## Resultado y alcance

La mayor demora persistente de consulta está en el detalle de un código ERP: unos
402 ms aun repitiendo la lectura, porque reconstruye el catálogo completo. También
hay trabajo repetido al abrir el plan de mantenimiento y las cantidades mínimas.
En interfaz destacan Alertas, por consultas duplicadas y volumen de DOM, y una
imagen de 1,67 MB en la ficha del bus. El mayor coste operativo está en el worker:
la última ejecución completa registrada empleó unos 9,5 minutos.

Esto amplía la [revisión anterior, centrada en líquidos](loading-performance-2026-11-02.md).
No significa que todos los módulos sean lentos: Proyección, las bandejas de
Componentes y muchas consultas publicadas ya responden con rapidez.

Se revisaron los cinco módulos de esta copia: Ficha, Análisis, Preventivos,
Componentes y Proyección; inicio, navegación, recursos, consultas y procesos
compartidos. Se ejecutaron 49 escenarios de API y 22 recorridos de navegador,
incluyendo las 17 entradas de navegación, detalles y editores.

Esta entrega es una auditoría. No se han modificado reglas, interfaz, esquema,
clasificaciones, fuentes ni publicaciones durante esta revisión global. Las
optimizaciones de líquidos descritas en el informe anterior ya estaban aplicadas.

## Método y límites

- Entorno local integrado en el puerto 8002, PostgreSQL de esta copia en 5434.
  Flota de 309 padrones, 422.078 filas de Salidas y 665.357 de Kilometraje.
- API: proceso aislado, 21 peticiones GET por escenario: primera lectura y otras
  20 para mediana y p95. Las 1.029 peticiones de la serie definitiva devolvieron
  HTTP 200 y cada escenario conservó el mismo contenido durante sus repeticiones.
  Se bloquearon sentencias de escritura en el instrumento de medición.
- La primera lectura no equivale a disco frío: PostgreSQL seguía encendido y los
  escenarios anteriores podían preparar cachés compartidas. Las medianas calientes
  son más comparables que la primera petición. SQL corresponde a la muestra final
  del escenario, no al promedio de todas sus consultas.
- Navegador: contextos nuevos a 1440 × 1000; comprobación adicional a 390 × 844.
  Se bloquearon escrituras. El tiempo de vista mide respuesta principal más dos
  cuadros de pintura; no garantiza que hayan terminado todas las peticiones.
  Es una muestra por recorrido, con API previamente utilizada y sin ralentización
  de CPU o red. No es p95, LCP ni una medición de equipos de oficina.
- No hubo errores JavaScript, respuestas HTTP fallidas de datos, desbordamiento
  horizontal del documento ni tareas de 50 ms o más en esos 22 recorridos.
  Esto no descarta problemas bajo mayor volumen, carga simultánea o equipos lentos.
- No se guardaron formularios ni se ejecutaron importaciones, simulaciones,
  recálculos o reinicios para medirlos. Worker se estudió mediante código y logs
  existentes; arranque e importación, mediante código. No se atribuyen tiempos
  nuevos a esos procesos ni se acredita aquí su comportamiento bajo fallos.
- No se auditó el despliegue de oficina, autenticación habilitada, LAN ni módulos
  ajenos a esta copia. Tampoco se ejecutó una prueba sostenida de concurrencia.

Las evidencias y los instrumentos reproducibles permanecen excluidos de Git en
`data/local/`: `audit_full_app_api.py`, `full-app-api-audit-20261102.json`,
`mockups/audit-full-browser.js`, `full-app-browser-audit-20261102.json`,
`full-app-resources-audit-20261102.json` y `full-app-database-audit-20261102.json`.
No se incluyen cuerpos de respuestas, parámetros SQL, credenciales ni datos
individuales de vehículos en este informe.

## Hallazgos y correcciones recomendadas

Prioridad alta significa abordar primero por coste demostrado o mejora pequeña
con beneficio claro. Prioridad media significa optimizar después o perfilar antes
de alterar una fase compleja. No hay una caída general de la app demostrada.

### G01. Detalle ERP reconstruye el catálogo completo — alta, confirmado

En `apps/api/src/allin_api/routes/components.py`, `_detail` llama a `_catalog` en
cada lectura. Recupera unas 13.130 filas conocidas mediante 16 consultas para
devolver apenas 1.522 bytes. Mediana 402 ms, p95 460 ms; SQL de la muestra final
41 ms. La mayor parte del coste no se explica por la espera SQL.

Reutilizar `_cached_component_snapshot`, que ya usan otras lecturas, y consultar
solo los metadatos editables necesarios del código. Mantener las revisiones,
versiones de guardado y datos de procedencia; no devolver una corrección obsoleta.
Validar equivalencia antes/después y ausencia de reconstrucción en lecturas calientes.

### G02. Cantidades mínimas relee el Maestro — alta, confirmado

`component_workspace.py`, `_minimum_read`, obtiene todas las filas de Maestro
para resolver los mínimos de unos pocos códigos, incluso con acierto de caché del
catálogo. Mediana 126 ms, p95 186 ms, unas 5.991 filas y 12 consultas.

Preparar un mapa de mínimos importados por lote y versión de reglas. Superponer
los ajustes operativos y la herencia actuales; no almacenar la respuesta editable
sin sus revisiones. Mantener exactamente unidad, origen y excepciones.

### G03. Plan de mantenimiento reconstruye sus fuentes — alta, confirmado

`preventivos.py`, `_maintenance_catalog`, relee PlanComponentes y Maestro y aplica
clasificaciones y frecuencias para cada bus consultado. Mediana 193 ms, p95
207 ms; unas 7.104 filas, nueve consultas, frente a 27 kB de respuesta.

Compartir ese catálogo por lote y revisiones de clasificación/frecuencias,
manteniendo la resolución del bus, MP solicitado, estado publicado y ejecuciones
vigentes fuera del dato inmutable. Comparar paquetes y sustitutos antes/después.

### G04. Alertas consulta dos veces al entrar — alta, confirmado

Se observaron dos GET idénticos a `/preventivos/alertas`. En `App.tsx`, la clave
de consulta incluye `data?.calculation_id`, pero se habilita antes de que exista
el panel: cambia de clave cuando llega la publicación y vuelve a consultar.

Habilitarla con una identidad estable y conocida, conservando consistencia de
publicación. Comprobar una sola descarga inicial y actualización correcta cuando
aparece una publicación nueva; no resolverlo suprimiendo la identificación del cálculo.

### G05. Alertas monta toda la lista — alta, coste estructural confirmado

Se contaron 4.901 elementos DOM, con solo 12 ocultos. La lectura es rápida
(21 ms de mediana), pero la pantalla concentra mucho más contenido que las demás.
No se midió una tarea larga en el equipo local: el riesgo de renderizado al crecer
debe distinguirse de una demora ya demostrada.

Paginar o montar grupos progresivamente, manteniendo totales, búsqueda sobre el
conjunto completo, teclado y posición de regreso. Verificar un presupuesto inicial
inferior a 3.000 elementos y repetir con CPU limitada.

### G06. Imagen del bus desproporcionada — alta, confirmado

`/assets/ficha-modular/bus-urbano.png` transfiere 1.665.639 bytes. Es el principal
recurso de la ficha individual, cuya transferencia observada ronda 1,87 MB.
En localhost la imagen tardó unos 11 ms; ese tiempo no representa la LAN ni la
decodificación visual. El volumen sí está demostrado.

Generar WebP o AVIF con tamaño ajustado a su representación y alternativas
responsivas. Conservar el original y reservar dimensiones. Comparar calidad,
nitidez y diseño; objetivo inicial por debajo de 200 kB si la imagen lo permite.

### G07. Editor ERP conserva paneles ocultos montados — media, confirmado

El editor mostró 1.990 elementos, de los cuales 981 estaban ocultos. En
`Components.tsx` los paneles Datos, Uso y Frecuencia utilizan `hidden`.
Se recuperan además configuración de compatibilidad y catálogo técnico al abrir
el editor. Tiempo de respuesta principal y pintura observado: 642 ms, con el
coste de G01 incluido.

Montar solo el panel activo y consultar sus dependencias cuando se necesiten.
Guardar borradores fuera del contenido desmontado. Probar cambio de pestaña,
cancelación, validación y conservación de cambios sin guardar.

### G08. Salidas repetidas incluye evidencia completa en la lista — media, confirmado

En `analysis.py`, `get_repeated_outputs`, las filas incluyen sus `events`.
La página de líquidos pesa 191.053 bytes sin comprimir; mediana 130 ms, p95
156 ms. La página general pesa 109.102 bytes; mediana 111 ms. El SQL de las
muestras finales ocupa aproximadamente 110 y 90 ms, respectivamente.

Separar resumen paginado y evidencia al abrir, fijando el mismo cálculo. Preparar
opciones y agregaciones reutilizables por publicación y filtros. Antes de proponer
índices, medir EXPLAIN de las consultas reales y su selectividad; esta auditoría
no acredita que añadir un índice específico sea la solución.

### G09. Primera lectura de Análisis depende de preparar caché — media, confirmado

Resumen: primera lectura 485 ms, mediana caliente 11 ms. Por componente:
422 ms y 12 ms. El navegador observó 755 y 699 ms hasta respuesta principal
y pintura en sus recorridos iniciales. No son tiempos equivalentes entre sí.

Preparar agregados y dimensiones al publicar o precalentar por revisión, sin
bloquear todas las claves bajo un único candado. Medir procesos recién iniciados,
filtros no visitados y publicaciones nuevas; mantener todos los totales actuales.

### G10. Comparación de componentes aumenta trabajo y respuesta — media, confirmado

Dos ámbitos seleccionados: 56.081 bytes y 48 ms de mediana. Cinco:
127.053 bytes y 94 ms; las filas SQL conocidas pasan de 927 a 1.832.
Son los ámbitos del escenario medido, no un benchmark de todas las combinaciones.

Reducir hidratación no visible y cargar evidencia al expandir. Verificar orden,
conteos globales y filtros antes de introducir paginación adicional.

### G11. Ficha técnica de un bus prepara perfiles de toda la flota — media, confirmado

`compatibility.py`, `technical_profile`, llama a `profiles` y selecciona después
el padrón; también carga actores para anotar correcciones. Mediana 36 ms,
12 consultas y 728 filas conocidas. No es hoy un cuello grave, pero escala con
la flota en una consulta individual.

Resolver solo el padrón y sus actores, reutilizando las mismas reglas de autoridad,
conflictos, correcciones y comparación con Excel. Probar versiones concurrentes.

### G12. Compatibilidad prepara más contexto del necesario — media, confirmado

Resultados: 62 ms de mediana, 21 consultas y 97.351 bytes. `_compatibility_read`
prepara catálogo, sujetos y declaraciones incluso para leer resultados publicados.
La expansión de snapshots agrupa políticas y perfiles: no se ha demostrado una
consulta adicional por cada fila.

Separar preparación de configuración actual y resultados históricos según su uso.
Conservar detección de asociaciones cambiadas y explicaciones históricas desde
snapshots; medir consultas ahorradas antes de ampliar cachés.

### G13. Historial representa 100 cambios a la vez — media, confirmado

La consulta es rápida (10 ms), pero genera 2.415 elementos en la pantalla observada.
Paginar historial y desplegar diferencias extensas bajo demanda, conservando la
auditoría completa y el acceso a todos los registros. No borrar ni archivar datos.

### G14. Construcción e inserción de representaciones domina el worker — alta para recálculos

La última ejecución completa registrada dedicó unos 185 s a
`insert_and_read_models`, el mayor bloque instrumentado. Es una fase amplia:
ese nombre no demuestra que todo el tiempo sea inserción SQL. El pico del proceso
fue de unos 2,99 GB decimales y puede incluir memoria máxima anterior del proceso.

Añadir submedidas de construcción, serialización, envío SQL y consultas; reducir
copias y procesar lotes de inserción dentro de la misma transacción. En
`published_queries.prepare_publication` se acumulan representaciones en memoria
y se vuelve a recorrer `sources` por componente: agrupar e indexar una vez es un
candidato de mejora, aún sin atribución de tiempo individual.

### G15. Cálculo de salidas repetidas es la fase de reglas más costosa — alta para recálculos

El log registra unos 143 s. `_liquid_window` recorre listas de eventos para cada
ventana; `_liquid_cases` vuelve a calcular ventanas y referencias. El código
sugiere trabajo repetido, pero falta perfilado para cuantificar cuánto explica.

Perfilar con las mismas entradas capturadas; evaluar ventanas deslizantes e índices
por vehículo, componente y unidad. Contrastar todos los casos, límites estrictos
de kilometraje, anulaciones, unidades y referencias antes de publicar una alternativa.
No sustituir las reglas de este módulo por las de Consumo de líquidos.

### G16. Firmas de fases son demasiado amplias ante cambios de código — media, confirmado

`phase_cache.rules_fingerprint` incluye todos los módulos de `allin_core`, el
propio módulo de caché y `calculate_preventivos.py`. Un cambio de código ajeno a
una fase puede invalidar su reutilización. Esto no demuestra que toda edición
operativa invalide todas las fases: sus firmas también separan dependencias.

Definir versiones y dependencias explícitas por producto, con prueba de equivalencia
entre cálculo completo y reutilizado. Conservar el manifiesto capturado y referencias
de origen; una firma incompleta puede publicar resultados incorrectos.

### G17. Base y representaciones requieren seguimiento de crecimiento — media, medido

Tamaño observado de la base: unos 7,78 GB decimales. Entre las mayores relaciones,
incluidos sus índices: `published_query_data` 1,80 GB; intervalos históricos
1,29 GB; casos de salidas repetidas 1,29 GB; fuentes 1,17 GB y artefactos de fases
0,57 GB. Son tamaños acumulados, no crecimiento de una sola publicación.

Medir bytes añadidos por publicación y duplicación de payloads. Reducir repetición
mediante referencias inmutables donde sea compatible. Algunas estadísticas de
tablas muestran estimaciones nulas y fechas de análisis ausentes: no prueban falta
de autovacuum, bloat ni ausencia de filas. Verificar procedencia de estadísticas
y planes antes de decidir mantenimiento. No eliminar históricos.

### G18. Preparación de arranque tiene una firma global — media, revisión de código

`scripts/preparation.py` incluye fuentes de apps, paquetes, migraciones y scripts,
también archivos de pruebas con extensiones incluidas. Un cambio puede exigir la
preparación amplia de `prepare_app.ps1`. No se reinició ni se cronometró el arranque
en esta auditoría.

Separar firmas de dependencias Python, esquema, preparación de consultas y build
web. Cambiar una prueba no debería compilar el frontend. Mantener la comprobación
por contenido y la garantía de no servir recursos desactualizados.

## Procesos en segundo plano e importaciones

El último log completo disponible, de esta publicación local, registra:

| Fase | Tiempo registrado aproximado |
| --- | ---: |
| Lecturas de fuentes | 14,0 s |
| Eventos | 56,3 s |
| Análisis | 25,9 s |
| Salidas repetidas | 142,6 s |
| Vida histórica | 30,2 s |
| Paquetes | 2,4 s |
| Fichas | 7,8 s |
| Consumo de líquidos | 70,9 s |
| Proyección | 5,2 s |
| Construcción/inserción de representaciones | 185,2 s |
| Publicación final | 0,08 s |

La suma orientativa es de unos 9,5 minutos; las fases no sustituyen una medida
independiente de tiempo extremo a extremo y algunas medidas pueden contener
subtrabajos. No ejecutar una importación nueva evitó cambiar la publicación vigente.

Los lectores XLSX de `allin_imports/excel_tables.py` y `captures.py` ya utilizan
`read_only=True` y `data_only=True`. No corresponde recomendarles ese cambio como
si faltara. Queda medir una importación controlada en copia de prueba: validación,
lectura, normalización, persistencia y cálculo por separado, con memoria máxima.

## Lo que ya funciona y conviene conservar

- Proyección: APIs calientes entre 11 y 16 ms; 614 elementos DOM iniciales.
  La carga por páginas y el detalle bajo demanda están funcionando en el escenario.
- Bandejas y listas habituales de Componentes: aproximadamente 8–41 ms calientes;
  no comparten el problema del detalle ERP de G01.
- Ficha de componente, filtro de código, vida histórica y opciones de líquidos:
  respuestas calientes pequeñas y rápidas en las consultas medidas.
- Compresión visible: JavaScript principal, 315.458 bytes decodificados frente a
  101.341 transferidos; CSS general, 130.151 frente a 25.841. Hay bloques de módulo
  separados. No se propone repetir la división por módulos como si no existiera.
- Las consultas de líquidos ya aprovechan el índice compartido: ranking 23 ms y
  detalle de 12 cortes 14 ms calientes. Su primera preparación todavía cuesta
  550 ms y 1.689 ms respectivamente, por lo que queda margen en preparación inicial.
- El estado pequeño de publicaciones respondió con una mediana de 20 ms y 798 bytes.
  Este dato no acredita por sí solo todas las cadencias de sondeo ni pestañas ocultas.

## Orden de trabajo recomendado

1. **Consultas repetidas y recursos:** G01, G02, G03, G04 y G06. Beneficio concreto
   con cambios acotados y comparación funcional directa.
2. **Contenido montado y descargas de evidencia:** G05, G07, G08 y G13.
   Conservar diseño, borradores, accesibilidad y alcance de filtros.
3. **Primera preparación y consultas por ámbito:** G09–G12; incluir la primera
   preparación de líquidos sin volver a centrar toda la optimización en ese módulo.
4. **Worker y crecimiento:** instrumentar subfases, después G14–G17 con contraste
   completo/parcial y publicación transaccional. G18 puede abordarse por separado.

Para cada corrección: usar el mismo lote, revisión y filtros; comparar resultados,
consultas, bytes y DOM. Medir al menos 20 muestras calientes y primeras lecturas
en procesos nuevos. Para los recorridos prioritarios, ampliar a 100 muestras y
añadir concurrencia acotada, CPU limitada y red de oficina. No asignar porcentajes
de mejora hasta volver a medir.

Cambios de código deberán ejecutar pruebas del módulo, Ruff, formato y build web
cuando corresponda; cambios de persistencia, migración y `alembic check`. Esta
auditoría documental no requiere reconstruir la app ni alterar el esquema.

## Inventario de mediciones

Las tablas siguientes se generan desde la serie definitiva de evidencias privadas.
API: milisegundos y bytes sin comprimir. Navegador: tiempo de respuesta principal
más pintura y elementos DOM del escenario, con los límites descritos arriba.

### API: 49 escenarios

| Módulo | Escenario | Primera | Mediana caliente | p95 caliente | Bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| Preventivos | panel | 170 | 59 | 98 | 6,019 |
| Preventivos | panel-pagina-2 | 59 | 66 | 104 | 6,123 |
| Preventivos | padron | 176 | 19 | 21 | 33,244 |
| Preventivos | paquete-mantenimiento | 212 | 193 | 207 | 27,460 |
| Preventivos | alertas-padron | 19 | 12 | 12 | 230 |
| Preventivos | alertas-flota | 23 | 21 | 24 | 63,639 |
| Preventivos | lotes | 8 | 7 | 8 | 693 |
| Preventivos | importaciones-excel | 14 | 8 | 9 | 7,496 |
| Componentes | catalogo-componentes | 484 | 8 | 9 | 12,064 |
| Componentes | catalogo-busqueda | 9 | 10 | 11 | 8,440 |
| Componentes | detalle-controlado | 23 | 18 | 19 | 27,901 |
| Componentes | codigos | 20 | 18 | 19 | 64,783 |
| Componentes | codigos-sin-clasificar | 20 | 18 | 21 | 39,651 |
| Componentes | codigo-detalle | 499 | 402 | 460 | 1,522 |
| Componentes | planes | 44 | 37 | 39 | 67,549 |
| Componentes | historial | 14 | 10 | 12 | 76,490 |
| Componentes | mesa-configuracion | 37 | 28 | 32 | 3,425 |
| Componentes | mesa-todos | 20 | 20 | 24 | 5,616 |
| Componentes | mesa-busqueda | 21 | 22 | 25 | 436 |
| Componentes | minimos | 144 | 126 | 186 | 6,154 |
| Componentes | salidas-componente | 15 | 12 | 13 | 1,737 |
| Componentes | compatibilidad-configuracion | 48 | 41 | 46 | 20,738 |
| Componentes | compatibilidad-resultados | 205 | 62 | 69 | 97,351 |
| Componentes | compatibilidad-propuestas | 25 | 9 | 10 | 246 |
| Ficha | vehiculos | 78 | 54 | 135 | 7,190 |
| Ficha | vehiculos-familia | 22 | 16 | 19 | 925 |
| Ficha | vehiculo-detalle | 17 | 16 | 17 | 44,709 |
| Ficha | datos-tecnicos | 42 | 36 | 46 | 8,909 |
| Ficha | catalogo-tecnico | 16 | 13 | 17 | 10,338 |
| Ficha | componentes-flota | 24 | 19 | 25 | 14,584 |
| Ficha | componente-detalle | 31 | 23 | 30 | 34,504 |
| Ficha | componente-codigo | 28 | 25 | 27 | 41,488 |
| Ficha | criticos-2 | 51 | 48 | 111 | 56,081 |
| Ficha | criticos-5 | 242 | 94 | 155 | 127,053 |
| Ficha | liquidos-opciones | 28 | 18 | 20 | 1,392 |
| Ficha | liquidos-ranking | 550 | 23 | 25 | 16,977 |
| Ficha | liquidos-historico-12 | 1689 | 14 | 16 | 9,091 |
| Análisis | resumen | 485 | 11 | 13 | 13,630 |
| Análisis | resumen-ultimos-30-dias | 110 | 9 | 10 | 6,744 |
| Análisis | componente | 422 | 12 | 13 | 28,292 |
| Análisis | vida-historica | 38 | 24 | 26 | 16,639 |
| Análisis | vida-historica-intervalos | 261 | 20 | 21 | 12,019 |
| Análisis | salidas-repetidas | 237 | 111 | 150 | 109,102 |
| Análisis | salidas-repetidas-liquidos | 136 | 130 | 156 | 191,053 |
| Proyección | resumen | 17 | 11 | 13 | 790 |
| Proyección | vehiculos | 44 | 16 | 17 | 6,343 |
| Proyección | demanda | 23 | 15 | 18 | 9,211 |
| Proyección | detalle-vehiculo | 19 | 16 | 18 | 10,275 |
| Transversal | estado-publicacion | 26 | 20 | 24 | 798 |

### Navegador: 22 recorridos

| Vista | Respuesta principal + pintura (ms) | Elementos DOM |
| --- | ---: | ---: |
| inicio | 117 | 151 |
| ficha-lista | 272 | 621 |
| ficha-bus | 270 | 362 |
| ficha-componentes | 247 | 1,145 |
| ficha-criticos | 310 | 1,396 |
| ficha-liquidos | 267 | 540 |
| analisis-resumen | 755 | 773 |
| analisis-componente | 699 | 1,363 |
| analisis-vida | 268 | 651 |
| analisis-repetidas | 357 | 687 |
| preventivos-vehiculos | 389 | 576 |
| preventivos-alertas | 218 | 4,901 |
| preventivos-importaciones | 248 | 266 |
| componentes-lista | 270 | 790 |
| componentes-codigos | 255 | 988 |
| componentes-planes | 275 | 1,130 |
| componentes-pendientes | 243 | 708 |
| componentes-historial | 247 | 2,415 |
| proyeccion | 246 | 614 |
| editor-componente | 297 | 1,421 |
| editor-codigo | 642 | 1,990 |
| ficha-codigo | 258 | 706 |
