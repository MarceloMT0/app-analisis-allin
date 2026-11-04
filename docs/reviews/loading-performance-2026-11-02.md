# Auditoría de cargas y optimización — 2026-11-02

Alcance ampliado: consultar la [auditoría de toda la app](full-app-performance-audit-2026-11-02.md). Este informe conserva las mediciones y mejoras específicas de líquidos.


## Resultado

La demora más visible y reproducible estaba en el histórico de Consumo de líquidos.
Se aplicó una optimización de lecturas e índices en memoria, conservando exactamente
las respuestas. Análisis general y Componentes tienen trabajo adicional en su primera
carga; Ficha y Proyección ya responden con rapidez en los recorridos medidos.
La distribución, los controles y las reglas de consumo no cambiaron.

## Método y límites

- Once operaciones HTTP de solo lectura: una primera petición con cachés Python
  vacías y veinte repeticiones por operación, en procesos aislados de la API activa.
- Misma publicación y parámetros antes/después; comparación SHA-256 del cuerpo
  completo de cada respuesta. Los once cuerpos son idénticos.
- PostgreSQL permaneció encendido: «fría» significa sin caché de la aplicación,
  no un servidor/disco recién arrancado. Las primeras peticiones son muestras
  individuales; las medianas calientes usan veinte muestras.
- Dos pases de la implementación final permiten observar variación por carga del
  equipo. Las diferencias de Análisis/Componentes, cuyo código no se cambió, no se
  atribuyen a esta optimización.
- Navegador real a 1440×1000 en cinco vistas, contextos nuevos y backend previamente
  consultado; captura de tiempos, recursos, DOM, errores y tareas largas.
- No se cambiaron fuentes, clasificaciones, históricos ni publicaciones. No hay
  migración de datos. Evidencias y scripts quedan privados en `data/local`.
- Las lecturas adicionales de Preventivos y de la configuración/bandeja de
  Componentes se realizaron sobre la app activa y se informan por separado.

## Hallazgos

| Prioridad | Parte | Evidencia y causa | Estado |
| --- | --- | --- | --- |
| Alta | Histórico de líquidos | 2,52 s para seis meses y 2,75 s para ampliar a doce. Hasta 404.166/429.867 filas recuperadas; repetición de lectura, conversión y ordenación de los mismos kilómetros por corte. | Corregido |
| Alta | Copias del histórico | Cada corte copiaba las filas y referencias de toda la flota para devolver un solo padrón. Con caché caliente: 52/93 ms para 6/12 meses. | Corregido |
| Media | Cambio de líquido | La primera consulta de Hidrolina volvía a recuperar kilómetros ya leídos para Aceite motor: 489 ms. | Corregido mediante índice compartido |
| Media | Análisis general | Primera carga aislada 0,5–1,0 s; SQL domina la petición. En el registro de uso existe una observación de 3,05 s. Agregaciones y conteos distintos sobre el conjunto publicado. La caché reduce las siguientes a unos 8–11 ms. | Pendiente de una preparación más completa en el worker |
| Media | Catálogo de Componentes | Primera construcción 0,38–0,57 s en los pases; registro de uso de 0,83 s. Construcción del catálogo efectivo, normalización, frecuencias y adaptación de contratos. Las siguientes rondan 7–10 ms. | Pendiente de precalentamiento/optimización de construcción |
| Separada | Cálculo del worker | La publicación completa registrada tardó unos 9,5 minutos y llegó a 2,99 GB de memoria máxima. Destacan inserciones/representaciones, Salidas repetidas y preparación de líquidos. No forma parte del tiempo de una lectura ordinaria. | No modificado en esta tarea |

Los picos de latencia durante otras tareas no permiten atribuir causalidad al worker
sin una prueba de contención controlada; no se presume un problema de autovacuum.

## Mejora aplicada

`DailyDistanceIndex` mantiene días, kilómetros e incidencias en buffers compactos.
Encuentra el corte mediante búsqueda binaria y reutiliza el evaluador de ventana;
no vuelve a ordenar los días ni cambia el orden de suma, el borde estricto de
15.000 km o la detección de datos faltantes/incorrectos.

La API comparte ese índice entre líquidos y cortes de una misma publicación de
origen. Recupera únicamente rangos aún no cargados, ampliables hacia fechas anteriores
o posteriores. Conserva dos orígenes en LRU. Un bloqueo por origen coordina primeras
lecturas simultáneas; no mantiene el bloqueo global durante SQL/cálculo. Un fallo
descarta el índice parcial y permite reconstruirlo en la siguiente petición.

El histórico selecciona el padrón antes de copiar un resultado en caché. Las
referencias se siguen calculando sobre la flota completa antes de filtrar/paginar.
Se añaden métricas técnicas de espera, lectura, evaluación, días leídos y buffers.

| Operación | Primera petición antes | Primera petición después, dos pases | Mediana caliente antes | Mediana caliente después |
| --- | ---: | ---: | ---: | ---: |
| Ranking de líquidos | 524 ms | 437–491 ms | 20 ms | 19–23 ms |
| Histórico de 6 meses | 2.525 ms | 775–1.287 ms | 52 ms | 12–19 ms |
| Ampliación de 6 a 12 meses | 2.746 ms | 648–989 ms | 93 ms | 12–16 ms |
| Otro tipo de líquido tras las consultas anteriores | 489 ms | 110–157 ms | 19 ms | 19–26 ms |

Lecturas del histórico de seis meses: 404.166 → 55.036 filas y 34 → 18 consultas.
Ampliación a doce meses: 429.867 → 35.543 filas y 34 → 14 consultas. Los buffers
compartidos del recorrido completo ocupan 2.672.000 bytes para 167.000 días
(2,55 MiB; no incluye objetos auxiliares, respuestas ni buffers temporales del driver).

## Interfaz observada

| Vista | Lista para consultar | Elementos DOM | Transferencia aproximada |
| --- | ---: | ---: | ---: |
| Componentes | 220 ms | 790 | 202 KiB |
| Ficha de vehículos | 245 ms | 621 | 186 KiB |
| Consumo de líquidos | 227 ms | 540 | 188 KiB |
| Análisis general | 650 ms | 773 | 176 KiB |
| Proyección | 220 ms | 614 | 164 KiB |

En esos cinco recorridos no se registraron errores JavaScript, desbordamiento
horizontal ni tareas de más de 50 ms. Son observaciones de este equipo, no garantías
para todos los dispositivos o filtros. La interfaz observada es ligera; la prioridad
está en preparar/reutilizar los datos de las primeras consultas.

## Siguiente prioridad

Consultas adicionales: Preventivos tardó 113 ms en la primera petición y 66 ms
de mediana caliente; la configuración de la mesa de Componentes, 639/34 ms;
la bandeja inicial, 27/23 ms (21 muestras por operación). La selección inicial de
la bandeja no tenía sugerencias; se midieron también Todas y una búsqueda y se
conservó su evidencia aparte. El coste principal del editor estaba en preparar
la configuración.

1. Publicar el resumen global de Análisis con el worker y consultar agregados por
   sus referencias de producto. Mantener las agregaciones filtradas y comprobar
   conteos, cantidades, costes, dimensiones y filtros contra la lectura actual.
2. Perfilar la construcción efectiva de Componentes y precalentarla por lote y
   revisiones tras una publicación/edición. Conservar control de versiones y
   actualización inmediata de las correcciones; evitar precalentar datos obsoletos.
3. Tratar el cálculo prolongado del worker como una mejora separada: firmas de
   fases, coste de inserción y recuperación. Comparar ejecución completa/reutilizada
   antes de cambiar invalidaciones o publicaciones.

## Validación

- Igualdad completa de las once respuestas antes/después, con la misma publicación.
- Pruebas de ventanas, unidades, referencias, evidencia, cambios de corte y ventanas
  superiores a un año, además de reutilización entre líquidos.
- Pruebas de lectura simultánea en frío y recuperación tras fallo parcial.
- Suite completa Python: 340 pruebas aprobadas; dos pruebas web del recorrido de
  líquidos aprobadas. Comprobación real en escritorio y móvil.
- Ruff, pruebas Python/web pertinentes, build, formato y `alembic check`.
- Comprobación final sobre la app integrada, con operaciones de navegador de solo lectura.
