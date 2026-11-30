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

## Reserva para importar y recalcular en oficina

El worker usa el máximo entre 16 GiB y dos veces el tamaño de PostgreSQL más
8 GiB. En la copia de 33,01 GiB, ese control pide 74,03 GiB libres antes de
tomar un trabajo de oficina. La estimación de crecimiento del informe de
capacidad registra tamaños cuando cambia el lote publicado. Para dimensionar
el trabajo conviene medir también el pico de archivos temporales y WAL y el
crecimiento producido por recálculos del mismo lote.

`Actualizar.ps1` usa el mismo control antes de respaldar y preparar una versión.
El respaldo puede mantener al mismo tiempo el ZIP original, el cifrado y el
ZIP descifrado de verificación, además de los respaldos que ya estaban en el
disco. El reemplazo de datos tiene su propia comprobación de capacidad. Separar
los controles permite evaluar cuánto espacio requiere el trabajo habitual y
calcular el de mantenimiento según los archivos y volúmenes que usa.

### Ensayo en PostgreSQL 17 nativo de Windows

Se reprodujo el paso del lote publicado el 14 al del 18 de noviembre de 2026
con los Excel reales de Kilometraje y Salidas. La carga creó un lote de
1.107.079 filas y recalculó 309 buses. Se conservó la configuración de
durabilidad de oficina (`wal_level=replica`, `fsync=on` y `full_page_writes=on`).
La base temporal incluyó las tablas originales y 976.137 filas de consulta
necesarias para el corte de partida. Se omitió el resto del historial de
consultas preparadas para que la prueba cupiera en esta PC.

El pico es el incremento máximo observado en las carpetas de datos, WAL y
fuentes desde el inicio de la etapa. La revisión usó 0,05 GiB adicionales, la
importación llegó a 0,50 GiB adicionales y el recálculo diario llegó a 2,17 GiB
adicionales sobre lo que ya ocupaba la importación. El flujo de punta a punta,
incluidas Alertas, Compatibilidad y 335.948 filas nuevas de Stock, alcanzó
**2,76 GiB adicionales**. Después quedaron 2,39 GiB de crecimiento en la base
y 0,05 GiB en fuentes. El WAL en disco alcanzó 1,00 GiB en total y los
temporales de PostgreSQL ocuparon hasta 0,17 GiB en simultáneo.

El recálculo completo del mismo lote y sus trabajos posteriores alcanzaron
**1,93 GiB adicionales** y dejaron 1,51 GiB más en la base. Al ejecutar ambos
flujos seguidos, el pico fue **4,54 GiB adicionales** desde el inicio. El uso
permanente aumentó 3,90 GiB en la base y 0,05 GiB en fuentes. El recálculo
normal y el completo produjeron el mismo estado de los 309 buses, las mismas
941 filas de resumen de Vida histórica, la misma proyección y las mismas 291
ocurrencias de Alertas MP comparadas. Stock reutilizó las 335.948 filas de la
publicación diaria después del recálculo completo. Para reproducir la cola,
se repuso el estado de los episodios de Alertas del corte más reciente en la
copia de prueba y se comprobó que la solicitud agrupada tenía un sucesor
completado. El informe de bytes queda en `data/local/capacidad-oficina-20261130/`.

**Reserva operativa de Allin 1.3.2.** Los 16 GiB libres para
iniciar trabajos de oficina dejan margen frente al pico combinado de 4,54 GiB.
Con la base de 33,01 GiB, 55 GiB libres antes de instalar dejan espacio inicial
para el programa, las fuentes y ese margen. La prueba completa en destino
debe incluir todo el historial de consultas y el tamaño real de sus fuentes.
La validación previa a una actualización mantiene el cálculo de mantenimiento,
unos 74,03 GiB libres con este corte. Los respaldos usan su espacio de trabajo.
El crecimiento de 2,44 GiB de esta carga consume capacidad para publicaciones
posteriores. Medir los siguientes lotes y los recálculos del mismo lote antes
de estimar el espacio de varias semanas.
