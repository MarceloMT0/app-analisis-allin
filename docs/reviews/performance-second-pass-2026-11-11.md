# Segunda revisión de rendimiento — 2026-11-11

Se completa la segunda pasada sobre la interfaz definitiva. Se conservan diseño,
reglas, operaciones, filtros, páginas, publicación fija y preferencias locales.

## Cambios

- Panel de análisis, Histórico por intervalos y Consumo de líquidos reutilizan la
  respuesta inicial bajo la clave de su publicación resuelta. Escribir el ID en
  la URL ya no descarga de nuevo los mismos datos. Se conserva la fecha de caché,
  el alcance exacto y el comportamiento de recarga con una publicación explícita.
- Actualizar Histórico reutiliza la respuesta recién solicitada para su primera
  página; no vuelve a consultar la página anterior. Líquidos reutiliza las opciones
  que acaba de recibir, incluida la transición de pendiente a preparado dentro de
  una misma publicación.
- Compatibilidad aplica el ámbito de componente/sistema antes de cargar y resolver
  declaraciones, variantes y configuración. Incluye también los códigos del destino
  aunque conserven una declaración de otro componente, para mantener los conflictos
  revisables. La selección une sujetos y códigos; no elimina reglas heredadas.
- Se reutiliza la selección del catálogo y la normalización de los filtros en lugar
  de recorrerlos y normalizarlos repetidamente. Las llamadas sin ámbito del worker
  y de las operaciones mantienen el contrato completo.

La mejora usa las cachés de TanStack Query existentes y consultas SQL filtradas;
no incorpora otra caché global de datos editables, dependencias ni migraciones.

## Medición antes y después

Mismo lote y equipo, GET en localhost, dos calentamientos y siete muestras. Medianas
de consultas completas; no son tiempos totales de renderizado ni percentiles de oficina.

| Consulta | Antes | Después |
| --- | ---: | ---: |
| Compatibilidad, ACEITE MOTOR, una fila | 289,84 ms | 176,81 ms |
| Configuración de Compatibilidad, ACEITE MOTOR | 140,61 ms | 49,42 ms |

Reducciones observadas: aproximadamente **39 %** y **65 %**, respectivamente.
En el build servido, las lecturas iniciales de opciones del Panel y de Líquidos,
y la lectura inicial del Histórico, pasan cada una de **dos solicitudes a una**.
No se extrapola esta reducción al resto de llamadas necesarias de esas pantallas.

El perfil de la configuración pasa de unas 396.000 a 105.000 llamadas de funciones
con instrumentación; el tiempo de resolución de declaraciones pasa de unos 146 a
18 ms. El objetivo es evitar filas y deserialización ajenas al ámbito, no alterar
el resultado ni añadir índices sin evidencia.

## Comprobaciones

- **79 pruebas API/reglas correctas**, incluidas compatibilidad, herencia, variantes,
  reclasificación, propuestas, configuración actual, rendimiento y alternativas.
- **210 pruebas de navegador correctas**. Se amplían las comprobaciones de lecturas
  duplicadas y se verifica además la recuperación de Líquidos mediante actualización
  explícita de una publicación inicialmente pendiente.
- Ocho comparaciones reales, en transacción de solo lectura, entre la función
  anterior y la actual: ámbitos completos, componente, sistema, vacío y páginas.
  Las respuestas completas coinciden.
- Una prueba aislada introduce 40 declaraciones ajenas y confirma que una consulta
  de aceite solo resuelve sus dos declaraciones explícitas; conserva la variante,
  la regla de componente heredada y el conflicto del código reasignado.
- Build, formato, Ruff y `alembic check` correctos. La comprobación real del navegador
  bloquea métodos distintos de GET/HEAD; las tres pantallas conservan su título y
  no presentan errores de JavaScript ni desbordamiento a 1440 px.

Perfiles, respaldo de archivos, logs, muestras y comparaciones quedan exclusivamente
en `data/local/performance-second-pass`, ignorado por Git. Esta copia sigue en
8002/5434, base `allin_analisis`. No se modifican oficina, fuentes legacy, datos
operativos, reglas del worker ni remotos; no se crean commits, etiquetas o ramas.

Las mediciones de consultas no certifican el rendimiento de importaciones largas
ni el tiempo completo del worker. Esta revisión no amplía ese alcance.
