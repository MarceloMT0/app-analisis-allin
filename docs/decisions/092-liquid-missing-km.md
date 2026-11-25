# DEC-092 — Días sin kilometraje en Consumo de líquidos

Por decisión del usuario, para las comparaciones de Consumo de líquidos cada día
sin registro aporta 0 km. El criterio se aplica a cada padrón, a sus pares de
familia y flota, a los cortes mensuales y al cálculo de alertas de consumo. Un
hueco de calendario deja de impedir la comparación si el recorrido registrado
alcanza los 15.000 km. Las lecturas inválidas y el recorrido insuficiente siguen
dejando la ventana Por revisar. Los límites de cobertura y la inclusión de
salidas por fecha de cierre siguen las reglas de la ventana vigente.

La equivalencia entre omitir un día y sumarle 0 km permite usar hechos diarios
dispersos, conservar las filas importadas y reutilizar publicaciones preparadas.
Esa regla se publicó inicialmente como `liquid-last-15000-km-mean-v2`. Las
publicaciones nuevas de Alertas registran la versión de ventana vigente.
La ausencia del dato original queda disponible para consultas de Kilometraje.

## Padrones sin salidas del líquido

Consumo evalúa a todos los padrones de las familias cubiertas por el control
vigente para el líquido. Una ventana válida sin salidas netas atribuibles suma
0 GLN y puede contar en el promedio. Se incluyen rellenos por debajo del mínimo
de cambio. Las clasificaciones ambiguas conservan su incidencia y las salidas
totalmente anuladas se descuentan en la conciliación.

El alcance depende de la flota, el catálogo y el control de líquidos. Esto evita
que un plan o el seguimiento en la ficha cambien quién figura como comparable.
Los ceros se derivan al leer la ventana sin crear movimientos. Se conservan
los 15.000 km, la cobertura y la conversión de unidades.

## Muestra familiar

A petición del usuario, la referencia familiar está disponible a partir de
4 padrones comparables en la familia para ese líquido y corte. Cada promedio
excluye el padrón visible. Cuando ese padrón es comparable, la referencia
requiere tres pares. Cuando está Por revisar, requiere cuatro pares.
La flota aplica su mínimo configurado. Consumo y Alertas comparten el evaluador
`liquid-last-15000-km-mean-v3` y reutilizan los hechos diarios preparados.
