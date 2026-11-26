# DEC-084: catálogo del panel y filtros por alcance

Fecha: 2026-11-11. Estado: implementada.

La primera ampliación del Panel de análisis incorporó 24 tarjetas en nueve categorías.
El catálogo permite buscar con `*`, añadir, quitar, arrastrar y redimensionar con la
misma geometría y distribución local de DEC-082. La distribución inicial sigue
teniendo seis tarjetas; las preferencias `allin.analysis.layout.v1` siguen válidas.
Dentro de cada categoría se distinguen Indicadores, Gráficos de barras y Gráficos
de columnas y líneas mediante subtítulos compactos y conteos. Solo se muestran
los tipos presentes. La búsqueda también encuentra el tipo visual; no modifica
la selección de tarjetas ni su geometría.

La publicación fija, familia y padrón constituyen el contexto global. Dentro de
una categoría las selecciones son OR; entre familia y padrón son AND. Una selección
sin coincidencias conserva su alcance y muestra vacío, sin ampliar la consulta.

El período global se aplica a salidas/costos, casos que intersectan el período e
intervalos históricos finalizados en él. Los estados de piezas, composición y MP
son al corte. La demanda utiliza 30/60/90 días desde su corte publicado e incluye
necesidades vencidas. Cada tarjeta identifica ese alcance temporal.

Componente/sistema exactos, condición, estados de MP/pieza, tipo/severidad de caso,
unidad, origen de selección y horizonte son filtros locales según las capacidades
del lector. No se ofrece un componente en composición de flota o estado de MP:
su significado allí sería ambiguo. La aplicación compartida de componente requiere
mostrar la lista de tarjetas visibles compatibles y una acción explícita.

`cardFilters` en URL guarda el mapa validado por identidad de tarjeta. No guarda
datos operativos. Limpiar globales conserva filtros locales; hay restablecimiento
por tarjeta y eliminación conjunta de locales. Métrica y tipo de gráfico son
opciones de presentación separadas. Los enlaces antiguos `componentScope` se
resuelven en las tarjetas históricas compatibles con el filtro de componente.
Los filtros explícitos de una tarjeta prevalecen. Restablecer una tarjeta
conserva el alcance heredado de las demás. Los enlaces de profundización
conservan condición, sistema exacto (incluido vacío), flota, publicación y
regreso seguro.

Los lectores agregan resultados derivados/preparados en servidor, resuelven
`product_run_id` y no recalculan reglas de negocio. La demanda cuenta necesidades,
sin sumar cantidades de unidades distintas; sus pendientes son los publicados por
el worker. Publicaciones sin necesidades trazables/preparadas muestran error
accionable, sin reinterpretar resultados antiguos. Las consultas idénticas se
comparten y se cancelan al perder su último consumidor.

El documento externo de clasificación funciona como catálogo de posibilidades,
no como certificación de que todos sus indicadores existen en la web.

Ampliación posterior autorizada: 390 opciones en 16 categorías, con tipos visuales
plegables y búsqueda por nombre/categoría/tipo. 331 disponen de lectores y 59
identifican explícitamente productos no migrados; su lector responde indisponibilidad
con motivo, nunca cero. El checklist congelado es distinto de la verificación física,
y recurrencia ERP es distinta de vida histórica reconocida. Los cruces conservan
alcances y no implican causalidad. El resumen ejecutivo es una distribución de
las tarjetas existentes. Ver [matriz contractual](../reviews/dashboard-complete-catalog-2026-11-11.md).
Sin cambios de esquema, worker, reglas operativas o escrituras.

Actualización 2026-11-12: [DEC-085](085-historical-additional-demand.md) incorpora
el producto de demanda histórica y sus 24 tarjetas, conservando esta clasificación
y filtros. El estado actual es 355 opciones con lectores y 35 dependientes de
otros productos. Esta entrega sí añade una fase del worker, sin cambio de esquema.
