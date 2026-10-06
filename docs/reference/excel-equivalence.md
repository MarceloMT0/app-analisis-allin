# Equivalencia con Excel

## Principio

La web no se considera equivalente porque se vea parecida o porque coincida un total. Debe reconciliar resultados contractuales con las mismas fuentes y filtros.

## Linea base por perfil

Registrar:

- Archivo y SHA-256.
- Fecha de generacion.
- Conjunto de fuentes utilizado.
- Version o SHA-256 del generador legacy.
- Hojas y tablas comparadas.
- Filtros seleccionados.
- Diferencias permitidas.

## Comparaciones

- KPI y conteos.
- Identificadores y filas normalizadas.
- Valores numericos sin formato.
- Fechas normalizadas.
- Historicos y frecuencias.
- Costos y moneda.
- Estados, alertas, causa raiz y severidad.
- Series de graficos y tablas que las respaldan.
- Resultados de filtros representativos.

## Casos minimos transversales

- Anulacion conciliada.
- Cantidad neta positiva y cantidad inferior al minimo.
- Evento multicodigo `.N`, `.R` y mixto.
- Codigo activo, inactivo incluido en plan y ambiguo en maestro.
- Falta de precio y costo incompleto.
- Unidad ausente o normalizada.
- Ultimo MP confirmado, ausente e invalido.
- Engrase incluido en MP, probable por ERP y salida por revisar.
- Trabajo repetido sin duplicar importaciones o resultados.

## Paridad visual

La web hereda jerarquia e identidad, no coordenadas de Excel. Verificar:

- Lectura de cinco segundos: titulo, filtros, KPI y siguiente accion.
- Grupos de columnas con limites inequivocos.
- Tablas y graficos basados en el mismo resultado.
- Estados comprensibles sin depender solo del color.
- Sin superposiciones ni texto cortado.
- Navegacion por teclado y foco visible.

## Aprobacion

Cada diferencia debe clasificarse como:

- Error web.
- Error legacy descubierto.
- Diferencia de presentacion permitida.
- Cambio funcional aprobado.

No corregir silenciosamente un error legacy durante la migracion. Documentar, probar y aprobar la nueva regla antes de cambiar la referencia.

## Primera linea base verificada: estado preventivo por padron

El 3 de septiembre de 2026 se comparo el ultimo calculo publicado por appAllin con la hoja tecnica `Preventivo` del libro publicado `Seguimiento Preventivos.xlsm`. El libro se abrio exclusivamente en modo lectura.

- Lote de fuentes: `20260903-120445`.
- SHA-256 del XLSM comparado: `D82F65428350105321DF9D9AEF647CCB42EED9B9D54C78F8F7F6698DE02D03FE`.
- Fecha de modificacion del XLSM: 3 de septiembre de 2026, 10:51:15.
- SHA-256 del generador legacy fotografiado: `CD8990DD0738D4A867B656932EDA67F7B8CB96B35CCC8A033B976282242C4302`.
- Reglas web: `preventive-status-v1`.
- Cobertura: 309 padrones en Excel y 309 en appAllin; ningun padron faltante o adicional.
- Resultado: cero diferencias en 14 campos contractuales.
- Campos comparados: familia, kilometraje total, siguiente MP, intervalo, kilometros restantes, ultimo MP, fecha del ultimo MP, estado base, kilometraje y fecha de anclaje, fuente del anclaje, kilometraje objetivo, fecha de cruce y alerta tecnica.

Esta evidencia valida el calculo base de la hoja `Preventivo`; no declara todavia equivalencia del tablero completo `Resumen Preventivos`, cumplimiento, engrase, detalle de componentes ni presentacion visual.

Desde DEC-043, `preventive-status-v2` cambia intencionalmente la programacion de MP
extraordinarios: usa el kilometraje acumulado aunque no coincida con el siguiente MP ordinario.
La linea base v1 anterior se conserva como evidencia historica; v2 requiere una comparacion
nueva que clasifique esta diferencia como cambio funcional aprobado.

La comprobacion es repetible con:

```powershell
uv run python scripts/check_preventive_parity.py "C:\ruta\al\Seguimiento Preventivos.xlsm"
```

## Paquete del proximo MP

El comparador `scripts/check_next_mp_parity.py` reconcilia los repuestos previstos con el generador Excel usando las mismas fuentes importadas y el mismo MP. Primera validacion: 309 padrones, 4415 filas, siete campos y cero diferencias. Las inspecciones adicionales se exponen por separado desde el plan; no se declara paridad de cumplimiento. Detalles, limites y version en `../modules/preventivos/next-maintenance.md`.

## Recorrido por componente al corte

`uv run python scripts/check_component_progress_parity.py` consulta PostgreSQL en modo lectura y compara los movimientos netos, eventos, frecuencias e indice historico extraidos con el generador congelado, con las mismas entradas hasta el corte. Ademas verifica el porcentaje al corte y, si ya existen, los nuevos paquetes publicados. No copia datos ni abre/escribe XLSM; solo imprime conteos y huella del generador.

La primera comprobacion del lote `20260903-144348` al corte 2026-09-04 reconcilio 360602 movimientos netos y 73796 eventos de componentes sin diferencias. De 4415 filas previstas, 2288 tienen porcentaje calculable (418 superan el plan) y 2127 carecen de alguna referencia valida. Son conteos del corte, no nuevas reglas ni valores de configuracion.

No se declara igualdad con la recomendacion proyectada al siguiente MP de Excel: el usuario solicito avance al corte. Se prueban explicitamente porcentajes >100, ausencia de frecuencia/evento, cantidades minimas, anulaciones y datos ambiguos. La politica conservadora para eventos nuevos no utilizables esta documentada en `../modules/preventivos/next-maintenance.md`.

## Vida historica en Analisis (DEC-057)

El primer corte `historical-life-v1` reutiliza eventos ERP y la mediana de intervalos completos por condicion,
con un minimo de cuatro muestras y sin recortes contra la frecuencia o IQR. Agrega scopes
por codigo inicial, percentiles y evidencia paginada; esos scopes no existian como resultados
equivalentes en el panel legacy. Mantiene hasta tres decimales en km; el legacy redondea la
mediana a km enteros. No convierte el historico en frecuencia vigente de Ficha o Preventivos.

Diferencias intencionales del nuevo contrato de consulta:

- Ambos kilometrajes deben ser finitos y positivos; un extremo cero no se convierte en vida.
- Eventos el mismo dia se conservan como excluidos, aunque haya avance de km.
- Politicas `liquid` e `installed_units` excluyen vida individual por consumo o falta de posicion.
- Global incluye eventos mixtos validos, identificados por separado; los scopes de codigo
  solo reciben intervalos con codigo inicial unico. No se duplican intervalos entre codigos.
- Estadisticas familiares y de flota se consultan explicitamente, sin respaldo silencioso
  de otra familia cuando una muestra es insuficiente.

Estas diferencias estan cubiertas por pruebas del nucleo y API. El contrato no acredita
paridad completa con `Cache AC Desempeno`, sus recomendaciones historicas ni la Ficha XLSM.

`tests/core/test_historical_life.py` compara intervalos, medianas y conteos Nuevo/Reparado
con el generador congelado en un caso compatible. La comprobacion usa eventos sinteticos,
no declara equivalencia completa de un lote privado ni escribe archivos legacy.

## Condicion ERP compartida (DEC-058)

La solicitud del usuario sustituye la clasificacion conservadora de sufijos del primer corte.
`.R/.U` es Reparado y cualquier otro codigo presente se asume Nuevo. Si un evento contiene
al menos un reparado, su condicion historica es Reparado; no conserva General/Mixto. Por
ejemplo, `3502.0005.N | 3502.0005.R` pasa de General a Reparado y `WEICHAI8` de No resuelta a Nuevo.
Codigo realmente ausente sigue siendo un problema de datos. La advertencia operativa de
varios codigos permanece y la vida no se duplica por cada pieza.

El nucleo comparte `erp-condition-v2`; cambian publicaciones a `historical-life-v2`,
`analysis-general-v2`, `analysis-component-v2`, `repeated-outputs-v4`, `component-progress-v3`
y `vehicle-sheet-v3`. La regla puede habilitar vida y recorrido de un codigo sin sufijo, y
agrega los antiguos mixtos a estadisticas Reparado. No cambia frecuencias ni deteccion por
umbral de Salidas Repetidas; los resultados anteriores no se reescriben.

El comparador `check_component_progress_parity.py` exige igualdad con el generador congelado
en los campos restantes y cuenta por separado las diferencias de condicion aprobadas.
La igualdad literal de eventos del corte anterior deja de acreditar paridad de esta nueva
regla. Las pruebas cubren sufijos, precedencia Reparado, ausencia real de codigo y publicacion
de intervalos a partir del constructor comun, ademas del caso compatible Nuevo/Reparado.

## Intervalos de liquidos (DEC-059)

`historical-life-v3` sustituye la exclusion total de liquidos del primer corte. Por politica
explicita Componente Controlado + familia, usa eventos netos directos sin minimo de cantidad
de cambio, incluyendo rellenos pequenos. Solamente excluye kilometraje faltante/invalido o
sin avance positivo; no salta limites defectuosos. Salidas del mismo dia con avance cuentan.
Los conjuntos installed_units mantienen la exclusion anterior. El worker publica
`metric_kind` por alcance para presentar intervalo entre salidas cuando incluye liquidos.
Es una estadistica de movimientos, no vida fisica ni consumo por km; no altera el plan,
los eventos operativos, los Excel ni publicaciones anteriores. Las pruebas verifican
rellenos inferiores al minimo, conciliacion de anulaciones, mediana y scopes exactos,
kilometraje defectuoso, etiquetas de interfaz y compatibilidad de contratos anteriores.
Esta diferencia aprobada no acredita paridad nueva con la Ficha XLSM.

## Cantidad de liquido por recorrido (DEC-060)

`historical-life-v4` agrega una estadistica de salidas que no se declara equivalente al
consumo fisico ni a la Ficha XLSM. Usa cantidades netas iniciales y recorridos de intervalos
validos y cerrados, por unidad original, sin conversiones ni promedio de tasas. La
conciliacion de esta estadistica separa unidades y deja cantidades inciertas fuera de la
tasa cuando una anulacion no identifica unidad. Las pruebas cubren cociente de totales,
atribucion inicial, rellenos pequenos, distintas unidades, cancelacion parcial por unidad,
maestro repetido, cantidades/unidades incompletas, ultimo evento abierto y minimo de muestras.
La mediana de intervalos y las frecuencias se conservan; no se escriben Excel ni snapshots previos.

DEC-061 normaliza este indicador por cada 15.000 km en `historical-life-v5`, calculando
desde los totales originales de cantidad y recorrido. Mantiene muestras y reglas de
DEC-060; los resultados anteriores conservan su base original de 1.000 km.

## Primer corte de Ficha (DEC-034)

`vehicle-sheet-v1` reutiliza la evidencia ya reconciliada de `component-progress-v2`, pero
no declara equivalencia completa con el perfil `Ficha` del XLSM. La comparacion inicial
debe limitarse a identidad, lectura al corte, inclusion por plan/movimiento, frecuencia y
ultimo registro. La vida historica alternativa, overhaul, cumplimiento, engrase y
verificacion fisica quedan explicitamente fuera hasta extraer sus contratos y comparadores.

Una salida ERP no se presenta como confirmacion fisica de instalacion y un componente del
catalogo global sin plan ni movimiento del padron no se incorpora artificialmente a la
Ficha. Ver `../modules/ficha.md`.

DEC-045 agrega en `vehicle-sheet-v2` controles independientes configurados expresamente para
componentes fuera del plan. Es una funcion nueva de la web, no paridad literal con Excel. La
comparacion debe verificar por separado frecuencia base, excepciones por codigo/familia,
compatibilidad y el estado Revisar ante evidencia incompatible. Sin una politica activa, los
resultados historicos de seleccion y progreso se conservan.

DEC-046 usa `Frecuencia Km` del Maestro solo como semilla trazable para componentes fuera del
plan. No declara paridad con Excel ni corrige el Maestro. La comparacion debe demostrar que cada
codigo de una politica sembrada conserva exactamente su frecuencia fuente, ya sea mediante la
base o una excepcion por codigo, y que casos incompletos o contradictorios no se cargan.

### Comparacion de componentes criticos (DEC-037)

La seleccion multiple es una funcion nueva de consulta en la web. El Excel fotografiado
ordena los Vencidos de un componente individual por `KM_RESTANTE`; no ofrece el mismo
ranking combinado. La app conserva cada porcentaje, frecuencia, km restante y estado del
`vehicle-sheet-v1` y agrega un orden explicable entre varios componentes. Las pruebas del
nucleo cubren cantidad de vencidos, exceso porcentual, exceso en km, componentes ausentes
y situaciones Proximo/Revisar. No se declara aun paridad con la vida historica alternativa
de Ficha legacy ni se usa esa vida como frecuencia del ranking web.

Validacion del 7 de septiembre de 2026: 109 pruebas Python y 21 pruebas de navegador
satisfactorias, compilacion TypeScript/Vite, Ruff, Prettier y Alembic sin cambios de
esquema. El smoke de Ficha consulto dos componentes publicados, abrio el desglose y reviso
escritorio/movil bloqueando cualquier metodo distinto de GET/HEAD. No se crearon
operaciones ni recalculos.

Validacion del 8 de septiembre de 2026 para DEC-045: 120 pruebas Python y 24 pruebas de
navegador satisfactorias, compilacion TypeScript/Vite, Ruff, Prettier y Alembic sin diferencias
pendientes. Las pruebas cubren frecuencia base, excepcion exacta codigo-familia, rechazo de
compatibilidad incompleta, estado incompatible, inclusion Sin registro y guardado agrupado.

## Filtros multiples (DEC-026)

`uv run python scripts/check_panel_filters.py` compara por GET las nuevas selecciones con la union de los antiguos filtros exactos, antes de paginar, y con los MP publicados. No recalcula ni escribe datos. `Corresponde MP` pertenece a Vencido por confirmacion expresa del usuario; la etiqueta calculada no cambia.

Validacion del 4 de septiembre de 2026: 14 comparaciones sin diferencias sobre 309 vehiculos, calculo `56848a04-df2a-4e07-8acf-be1ef8526612`. Antes y despues del despliegue, los elementos completos de `/panel` sin filtros conservaron el SHA-256 `807bce96989b2ea4a8bd8d4af9a1e14079b290a393b9ff268040dff860cdf62e`, el mismo calculo y las 77 alertas. Por tanto no se alteraron los resultados previamente reconciliados contra Excel.

## Analisis General (DEC-047)

`analysis-general-v1` extrae el mismo hecho clasificado que `Ana Salidas Clasificadas`: limita el
corte, concilia anulaciones, relaciona Flota y aplica el Maestro efectivo. La paridad debe comparar
cantidad de filas, cantidad neta, costo referencial, padrones, ultima fecha, evolucion mensual y
rankings usando exactamente los mismos filtros. Los codigos sin clasificar se verifican por
separado y no entran en los KPI. Este primer corte no declara equivalencia de Analisis Componentes
ni Salidas Repetidas.

Validacion del 8 de septiembre de 2026: 128 pruebas Python y 26 pruebas de navegador
satisfactorias, junto con Ruff, compilacion web, Prettier y `alembic check`. El smoke real de solo
lectura verifico escritorio y movil sobre 115935 salidas clasificadas, 309 padrones y el periodo
2020-01-01 a 2026-09-02. No se modificaron los archivos Excel ni los datos importados; el worker
publico un resultado derivado nuevo.

85 pruebas Python y 12 de navegador satisfactorias; incluyen OR dentro de cada filtro, AND entre ambos, busqueda/familia, vacios, duplicados, valores invalidos, compatibilidad, opciones globales, paginacion, teclado y movil. `node scripts/smoke-filters.mjs` desde `apps/web` valida la pantalla real bloqueando escrituras. Ruff, TypeScript/Vite, Prettier y Alembic check satisfactorios; no hay cambios de esquema, fuentes o registros operativos.

## Orden del panel (DEC-027)

El orden de **Prioridad de atencion** toma como referencia la prioridad funcional de `PreventivoStatePriority` y `SortPreventivoArray` del VBA fotografiado: primero estado operativo, despues km restantes y finalmente padron. La web conserva sus seis categorias confirmadas y agrega Revisar de forma explicita antes de los casos sin datos. `Corresponde MP` sigue perteneciendo a Vencido.

Validacion integrada del 4 de septiembre de 2026: 86 pruebas Python y 13 de navegador satisfactorias. `scripts/check_panel_filters.py` completo 17 comparaciones de filtros y orden sobre los 309 vehiculos publicados, sin diferencias, para el calculo `56848a04-df2a-4e07-8acf-be1ef8526612`. El smoke real comprobo el selector, su reinicio, teclado y anchos de escritorio/movil bloqueando toda escritura. No hubo cambio de esquema, calculo, fuentes ni registros operativos.

## Ejecucion registrada en la app (DEC-028)

La seleccion de filas del plan conserva paridad con `maintenance-package-v1`; no se reinterpreta el paquete en React. La lista realizada/no realizada es una operacion nueva de la web y, por tanto, una diferencia funcional aprobada respecto del XLSM. `component-progress-v2` mantiene las reglas ERP de v1 y agrega como fuente prioritaria un cambio explicitamente realizado dentro de un MP confirmado. Las pruebas cubren lista exacta, excepcion obligatoria, borrador/anulacion, precedencia temporal y ausencia de kilometraje posterior. No se escribe de regreso a Excel.

DEC-029 elimina el kilometraje manual de los nuevos registros. Un MP de la app sin kilometraje solo obtiene ancla cuando la fuente importada contiene una lectura del mismo padron y fecha; antes queda en revision y tampoco reinicia el recorrido de sus repuestos. Esta espera y la agrupacion visual actividad-repuestos son funciones nuevas de la web, no cambios en Excel. Las filas del plan siguen siendo la unidad validada y auditada.

## Correcciones de componentes (DEC-030)

Las clasificaciones, equivalencias y frecuencias editadas son una diferencia funcional
aprobada para la web, no una correccion silenciosa del legacy. Sin operaciones activas,
las pruebas existentes de paquete y `component-progress-v2` deben conservar sus resultados.
Con una correccion activa se compara el antes/despues, se identifica la operacion que causa
la diferencia y se verifica que deshacerla restaure el comportamiento importado.

Validacion de DEC-029 del 4 de septiembre de 2026: 93 pruebas Python, 13 pruebas de navegador, Ruff, compilacion web, Prettier y `alembic check` satisfactorios. El smoke real de solo lectura uso el padron 2001, familia `AG MA17 FPT N60`, MP3: 23 filas conservadas como 13 trabajos independientes y 10 repuestos en 7 actividades; fecha de ayer, Confirmado predeterminado, ausencia del campo de kilometraje y cero escrituras.

Validacion del 4 de septiembre de 2026: 90 pruebas Python y 13 pruebas de navegador. El nuevo calculo `9f3ccc00-9f03-4650-9a4d-5cb01b9f3b97` conservo cero diferencias en los campos del estado de los 309 vehiculos y las mismas 77 alertas respecto de `56848a04-df2a-4e07-8acf-be1ef8526612`. El paquete mantuvo 4415 cambios y 3872 trabajos, sin diferencias frente al generador congelado; los 360602 movimientos ERP, 73796 eventos y 2288 porcentajes calculables tambien conservaron paridad. No existian listas operativas previas que alteraran este corte.
