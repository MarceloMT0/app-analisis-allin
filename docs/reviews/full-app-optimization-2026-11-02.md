# Optimización de Allin — 2 de noviembre de 2026

Implementación posterior a la [auditoría global](full-app-performance-audit-2026-11-02.md).
Se optimizaron consultas de Componentes, Preventivos y Análisis, representación de
alertas y editores, recursos de Ficha, una operación del worker y preparación web.
La aplicación local integrada se reinició en 8002; PostgreSQL de esta copia sigue
en 5434. No se importaron fuentes ni se solicitó una publicación nueva.

## Comparación de API

Mismo equipo, lote y escenarios; primera lectura más 20 repeticiones en un proceso
API aislado. Las columnas siguientes comparan medianas calientes y p95 calientes,
no tiempos completos de pantalla ni arranque en frío. No se prometen estos tiempos
en la LAN. La serie posterior completó 49 escenarios y 1.029 respuestas HTTP 200.

| Consulta | Mediana antes | Mediana después | p95 antes → después |
| --- | ---: | ---: | ---: |
| Detalle de código ERP | 402 ms | 15 ms | 460 → 16 ms |
| Plan de mantenimiento del bus | 193 ms | 14 ms | 207 → 15 ms |
| Cantidades mínimas | 126 ms | 66 ms | 186 → 69 ms |
| Salidas repetidas, general | 111 ms | 24 ms | 150 → 30 ms |
| Salidas repetidas, líquidos | 130 ms | 25 ms | 156 → 29 ms |

El detalle ERP pasa de unas 13.130 filas SQL conocidas a 219; el plan, de 7.104
a nueve; mínimos, de 5.991 a 50. Son las muestras finales instrumentadas, no
conteos acumulados de la serie. Las lecturas iniciales todavía pueden construir
catálogos; no se acredita una mejora equivalente de caché fría.

## Cambios aplicados

- **G01:** detalle ERP reutiliza la instantánea efectiva existente por lote y
  revisiones; mantiene consulta de procedencia de clasificación y frecuencias.
  Conserva la declaración propietaria de códigos equivalentes y su precedencia.
- **G02:** mínimos importados se preparan una vez por lote y conexión. Las
  correcciones, variantes, unidades y versiones siguen resolviéndose en cada lectura.
- **G03:** catálogo de paquetes compartido por lote y revisiones de catálogo y
  frecuencias. El estado del bus, MP y ejecuciones se consulta por separado.
  Una revisión cambiada durante su construcción devuelve 409.
- **G04–G05:** Alertas espera la identidad de publicación antes de consultarse;
  lista de 25 elementos por página, con contador y filtros sobre todos los datos.
  La vista compacta del bus conserva su comportamiento. La página se conserva en URL.
- **G06:** imagen del bus con WebP responsivo de 384 y 768 píxeles, dimensiones
  reservadas y PNG original conservado. Archivos de 24.628 y 63.644 bytes frente a
  1.665.339 del original. Generador: `scripts/optimize_ficha_image.py` (Pillow como
  herramienta de preparación, fuera del runtime HTTP).
- **G07:** solo se monta la pestaña visible del editor ERP. Compatibilidad y catálogo
  técnico se consultan al entrar en Uso o abrir su editor. Los borradores siguen en
  el componente padre. Las sugerencias de componente/sistema se montan al enfocar
  el campo y se filtran por lo escrito, manteniendo entrada libre.
- **G08, parcial:** Salidas repetidas reutiliza su respuesta inmutable por publicación
  y filtros con la caché acotada existente. Se conserva el contrato completo con
  evidencia; no se ha introducido una API de evidencia separada.
- **G15, parcial:** ventana de líquidos separa eventos válidos y no comparables en
  una pasada. Evita buscar cada evento en otra lista con comparaciones de dataclasses.
  Se conservan orden, duplicados, límites estrictos, fechas/OT y unidades.
- **G18, parcial:** la preparación distingue la firma de fuentes web y artefactos.
  Un cambio exclusivo de API no recompila la web si el build sigue vigente. Cambios
  de fuentes web o artefactos alterados obligan a compilar; `-Force` mantiene
  preparación completa. Las pruebas web quedan fuera de la firma de ejecución.

Las dos cachés nuevas de preparación son acotadas a ocho claves, separan conexiones
y lotes, coordinan una construcción por clave y descartan construcciones fallidas.
No conservan instancias ORM. Las fuentes importadas se consideran inmutables dentro
de su lote; una importación nueva utiliza otra clave. No se cachean cambios técnicos
editables como si fueran fuentes importadas.

## Interfaz y recursos

Se repitieron los 22 recorridos a 1440 × 1000 y comprobación a 390 × 844, sin
errores de página, respuestas de datos fallidas ni desbordamiento del documento.
No se ejecutaron guardados sobre la base real. Estas muestras no son percentiles.

| Medida | Antes | Después |
| --- | ---: | ---: |
| Elementos DOM de Alertas | 4.901 | 570 |
| Descargas iniciales de la lista de alertas | 2 | 1 |
| Elementos DOM del editor ERP | 1.990 | 1.041 |
| Elementos ocultos del editor ERP | 981 | 32 |
| Transferencia de ficha individual en contexto nuevo | ~1,87 MB | ~229 kB |

La comprobación detallada aclaró G07: la mayoría de nodos ocultos eran opciones
de datalist (926 componentes y 14 sistemas), no grandes formularios ocultos. Por
eso desmontar pestañas se complementó con sugerencias bajo demanda. El editor
mantiene las mismas opciones disponibles al escribir y sus borradores.

## Worker: alcance comprobado

En una muestra sintética reproducible de 400 eventos y sus 400 ventanas, tres
ejecuciones por implementación dieron medianas de 1.424 ms antes y 17 ms después.
Se compararon todos los eventos válidos e inválidos de ambas implementaciones.
Una prueba adicional cubre kilometrajes ausentes, reinicios, unidades distintas,
duplicados y los límites de 15.000 km.

Este resultado corresponde únicamente a `_liquid_window`. No demuestra que toda
la fase ni el recálculo de 9,5 minutos mejore en la misma proporción. No se volvió
a ejecutar un cálculo completo para reemplazar la publicación vigente; el worker
reiniciado utilizará la mejora en su siguiente trabajo autorizado.

## Verificación

- Suite Python completa: **344 pruebas aprobadas**, incluyendo concurrencia/fallo de caché,
  procedencia de equivalentes y firma de preparación.
- **55 pruebas web aprobadas** de Componentes, compatibilidad, Ficha y Preventivos; prueba nueva
  de una sola descarga y acceso a la última página de 51 alertas.
- Comparación byte a byte de ocho respuestas reales de detalle ERP/paquete frente
  a los adaptadores previos, sin diferencias.
- Ruff, formato web, build y `alembic check`; sin cambios de esquema.
- Fuentes, publicaciones y operaciones preservadas. Instrumentos, logs, resultados
  y capturas privadas permanecen excluidos de Git en `data/local/`.

Evidencias principales: `full-app-api-optimized-20261102.json`,
`full-app-browser-optimized-final-20261102.json`,
`optimization-equivalence-20261102.json` y `liquid-window-optimization-20261102.json`.

## Observaciones que siguen abiertas

G09–G14, G16–G17 requieren trabajo adicional o perfilado: primera preparación de
Análisis, comparación de varios componentes, perfiles técnicos por padrón,
contexto de compatibilidad, historial, construcción/inserción de representaciones,
firmas de fases y crecimiento de almacenamiento. G08, G15 y G18 tienen mejoras
parciales indicadas arriba. No se atribuyen mejoras a funciones que no cambiaron,
ni se considera eliminado el coste completo del worker.

Los cambios de lectura pueden revertirse a los adaptadores anteriores sin migración
de datos. La reversión de recursos puede volver al PNG conservado. No se borraron
históricos, auditorías ni publicaciones para obtener estas mejoras.
