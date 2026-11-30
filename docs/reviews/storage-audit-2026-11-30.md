# Auditoría de espacio y rendimiento de PostgreSQL

Medición del 30 de noviembre de 2026 sobre la copia de esta PC, con PostgreSQL
17.11 y esquema `0042_component_plan_settings`. Las consultas se ejecutaron en
transacciones de solo lectura. Las cifras de disco corresponden a la base de
PostgreSQL. El ZIP de traslado ocupa 5,77 GiB.

| Objeto | Espacio | Contenido |
| --- | ---: | --- |
| Base completa | 84,72 GiB | Tablas, índices y demás objetos de la base |
| `published_query_data` | 63,58 GiB | Resultados preparados de varios módulos |
| Filas de `published_query_data` | 53,08 GiB | Tabla principal |
| Índice de `published_query_data` | 10,42 GiB | Clave primaria por publicación, tipo e identidad |
| Intervalos de Vida histórica | 3,68 GiB | Filas e índices |
| Casos de salidas repetidas | 3,57 GiB | Filas e índices |
| Distancias diarias de Líquidos | 2,46 GiB | Filas e índices |
| Movimientos de Análisis | 2,26 GiB | Filas e índices |
| Artefactos de recálculo | 1,92 GiB | Resultados intermedios reutilizables |

Dos muestras de páginas del 0,25 % con semillas 23 y 91 situaron
`stock-review` entre el 79,4 % y el 79,7 % de los bytes de las tuplas
muestreadas. Esa proporción corresponde a aproximadamente 42 GiB de la tabla
principal. Incluye incidencias locales y resultados que deben mantenerse.
El ahorro en índices y el espacio que devolvería una reconstrucción se medirían
en una copia compactada. [Mediciones de tamaño de PostgreSQL](https://www.postgresql.org/docs/17/functions-admin.html#FUNCTIONS-ADMIN-DBSIZE)

## Prioridad 1. Compartir las filas idénticas de Stock antiguo

PostgreSQL registra diez publicaciones antiguas con 48.944.873 filas declaradas,
dos materializadas con revisión compartida y cuatro que referencian un origen ya
materializado. Las filas declaradas por las referencias describen sus resultados
lógicos. La variante actual guarda las revisiones comunes una vez por horizonte
y conserva las incidencias propias de cada ubicación. En el ensayo anterior del
mismo conjunto de 309 buses, preparar Stock tomó 983,73 s en el formato antiguo
y 53,25 s en el compartido. Asociar una cobertura equivalente tomó 0,032 s.
[Contrato de Stock](../modules/stock.md#datos-y-cálculo) · [Medición anterior](../decisions/068-performance-publications.md#referencia-de-la-copia-80025434-con-309-buses)

Para una copia compactada, reutilizar ese formato para las publicaciones antiguas.
Comparar el JSON completo por publicación, horizonte, ubicación y posición.
Compartir solo la secuencia de incidencias globales que coincida exactamente y
conservar las incidencias locales con su posición original. Mantener la identidad
de cada publicación, sus referencias de origen, sus metadatos, capturas, fuentes y
auditoría. Para cada publicación, verificar también los filtros que deben devolver
cero. Conservar la representación actual en cualquier corte que tenga diferencias
o ubicaciones sin una equivalencia comprobada.

En la publicación de 6.334.616 filas se compararon los 39 ámbitos registrados
en sus metadatos con el ámbito general. Los seis ensayos iniciales sobre un
sector y una sede verificaron además que los ordinales comenzaban en cero
y eran consecutivos. El contraste de los 39 ámbitos por los tres horizontes
comprobó 5.998.668 filas `unresolved` repetidas con el mismo JSON y ordinal,
sin diferencias. Sus tuplas suman 5,13 GiB en esa sola publicación. La cifra
excluye el índice y mide las filas repetidas almacenadas. El espacio recuperado
se verifica después de reconstruir y medir la copia compactada.

## Prioridad 2. Acotar el índice de «Por revisar»

La lectura usa el mismo índice compuesto para varios tipos de filas. En una
consulta histórica con sector, PostgreSQL eligió recorrer la tabla completa para
devolver una página. Un ensayo de solo lectura separó la consulta de incidencias
locales de la consulta de incidencias globales. En cada rama conservó el filtro
de prefijo y dio al índice los límites de las claves ordinales de Stock.
Los resultados se combinaron con el orden y la paginación del lector vigente.
Los límites se probaron con la configuración regional `en_US.utf8` de esta
copia. Antes de utilizar la variante hay que confirmar el orden de las claves
en la configuración regional del destino Windows y verificar el formato
ordinal para las publicaciones compatibles.

| Caso | Conteo actual → ensayo | Página actual → ensayo |
| --- | ---: | ---: |
| Stock reciente, ámbito general | 257 → 37 ms | 215 → 37 ms |
| Stock histórico, sector | 1.781 → 35 ms | 16.850 → 49 ms |
| Stock reciente, sector y búsqueda con comodín | 319 → 51 ms | 260 → 52 ms |

El total, los 25 resultados y su orden coincidieron en los tres casos. Las
cifras corresponden a ejecuciones puntuales de SQL con `EXPLAIN ANALYZE` en
esta PC. El número de bloques usados por la página histórica bajó de 6.957.811
a 7.666. La variante aprovechó la clave primaria existente en ambos tipos
de filas. Antes de incorporar el cambio, repetir la medición con caché fría y
caliente y con la app sirviendo la solicitud completa. La prueba mide lectura
de Stock. La duración de la preparación y el recálculo tiene su propio contraste.

## Cuándo se puede adoptar

1. Construir la copia compactada en una unidad de pruebas con capacidad para la
   base, los índices temporales y los archivos de transacciones. Medir por
   separado la base compactada, el ZIP resultante y el pico de disco al restaurar.
2. Comparar las diez publicaciones antiguas completas. Verificar conteos, orden,
   páginas que cruzan el límite entre resultados globales y locales, búsquedas con
   comodín, motivos, ámbitos válidos e inválidos y referencias a publicaciones.
   Correr las pruebas del lector y del worker después de restaurar el candidato.
3. Con las mismas fuentes y condiciones, comparar consultas de Stock archivado
   y reciente, preparación nueva de Stock y reutilización de cobertura. Comparar
   también el recálculo diario de Preventivos con reutilización y en modo
   completo. Si aparece una regresión reproducible, corregirla antes de promover
   la copia. Medir por separado la duración de la compactación puntual.

Los contadores de uso y de filas muertas estaban vacíos al iniciar la base para
esta auditoría. Las muestras sí muestran un volumen alto de resultados existentes.
En ellas, las filas `stock-review` no usaban compresión TOAST. `VACUUM FULL` y
`REINDEX` preservan esas filas repetidas y la clave primaria del producto permite
buscar filas por publicación. La reconstrucción física requiere una justificación
distinta. `VACUUM FULL` bloquea la tabla y requiere espacio adicional durante la
operación. Los artefactos de recálculo y las referencias de Vida histórica merecen
un ensayo aparte si el espacio sigue siendo un problema después de Stock.
[Mantenimiento de PostgreSQL](https://www.postgresql.org/docs/17/routine-vacuuming.html) · [Cuándo reconstruir índices](https://www.postgresql.org/docs/17/sql-reindex.html)

Pasaron 44 pruebas dirigidas de Stock, publicación histórica y reutilización de
Preventivos. La compactación integral y sus tiempos se comprobarían como parte
del ensayo en una copia.
