# Consumo de líquidos de Flota

Se implementa `/app/flota/consumo-liquidos` con el estilo de las vistas anteriores:
paneles e iconos Allin, filtros compactos, indicadores y tarjetas horizontales por
bus. La ruta clásica de Ficha conserva su distribución y ambos accesos reutilizan
el lector, el histórico y la evidencia existentes.

## Alcance y comportamiento

- Líquido exacto, fecha de corte, familias múltiples y búsqueda de padrón/familia
  con `*`. Los filtros se aplican antes del conteo y página; las referencias y
  posiciones conservan el alcance global.
- Ranking y Por revisar separados. Galones de la ventana, promedios de otros buses,
  diferencias y muestra visibles; los motivos y ausencia de tasa se conservan en
  ventanas incompletas. No se muestra una publicación sin cálculo como consumo cero.
- Publicación fija en URL; nueva publicación solo por Actualizar datos. Página,
  bus, meses, ventana de evidencia y página de salidas persisten al recargar.
  Cambiar meses o evidencia conserva la página principal. Filtros reinician detalle
  y página; cerrar limpia únicamente las selecciones del detalle.
- Toda la tarjeta abre el detalle. Histórico y salidas se cargan bajo demanda.
  Clic en un mes abre su ventana propia, no una suma mensual. Se conserva el
  gráfico y la tabla alternativa. Las descripciones ERP destacan sobre el código;
  cantidades/unidades originales permanecen consultables en su título.
- Cierre exterior/Escape y foco de regreso a la tarjeta incluso tras recargar.
  Se agrega un destino de foco opcional al Modal compartido; su valor predeterminado
  conserva el comportamiento anterior.
- Indicador global `(i)` respetuoso de `liquidCalculation`; criterios extensos
  plegables. En móvil, búsqueda visible, filtros desplegables y tarjetas adaptadas.

## Lectores y reglas

Opciones admite `calculation_id` opcional; valida estado/tipo y mantiene
`available=false` si faltan hechos. Ranking admite `query` de hasta 100 caracteres,
reutilizando `allin_core.text_search`; filtra después de obtener las ventanas y
referencias publicadas y antes de conteos/paginación. Los lectores siguen el origen
inmutable de `liquid_consumption`. No se añaden lecturas de fuentes ERP importadas.

Se conservan galones US, 15.000 km, promedios de otros buses, ceros válidos, mínimos
de muestra, ventanas incompletas y la separación respecto de Histórico por intervalos.
No cambia núcleo, esquema, fuentes, frecuencias, alertas o datos operativos; no se
aplican migraciones, importaciones ni recálculos. Sin oficina, otra instalación o
remotos modificados. Trabajo y reinicio limitados a 8002/5434 y `allin_analisis`.

## Verificación

- 35 pruebas Python de núcleo, rendimiento y API aprobadas. Incluyen búsqueda antes
  de conteos/página, conservación de referencias, publicación fija y pines inválidos,
  además de las pruebas existentes de conversión, ventanas, reutilización y caché.
- 48 pruebas web aprobadas de Ficha, Estado de piezas, críticos, Histórico clásico,
  líquidos clásico, indicador global y equivalencia con casos compartidos de búsqueda.
- Build, formato, Ruff, Alembic y revisión de diferencias aprobados. Sin cambios
  de esquema y sin datos privados nuevos para Git.
- Navegador real: publicación consultada con 260 buses comparables y 48 por revisar;
  tarjetas, segunda página, recarga de página/bus/meses, histórico y salidas diferidos,
  descripciones, selección mensual, búsqueda `*`, revisión, cierre y foco. Anchos de
  1440, 1024, 390 y 320 px sin desbordamiento, errores JavaScript ni escrituras.
- Navegador con respuestas controladas: cero válido, ambas paginaciones y recarga,
  ventana propia de cada mes, publicación fija/actualización manual con fecha
  personalizada, errores y reintento de opciones/ranking/histórico/evidencia,
  referencias insuficientes, búsqueda de familia en móvil y producto pendiente.

Evidencia privada excluida de Git: `data/local/fleet-liquids-20261105/`, incluida la
captura anterior, capturas finales, registros y comprobaciones. No acredita nuevas
reglas del XLSM, actualización de oficina ni pruebas de uso con personas nuevas.
El cierre transversal de la etapa 5 y las demás etapas abiertas siguen pendientes.

## Consulta de puntos del gráfico

Se conserva el SVG y se extrae a `LiquidConsumptionChart.tsx`, sin agregar paquetes.
Cada mes tiene una zona amplia de interacción y una ficha compartida con valores
del bus/familia/flota, corte, unidad, ventana y motivos de datos no comparables.
La selección resalta puntos y guía; soporta cursor, toque, flechas/Home/End y un
solo acceso de Tab. Escape cierra la ficha antes que el diálogo. En móvil la ficha
se sitúa bajo el gráfico; 12 meses disponen de desplazamiento horizontal interno.

Investigación: [MDN sobre SVG title](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/title)
describe el nombre breve nativo del gráfico. Para consulta consistente se sigue la
guía de [W3C APG para tooltips](https://www.w3.org/WAI/ARIA/apg/patterns/tooltip/) y
[WCAG sobre contenido al pasar el cursor o enfocar](https://www.w3.org/WAI/WCAG22/Understanding/content-on-hover-or-focus.html):
información vinculada por `aria-describedby`, legible con el cursor y descartable.
Esto documenta criterios aplicados, no una certificación de accesibilidad completa.

Verificación con datos reales: coincidencia de los tres valores con la respuesta,
cursor/ficha legible, flechas/Home/End, Escape por nivel, cierre exterior, 12 meses
y ajustes de 390/320 px. Comprobación adicional con contexto táctil real de Chromium:
toque de un mes, lectura de la ficha y cierre al tocar fuera. Respuestas controladas:
ceros, referencias ausentes, motivos, corte parcial, huecos sin líneas, asociación
ARIA, Tab, historial vacío y ninguna consulta adicional al recorrer puntos.
Sin cambios de API, núcleo, datos, esquema o dependencias. Evidencias privadas en
`data/local/liquid-chart-20261105/`, con capturas y registros de comprobación.
