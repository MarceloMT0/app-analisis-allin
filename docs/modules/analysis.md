# Analisis

La navegacion local muestra **Resumen de salidas**, **Salidas por componente**,
**Vida historica** y **Salidas repetidas**. General y Por componente se conservan como nombres de los contratos.
Ver [rutas y regreso con filtros](../reference/navigation.md).

## Primer corte: Analisis General

Objetivo operativo: entender cuantas salidas clasificadas existen, como evolucionan y en que
componentes, sistemas, familias o padrones se concentra su impacto.

El worker construye `derived_analysis_movements` junto con el calculo publicado. Cada fila conserva
lote, calculo, fecha, OT, padron, familia, codigo, descripcion ERP, cantidad neta, componente,
sistema, frecuencia de referencia, precio, costo estimado y kilometraje disponible. Las fuentes
importadas no se modifican.

La API `GET /analisis/general` acepta:

- `date_from` y `date_to`;
- `family`, `system`, `component` y `padron`;
- `ranking_dimension`: `component`, `system`, `family` o `padron`;
- `ranking_metric`: `outputs`, `quantity` o `cost`.

La respuesta incluye KPI, evolucion mensual, diez primeros grupos, opciones globales de filtro,
lote, calculo y fecha de publicacion. El frontend no vuelve a conciliar anulaciones ni clasificar
codigos.

## Limites

- Solo entran salidas netas con clasificacion efectiva.
- La suma de cantidad puede mezclar unidades y se rotula como informativa.
- El costo es `cantidad x precio referencial`, en PEN; no es costo contable. Se informa cuantas
  salidas no tienen precio.
- Familia, sistema, componente y padron permiten seleccion multiple con casillas.
- No existe escritura operativa en Analisis General y no se modifica Excel.

## Analisis por componente

`analysis-component-v2` reutiliza `derived_analysis_movements` del mismo calculo publicado. La
identidad es `Componente Controlado + Sistema`, para no mezclar componentes homonimos. La API
`GET /analisis/componentes` devuelve primero las identidades disponibles y, al seleccionar una,
permite filtrar por fechas, familia, padron, condicion y unidad.

La respuesta incluye salidas, padrones, familias, codigos ERP, costo referencial, ultima fecha,
evolucion mensual, ranking por padron/familia/codigo y las 40 salidas mas recientes con fecha,
kilometraje, OT, codigo, descripcion ERP, cantidad y unidad. Las cantidades se agrupan por unidad;
no se publica un total unico que mezcle galones, unidades o kits. Es una consulta de solo lectura:
no modifica clasificaciones, frecuencias ni Excel.

Familia, padron, condicion y unidad permiten varias opciones. La identidad del componente
controlado y su sistema sigue siendo unica para conservar el significado de esta ficha.
Salidas Repetidas permite varias familias, componentes, padrones, resultados y prioridades.
Dentro de cada filtro basta coincidir con una opcion; entre filtros deben cumplirse todos.
Sin seleccion no se restringe esa dimension. Las listas usan parametros repetidos con los
mismos nombres y se aplican antes de resumir o paginar. Fechas, dimension y metrica del ranking
conservan una sola seleccion.

La vista de salidas no traslada el score de recurrencia ni las alertas de dispersion del
dashboard legacy. La vida historica tiene su propio contrato y apartado, descritos abajo.

## Vida historica (DEC-057)

`historical-life-v5` es una consulta independiente por Componente Controlado + Sistema.
La ruta de interfaz es `/app/analisis/vida-historica`; Salidas por componente ofrece un
acceso contextual que conserva esa identidad. La mediana no reemplaza las frecuencias vigentes.
La condicion ERP se comparte con los otros modulos y sigue DEC-058 (`erp-condition-v2`).

El worker reutiliza los eventos ERP consolidados de `component_progress`: anulaciones,
cantidad minima de cambio, expansion de grupos y precedencia de evidencia directa sobre
heredada para piezas. Para familias con politica `liquid`, reutiliza la conciliacion neta
y construye eventos directos sin cantidad minima ni expansion de grupos: los rellenos
pequenos tambien cuentan (DEC-059). No mezcla ejecuciones MP de la app con el historial ERP. Forma pares consecutivos
por padron, componente y sistema, ordenados por fecha, kilometraje y OT. Cada intervalo
pertenece al codigo y condicion de la primera salida, aunque el siguiente evento use otro
codigo. El ultimo evento abierto no cuenta como intervalo completo.

- **Reparado:** codigo terminado en `.R` o `.U`. En un evento multicodigo basta una pieza
  reparada para clasificar todo el evento como Reparado, incluso al combinarla con nuevos.
- **Nuevo:** cualquier otro codigo presente se asume nuevo, con o sin `.N`. Un conjunto
  es Nuevo solamente si no contiene ningun codigo reparado.
- **Multicodigo:** conserva todos los codigos y participa en Nuevo/Reparado y su desglose
  familiar/global, sin atribuir una vida unica a cada codigo ni duplicar muestras.
- **Global:** todos los intervalos validos de Nuevo y Reparado. No significa
  Toda la flota: familia y condicion son filtros independientes.
- **Codigo ausente:** problema de datos, consultable como exclusion. Mixto y No resuelta
  por sufijos desconocidos pertenecen al contrato anterior; no son opciones de la nueva vista.

Un intervalo requiere dos kilometrajes finitos y positivos y avance positivo. Para piezas
tambien requiere fechas distintas y condicion inicial resuelta. No se salta un evento
intermedio con datos deficientes para unir extremos lejanos. La politica `installed_units`
conserva la exclusion por falta de identificacion individual.
La politica `liquid` permite medir el **Intervalo historico entre salidas**, incluyendo
cambios y rellenos; no mide duracion del liquido ni cantidad consumida. Para liquidos
solamente se excluyen km faltantes/invalidos o sin avance positivo; salidas del mismo dia
pueden contar si existe avance. Cada resumen publica `metric_kind`: `output_interval`
si su alcance incluye una familia liquid, y `observed_life` en los demas casos. Esto permite
etiquetar correctamente la seleccion aun cuando una politica varie entre familias.
Todos los intervalos excluidos conservan su motivo y la evidencia de ambos extremos.

### Salida de liquido por recorrido (DEC-060, DEC-061)

Ademas del intervalo mediano, cada alcance publica `quantity_rates` por unidad original ERP
(normalizada solo en espacios/mayusculas, sin convertir ni equiparar abreviaturas).
Se suma la **cantidad neta de la primera salida** y los kilometros hasta la siguiente,
solo para intervalos completos validos de familias liquid. La tasa es
`sum(cantidad) / sum(km) * 15000`; el global se calcula con todos los intervalos incluidos,
no promedia tasas de buses ni de familias. El ultimo evento abierto queda fuera.
Varias lineas de una misma salida/unidad se suman una vez y los destinos repetidos del
maestro no duplican cantidades. Un evento con varias unidades aporta una muestra y su
recorrido a cada unidad presente; las tasas no se suman entre unidades. Multicodigos
mantienen la misma atribucion familiar/global sin adjudicar cantidades a un codigo unico.

La conciliacion de liquidos separa tambien unidades al emparejar anulaciones con salidas.
Una anulacion sin unidad deja la cantidad de ese codigo/OT/padron sin confirmar para esta
tasa, conserva la unidad conocida en la evidencia y no se descuenta de otra unidad.
No modifica la conciliacion ni los eventos operativos de otros modulos.
Cantidad/unidad ausente o incierta no elimina el intervalo de la mediana; se cuenta en
`quantity_missing_intervals`. Cada tasa tiene cantidad total, km cubiertos, numero de
intervalos y buses propios. Con menos del minimo configurado se publican sus totales,
pero `rate_per_15000_km` es nulo. Las tasas se redondean a seis decimales.
DEC-061 cambia la base de normalizacion a 15.000 km a solicitud del usuario. El nucleo
calcula desde los totales originales; una nueva publicacion reemplaza el corte vigente.

La interfaz muestra **Salida de liquido por recorrido**, las tasas en el desglose por
familia/codigo por cada 15.000 km y cantidades/unidades en el detalle de la primera OT. Incluye cambios y
rellenos; es salida de almacen por recorrido, no consumo real del motor. Los nuevos datos
se guardan en los payloads JSONB existentes; no requiere cambio de esquema.

La mediana, minimo, maximo y percentiles 25/75 se calculan con todos los intervalos validos,
sin recortes contra la frecuencia ni eliminacion de extremos por IQR. Los percentiles usan
interpolacion lineal. Se exige `max(4, MIN_INTERVALOS_HIST_SELECCION)`; con menos muestras se
publican conteos y evidencia pero las estadisticas de vida quedan nulas. La familia corresponde
al padron en el lote, no a una historia de cambios de familia. Cada intervalo aporta un valor;
el conteo de padrones permite observar concentracion de muestra, sin inventar confianza.

El worker publica atomicamente dos tablas mediante `0017_vida_historica`:

- `derived_historical_life_snapshots`: resúmenes exactos por condicion para Global, Familia,
  Codigo y Familia + Codigo; una identidad vacia acredita que el calculo incluye este modulo,
  incluso si no existen eventos. No se calcula una mediana de medianas.
- `derived_historical_life_intervals`: hechos completos, validos o excluidos, con fechas,
  kilometrajes, padron, codigo inicial y evidencia de OT/codigos/descripciones.

La frecuencia comparativa usa la referencia vigente del plan o la politica independiente,
no una frecuencia del maestro ni el promedio historico como sustituto. Con varios valores
se muestra un rango y se identifica cobertura incompleta. Se calcula en el worker para el
mismo corte publicado que las estadisticas.

`GET /analisis/vida-historica` recibe `component`, `system`, una `family`, un `code`, una
`condition` (`GLOBAL`, `NUEVO`, `REPARADO`), `group_by`
(`family`, `code`, `family_code`) y paginacion. Familia y codigo tienen seleccion unica para
consultar estadisticas previamente publicadas; las demas vistas conservan su multiseleccion.
La API mantiene `GENERAL` y `NO RESUELTA` por compatibilidad de consultas previas; la nueva
publicacion y el filtro visual usan la regla de DEC-058.
La API solo selecciona los resumenes del scope, no reconstruye eventos ni calcula estadisticas.
El desglose por codigo omite eventos multicodigo y lo informa; el modo Familia los conserva.

`GET /analisis/vida-historica/intervalos` exige `calculation_id`, componente y sistema;
permite familia, codigo, condicion, `valid` y paginacion de hasta 100 filas. El detalle conserva
el calculo original aun si se publica otro mientras esta abierto. La pantalla ofrece mediana,
frecuencia vigente/rango, muestra, comparacion por condicion y dialogo con OT/fechas/km de
ambas salidas; los filtros permanecen en la URL. Todas las consultas son de solo lectura.

La propuesta de imagen usa datos ilustrativos. La implementacion consulta datos publicados.
La mediana historica no confirma vida fisica ni modifica automaticamente la frecuencia.
Se reutiliza el calculo estadistico historico del XLSM, con diferencias intencionales de calidad
detalladas en `../reference/excel-equivalence.md`; no declara paridad completa con ese panel.

La entrada usa desglose por familia y ofrece desglose opcional por codigo, con orden por mayor muestra.
La comparacion lista solo grupos con intervalos completos (validos o excluidos); las
referencias de codigos con un unico evento siguen disponibles en los filtros y resumen.

Validacion: pruebas de nucleo/API y `apps/web/tests/historical-life.spec.ts` cubren
seleccion, filtros persistentes, evidencia, exclusiones, teclado y movil. Con la app local
encendida y un calculo actualizado, `node scripts/smoke-historical-life.mjs` desde `apps/web`
verifica conteos publicados contra el detalle y captura la pantalla a 1440, 900 y 390 px.
Es una consulta de solo lectura que necesita datos privados; las capturas quedan en
`apps/web/test-results/`, excluido de Git.

## Salidas Repetidas

`repeated-outputs-v4` conserva la deteccion de v3 y aplica la condicion de DEC-058.
Consolida primero las lineas con igual fecha, OT, padron, componente y
sistema. Aplica exactamente uno de tres tratamientos:

1. **Liquidos.** Una politica `liquid` acumula todos los codigos asociados del padron en los
   15.000 km anteriores. Compara cada OT con la mediana de los ultimos acumulados de por lo menos
   10 otros buses validos de la familia, o de la flota si falta muestra familiar. Cada bus aporta
   un valor y se excluye el evaluado. Al llegar al 120 % se publica un caso por OT alertada.
2. **Varias unidades instaladas.** Una politica `installed_units` define unidad y capacidad por
   familia. La ventana usa la frecuencia vigente del evento y la ventana configurada como
   respaldo. Un total estrictamente mayor a la capacidad produce Cupo excedido. Dos salidas
   validas a 20 dias o menos sin exceso producen Salida cercana. Los valores provisionales siguen
   pendientes de validacion fisica.
3. **Piezas ordinarias.** Sin politica, cada par consecutivo del mismo padron, componente y sistema
   se compara por codigo instalado en el primer evento. Se marca si el intervalo es de 20 dias o
   menos o si el recorrido representa menos del 75 % de la frecuencia de ese codigo. Los umbrales
   de severidad son Critico (<20 %), Alto (20 a <40 %) y Medio (40 a <75 %). Cuando solo los dias
   permiten detectar, la severidad es Revisar.

No se convierten unidades. En las ventanas kilometrajes, el borde exacto queda fuera. El cupo
instalado solo se excede al superarlo; el liquido alerta al alcanzar el 120 %. Kilometraje ausente,
unidad distinta, cantidad no comparable o menos de 10 otros buses validos incluso en la flota
producen `Revisar`. La pertenencia a liquido o unidades instaladas se guarda explicitamente desde
Componentes; el nucleo no la deduce por el nombre.

El worker publica `derived_repeated_output_cases`; la API `GET /analisis/salidas-repetidas`
solo filtra y pagina. La pantalla muestra resumen, filtros, episodios y el detalle de cada salida
con fecha, kilometraje, OT, codigo, descripcion ERP y cantidad. `0012_salidas_repetidas` crea el
primer esquema y `0014_liquidos_historicos` agrega la configuracion de referencia familiar.

## Consultas preparadas (DEC-068)

Las dimensiones, opciones y rangos se publican una vez por cálculo. Las agregaciones
filtradas conservan su alcance y usan una caché acotada por publicación y filtros.
Si un cálculo reutiliza Análisis, Histórico o Salidas Repetidas, la API sigue la referencia
explícita al producto original; nunca combina las últimas filas independientes de cada
tabla. Cambiar publicaciones invalida las consultas afectadas.
