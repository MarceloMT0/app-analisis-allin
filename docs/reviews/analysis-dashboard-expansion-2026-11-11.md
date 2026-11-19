# Ampliación del catálogo del Panel de análisis

Fecha: 2026-11-11. Ruta: `/app/datos/panel`.

## Entrega

24 tarjetas disponibles; se conservan el diseño inicial y las distribuciones
guardadas. Paleta por categoría, buscador `*`, asas, esquina de tamaño, teclado,
animación y protección del borrador. Las categorías son:

- Salidas: movimientos, evolución, rankings de componentes/buses/familias/sistemas,
  buses con salidas, códigos, OT, componentes y última salida.
- Costos: conocido, cobertura de precios y costo por salida valorizada.
- Repeticiones: total y primeros casos según prioridad publicada.
- Vida histórica: intervalos válidos finalizados en el período.
- Calidad: intervalos excluidos.
- Estado de componentes: posiciones padrón–componente por estado publicado.
- Flota: composición por estado operativo.
- Programación: distribución de estados de MP y buses por atender.
- Demanda: necesidades, costo conocido y necesidades por resolver.

La paleta subdivide cada categoría por presentación: Indicadores, Gráficos de
barras y Gráficos de columnas y líneas. Los subgrupos vacíos se omiten y la
búsqueda admite el tipo visual. No se añadieron tarjetas nuevas en este ajuste:
siguen disponibles las 24 descritas, sin interpretar que representan todos los
elementos posibles del documento externo. Una prueba de navegador verifica los
conteos por tipo, búsqueda `*barras*` y selección/guardado desde los subgrupos.
La jerarquía visual distingue categorías con cabecera cálida y contador, y tipos
con franja neutra, icono, borde naranja y sangría de las tarjetas.
Ambos niveles son replegables desde sus cabeceras con ratón, Enter o Espacio;
replegar no quita tarjetas ni cambia la distribución o sus filtros.

Contexto global: publicación/familias/padrones. Período para historial, corte para
estados y horizonte propio para demanda. Cada tarjeta tiene sus filtros locales
admisibles, visibles y recuperables en URL. Componente puede aplicarse a varias
tarjetas tras revisar sus destinatarios. Limpiar globales conserva locales; también
existen limpieza por tarjeta y conjunta. Se conservan filtros al profundizar y volver.

## Contratos y rendimiento

Opciones incorpora identidades y vocabularios publicados. Resumen incorpora
conteos distintos; ranking admite familia/sistema, incluido sistema vacío.
`GET /analisis/panel/tarjeta` agrega historial, estados preparados y necesidades
publicadas. Todo se fija al cálculo solicitado y filtra antes de agregar.
La selección y los pendientes de demanda permanecen bajo autoridad del worker.
Consultas iguales comparten caché; ocultar el último consumidor cancela su lectura.
Sin descargas completas de ERP ni llamadas por cada fila.

Los adaptadores de Movimientos/Repeticiones reciben condición/sistema exacto
cuando corresponde y permiten retirar esos alcances. Se conserva el contrato
anterior cuando no se envían parámetros nuevos.

## Verificación

- API aislada: publicación A/B y productos reutilizados, identidad exacta,
  intersección familia/padrón, cero conocido, ausencia de precios, condiciones,
  intervalos válidos/excluidos, estados y demanda a 30/60/90 días.
- Navegador interceptado: catálogo, filtros independientes, limpieza, regreso,
  recarga, geometría v1 con 24 tipos, arrastre, tamaño, cancelación y teclado.
- Revisión a 1440/1024/390/320 px, con ventanas y paleta sin desbordamiento de página.
- Build, formato, Ruff y Alembic comprobados; evidencia y resultados de comandos
  en `data/local/dashboard-expansion`, ignorado por Git.

Comprobaciones ejecutadas: 215 pruebas web generales, 29 de los recorridos
afectados y 16 del panel tras los ajustes finales; 19 pruebas API y seis de
regresión de los nuevos lectores tras verificar PostgreSQL. Las pruebas aisladas
del panel ya pasaban antes de ampliar (cuatro casos).

Las 24 tarjetas se abrieron además en un navegador aislado con la API real y
métodos distintos de GET/HEAD bloqueados: sin errores HTTP, de JavaScript o de
tarjeta, sin escrituras y sin desbordamiento. Once lecturas directas comprobaron
publicación y filtros. El costo/pendientes de demanda y Por atender coinciden con
los lectores existentes de la misma publicación.

La comprobación PostgreSQL detectó y corrigió la repetición de parámetros en
expresiones JSON de SELECT DISTINCT/ORDER BY y un subplan de demanda que alcanzaba
el límite de 15 segundos. Se reutilizan las expresiones y se leen solo los IDs
pendientes preparados una vez; la lectura de demanda medida quedó en 331,5 ms.
Este tiempo es una muestra local, no una garantía para cualquier volumen.

La comprobación real utiliza exclusivamente GET sobre esta copia 8002/5434,
`allin_analisis`. No se escriben operaciones, fuentes, Excel ni otra instalación.
No se crean commits, ramas, etiquetas ni remotos.

## Alcance pendiente del catálogo conceptual

No se han incorporado todas las visualizaciones del documento externo: Pareto,
histogramas, mapas de calor, engrase, cumplimiento y demanda histórica adicional
requieren definir o verificar lectores específicos. El catálogo habilita las 24
tarjetas descritas, sin presentarlas como la totalidad de esas posibilidades.

Ver [DEC-084](../decisions/084-dashboard-catalog-and-filter-scopes.md).
