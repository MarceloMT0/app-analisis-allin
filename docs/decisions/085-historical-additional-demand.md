# DEC-085: demanda histórica adicional y respaldo publicado

Fecha: 2026-11-12. Estado: implementada; umbrales iniciales revisables.

La demanda histórica estima el consumo total de un componente. Por padrón,
componente/sistema exactos, unidad y horizonte, solo añade lo que no cubre el MP:
`adicional = max(0, histórico esperado - cantidad preventiva)`. El MP conocido
se conserva aunque el respaldo sea insuficiente. Lo desconocido no se presenta
como cero. Diez unidades esperadas y cuatro preventivas generan seis adicionales.

Se reutilizan las salidas netas de Análisis después de su conciliación de
anulaciones: las anuladas no vuelven a contarse. Un evento es padrón + componente
+ sistema + fecha + OT. Se conservan cantidades y filas netas constituyentes.
OT ausente, clasificación ambigua, cantidad no utilizable o unidades incompatibles
en el evento quedan excluidas con motivo. Un sistema vacío es exacto.

El respaldo es por familia y componente/sistema/unidad, no por similitud de texto.
Usa doce meses calendario hasta el corte (primer día del mes once meses antes),
o veinticuatro cuando no alcanza cinco eventos en tres buses. Se publica la ventana
real. La suficiencia es una política operativa inicial, no confianza estadística.
Sin respaldo no se sustituye la tasa familiar por una tasa de flota.

La exposición incluye todos los buses de la familia asociados a ese componente/sistema
en la ficha publicada, o cuya aplicabilidad se confirma mediante reglas técnicas
congeladas, incluso los buses sin eventos. Esa asociación identifica qué componente
se controla; no confirma compatibilidad de ningún código. El producto nuevo sigue
exigiendo el evaluador estricto aunque la tasa histórica pueda estimarse sin él.
Se suman días con km válidos dentro de la misma ventana que sus eventos. La primera
lectura es base acumulada; no es recorrido diario. Días ausentes, negativos o no
finitos no son cero; se conservan las porciones válidas y se excluyen los eventos
de días sin lectura válida. No se restan acumulados para reconstruir huecos.
Los perfiles y reglas al corte no reconstruyen cambios técnicos históricos.

La tasa es unidades válidas / km válidos. La mediana por evento es informativa;
no sustituye esa razón. El recorrido futuro usa el contrato de promedio diario
de Proyección: 90 días, al menos 60 continuos, lectura reciente y promedio positivo.
No se inventa recorrido para buses sin estimación o no operativos.

Tanto nuevos como reparados contribuyen al consumo observado. Toda cantidad futura
se prepara con producto nuevo `.N`, activo y confirmado compatible con el destino:
primero última salida elegible del padrón, después de la flota (DEC-081). No se
transforma `.R` en `.N`, no se usa el código del plan como respaldo ni se aplica
una proporción histórica de nuevos. Diez necesidades generan diez nuevas aunque
el historial sea 60 nuevos y 40 reparados.

Se reutilizan conversiones verificables de Proyección: alias de conteo y litros /
galón estadounidense (3.785411784 L). Envases no se convierten por descripción.
La selección no retrocede a otro producto para ocultar una unidad no convertible.
Se conserva precisión decimal hasta agrupar código/unidad. Solo entonces se
redondean piezas hacia arriba para «Preparar»; líquidos conservan decimales.
No se mezclan unidades ni se descuenta stock. El costo conocido puede ser parcial;
no equivale a gasto contable ni a una orden de compra.

El worker publica el producto independiente `historical_demand` v1, preparado
atómicamente en las tablas JSON existentes, sin migración. La firma incluye el
historial conciliado, lecturas, catálogo/actividad, compatibilidad, perfiles,
precios, cantidades preventivas y versión de reglas. Se conserva reutilización
por `product_run_id`. Lectores HTTP no ejecutan estas reglas ni leen ERP crudo.

Las 24 tarjetas conservan IDs, categorías, tipos y geometría de DEC-084. Familia y
padrón son globales; componente/sistema, unidad, origen del producto y horizonte
son locales. El respaldo automático 12/24 meses se identifica explícitamente y no
se sustituye por el período histórico global. La comparación inicial utiliza
30/60/90 días, manteniendo el horizonte preventivo publicado; no ofrece 180 días
sin cobertura de MP equivalente. Tasas/medianas únicas requieren una cohorte exacta;
no se suman tasas ni unidades de componentes diferentes.

La publicación queda fijada. Una antigua sin este producto explica su ausencia,
sin usar datos actuales ni adoptar una nueva silenciosamente. «Ver eventos de
respaldo» consulta las filas netas de la ventana efectiva de la familia/componente,
no solo las salidas del padrón destinatario. Evidencia de salida no confirma
instalación ni reinicia recorridos.
