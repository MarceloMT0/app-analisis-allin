# Analisis

La única navegación abre Panel de análisis en Datos y conserva Movimientos y Por
componente dentro de Salidas ERP. Vida histórica de componentes pertenece a Flota y
Repeticiones a Datos. General y Por componente se conservan como contratos HTTP.
Los enlaces al resumen anterior se adaptan según DEC-083, sin montar la interfaz retirada.
Ver [rutas y regreso con filtros](../reference/navigation.md).

## Panel de análisis personalizable

El selector **Vista** ofrece tres plantillas: Flota y componentes (vencimientos,
buses afectados y prioridades), Mantenimiento (por atender, próximos MP y
programación) y Repuestos (demanda preventiva/histórica, costo conocido y pendientes).
**Mi distribución** conserva el diseño local existente. Cambiar plantilla no lo
sobrescribe ni altera publicación o filtros. `dashboardView=fleet|maintenance|supplies`
conserva la selección en la URL; sin parámetro se abre Mi distribución.
**Personalizar** abre un borrador vacío y **Editar distribución** parte de las
tarjetas visibles. Cambiar el contenido de una plantilla también crea un
borrador. Guardar lo conserva como Mi distribución y Cancelar vuelve a la vista
de origen. Cambiar vista con un borrador pendiente usa la protección existente. Las plantillas no fijan filtros
ocultos ni convierten costos conocidos en presupuesto total; cada lector mantiene
su período, corte u horizonte. Ver [entrega](../reviews/analysis-sector-views-2026-11-12.md).

La cabecera de cada tarjeta permite **Cambiar contenido** dentro de cuatro tipos:
Indicadores, Gráficos, Tablas y matrices, y Cronologías y calendarios. Cambiar tipo
es explícito. En el borrador, **+ Añadir contenido** abre el mismo selector y
ofrece los cuatro tipos. La distribución mantiene el formato v1. Los gráficos se pueden buscar por
Comparación, Evolución, Composición y cobertura, Distribución o Relación.
El selector destaca el tipo en la cabecera, junto a **Cambiar tipo**. Organiza
las categorías a la izquierda, la lista de contenidos al centro y el detalle
de la selección a la derecha. En móvil, la categoría usa un desplegable y el
detalle sigue a la lista. **Mayor número de salidas** reúne seis indicadores
existentes en **Ver por**. La búsqueda con `*` cruza categorías y encuentra
cada variante por su nombre. El detalle explica en lenguaje sencillo qué cuenta,
compara o lista cada opción y muestra una miniatura con datos de ejemplo.
El reemplazo preserva geometría y filtros compatibles; avisa si necesita ampliar
el espacio o retirar filtros locales. En consulta se guarda localmente al aplicar;
en edición forma parte del borrador protegido. Ver [DEC-086](../decisions/086-analysis-container-types.md).

`/app/datos/panel` es la entrada de Datos e Inicio. Seis tarjetas comparten período,
familias múltiples y una identidad exacta de componente/sistema. Los desplegables
reutilizan DEC-075 y teclado. Doce meses comprende el primer día del mes situado
once meses antes hasta la última salida publicada; seis meses, todo el histórico
y fechas personalizadas mantienen ese mismo origen publicado.

| Lector | Contrato |
| --- | --- |
| `GET /analisis/panel/opciones` | `calculation_id` opcional; publicación, lote, fechas, familias e identidades exactas |
| `GET /analisis/panel/resumen` | Publicación obligatoria, fechas inclusivas, `family` repetida, `component_scope`; movimientos, costo/cobertura y meses |
| `GET /analisis/panel/ranking` | Mismos filtros; dimensión `component` o `padron`, métrica `outputs` o `cost`; diez grupos con identidades estructuradas |

`component_scope` es JSON de dos cadenas, por ejemplo `["ACEITE MOTOR","MOTOR"]`.
Es aditivo en Movimientos y Salidas repetidas; lo valida `AnalysisComponentScope`.
Sistema vacío es exacto. UUID mal formado, alcance o fechas inválidas devuelven 422;
publicación ausente, no publicada o de otro tipo, 404, sin sustituirla por la última.

El resumen comparte consulta entre indicadores y evolución. Distingue costo cero,
ausencia de precio y cobertura parcial. Completa meses intermedios dentro del rango
publicado; un mes con movimientos pero ningún precio tiene costo nulo. El ranking
monetario excluye grupos sin costo conocido e informa su número. Agregaciones y filtros
se aplican en servidor sobre resultados derivados, con caché acotada por publicación.

Repeticiones reutiliza `/analisis/salidas-repetidas` con el mismo cálculo y alcance,
`include_events=false`, `sort=priority` y cinco casos; su total procede del servidor.
El período conserva la semántica de casos que intersectan las fechas seleccionadas.

`analysisCalculation` fija todas las lecturas y el icono de cobertura. Actualizar datos
adopta explícitamente la última versión, conserva filtros y métricas y recalcula solo
períodos relativos. Los lectores independientes se activan por tarjetas visibles;
ocultarlas cancela las solicitudes que dejaron de necesitarse. No cambian publicación
por foco o invalidación. Cada consulta secundaria tiene reintento independiente.

La rejilla usa doce columnas, filas de 56 px y separación de 16 px. El editor
permite mover, redimensionar, añadir y quitar sin duplicados. Si se empieza en
blanco, los filtros de las tarjetas anteriores se descartan al guardar el nuevo
diseño. El período, la publicación y los filtros globales se conservan. Guardar, cancelar y
restaurar operan sobre borrador protegido. Flechas, Supr y Escape tienen equivalencia
de teclado y anuncios. En consulta, debajo de 960 px se deriva una representación de
seis columnas; debajo de 600 px, una columna. El editor mantiene doce columnas desde
600 px de área disponible, permitiendo tamaño libre también en portátiles. Debajo
ofrece Subir/bajar y selección de tarjetas. Cambiar de ancho por sí solo no sobrescribe
la geometría canónica.

Las tarjetas añadidas aparecen en la parrilla. Toda la cabecera permite moverlas
y el tirador visible de la esquina permite redimensionarlas. Se muestra el encaje previsto y las vecinas se apartan mediante
un resorte; al soltar se compactan. Los gestos fuera, Escape, pérdida de captura y
`pointercancel` cancelan sin alterar el borrador anterior al gesto. React conserva el
contenido; referencias y `requestAnimationFrame` actualizan la geometría animada,
con limpieza y respeto por movimiento reducido.

Los controles de las tarjetas se integran en su cabecera: selección directa de
Movimientos/Costo e iconos Barras/Líneas para Evolución mensual. Se ajustan a una
segunda línea cuando falta ancho. Son grupos de radio nativos con foco y flechas,
conservan las mismas claves de URL y no inician el arrastre de la tarjeta. La selección
de evolución reutiliza el resumen; la métrica de cada ranking recarga solo ese lector.

`allin.analysis.layout.v1` conserva solo geometría validada. Distribución vacía es válida;
JSON inválido restaura el diseño inicial con aviso. Almacenamiento bloqueado permite
aplicación temporal durante la sesión. Las tarjetas profundizan a Movimientos o
Repeticiones con publicación y filtros, incluyendo sistema vacío. `analysisReturn`
recupera período, métricas y filtros mediante un destino interno al panel.
Ver [DEC-082](../decisions/082-local-analysis-dashboard.md) y
[pruebas y evidencia](../reviews/analysis-dashboard-2026-11-11.md).

## Salidas ERP en Datos

`/app/datos/salidas?view=movimientos` abre la tabla de movimientos elegida en la opción 1.
Consulta el producto `analysis` publicado: desde `analysis-general-v4-all-net-outputs`
incluye todas las salidas netas del alcance publicado, después de conciliar
anulaciones, incluso sin clasificación o con códigos fuera de uso. `Activo en Ficha`
no elimina movimientos. Los códigos sin clasificación inequívoca se muestran como
«Sin clasificar», sin inventar un componente ni duplicar la salida entre candidatos.
Conserva el corte, los padrones reconocidos y las reglas de conciliación existentes.
Las publicaciones anteriores mantienen su resultado; hay que adoptar explícitamente
una publicación nueva para consultar la corrección. Ver [DEC-089](../decisions/089-component-tracking-and-output-history.md).
La descripción del producto destaca, con fecha/OT, padrón y cantidad/unidad. Cualquier
parte de la fila abre su detalle; el código se muestra debajo de la descripción en la
ventana, junto a componente/sistema, familia y kilometraje disponible.

`GET /analisis/movimientos` filtra y pagina antes de devolver 25 registros. Admite búsqueda
DEC-075, fechas inclusivas, componente/padrón/familia/sistema múltiples y orden por fecha.
`GET /analisis/movimientos/{id}` abre una sola salida de la misma publicación. Ambos siguen
`product_run_id(..., "analysis")`, incluso si el producto se reutilizó desde otro lote;
no recorren fuentes ERP ni realizan escrituras.

`outputsCalculation` fija la publicación al entrar y recargar. Actualizar datos adopta
explícitamente la última y reinicia página/detalle, conservando filtros. El icono `(i)`
usa ese mismo cálculo. Los enlaces a Flota/Catálogo guardan un regreso interno seguro.
El lector Resumen y la vista Por componente conservan sus contratos de última publicación y consultas
independientes; no se presentan como resúmenes históricos del cálculo fijado en Movimientos.
Ver [entrega y pruebas](../reviews/data-outputs-2026-11-10.md).

## Primer corte: Analisis General

Objetivo operativo: entender cuantas salidas netas existen, como evolucionan y en que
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

- Entran salidas netas del corte y flota reconocida, con o sin clasificación efectiva;
  filtrar un componente excluye las que no se pueden atribuir a él.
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
La ruta de interfaz es `/app/flota/estado-piezas/historico`; Salidas por componente ofrece un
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
(`family`, `code`, `family_code`) y paginacion. Familia tiene selección única.
El selector de códigos admite varias opciones e incluye la descripción ERP cuando
está disponible en el lote publicado. Para varios códigos se repite `code` y la
mediana usa la unión de sus intervalos publicados, con cada intervalo una sola vez.
El selector de componentes permite comparar varios pares de componente y sistema.
Cada par tiene su propia mediana y se puede abrir su detalle para filtrar sus códigos.
La API mantiene `GENERAL` y `NO RESUELTA` por compatibilidad de consultas previas; la nueva
publicacion y el filtro visual usan la regla de DEC-058.
La API reutiliza los resúmenes publicados para ámbitos completos y calcula las
estadísticas de filtros combinados sobre intervalos publicados. Conserva los límites
y la validez de cada intervalo.
El desglose por codigo omite eventos multicodigo y lo informa; el modo Familia los conserva.

`GET /analisis/vida-historica/intervalos` exige `calculation_id`, componente y sistema;
permite familia, uno o varios códigos, condición, `valid` y paginación de hasta 100 filas. El detalle conserva
el calculo original aun si se publica otro mientras esta abierto. La pantalla ofrece mediana,
frecuencia vigente/rango, muestra, comparacion por condicion y dialogo con OT/fechas/km de
ambas salidas; los filtros permanecen en la URL. Todas las consultas son de solo lectura.
Los componentes publicados sin sistema se consultan con el sistema vacío explícito.
Si la selección de un enlace falla, el selector recupera las opciones de la misma
publicación para permitir otro componente.

La propuesta de imagen usa datos ilustrativos. La implementacion consulta datos publicados.
La mediana historica no confirma vida fisica ni modifica automaticamente la frecuencia.
El icono de información junto a la mediana de líquidos explica qué salidas cuenta el intervalo.
Se reutiliza el calculo estadistico historico del XLSM, con diferencias intencionales de calidad
detalladas en `../reference/excel-equivalence.md`; no declara paridad completa con ese panel.

La entrada usa desglose por familia y ofrece desglose opcional por codigo, con orden por mayor muestra.
En «Por código», cada fila muestra la descripción ERP como título si está disponible
y el código junto a la condición debajo. Si falta la descripción, el código es el título.
La comparacion lista solo grupos con intervalos completos (validos o excluidos); las
referencias de codigos con un unico evento siguen disponibles en los filtros y resumen.

Validacion: pruebas de nucleo/API y `apps/web/tests/historical-life.spec.ts` cubren
seleccion, filtros persistentes, evidencia, exclusiones, teclado y movil. Con la app local
encendida y un calculo actualizado, `node scripts/smoke-historical-life.mjs` desde `apps/web`
verifica conteos publicados contra el detalle y captura la pantalla a 1440, 900 y 390 px.
Es una consulta de solo lectura que necesita datos privados; las capturas quedan en
`apps/web/test-results/`, excluido de Git.

## Vida histórica de componentes en Flota

La consulta se encuentra en Flota → Vida histórica de componentes
(`/app/flota/estado-piezas/historico`). Reutiliza estos mismos lectores
y el cálculo publicado. El acceso anterior de Análisis se adapta a la misma vista.
La publicación se fija mediante `historyCalculation`; solo Actualizar datos adopta
una más reciente. Selector de componente/sistema con búsqueda `*`, filtros exactos,
grupos de 25 e intervalos de 20 por página; filtros y detalles persisten al recargar.

El resumen muestra mediana, frecuencia publicada y buses con evidencia. La
comparación Nuevo/Reparado aparece si hay ambas condiciones, sin repetir el global.
Las filas abren intervalos válidos o excluidos y luego la evidencia de las dos
salidas, con descripción, código, OT, fecha y kilometraje. Las explicaciones y
tasas históricas de líquidos se despliegan bajo demanda; no se confunden con la
ventana actual de Consumo de líquidos. Ver [entrega](../reviews/fleet-historical-2026-11-05.md).

## Salidas Repetidas

`repeated-outputs-v5` conserva la condición de DEC-058 y admite conversión de
volumen con un control general de líquidos.
Consolida primero las lineas con igual fecha, OT, padron, componente y
sistema. Aplica exactamente uno de tres tratamientos:

1. **Líquidos.** Una política `liquid` acumula todos los códigos asociados del padrón en
   el recorrido configurado. Compara cada OT con la mediana de los últimos acumulados
   de otros buses válidos de la familia, o de la flota si falta muestra familiar.
   Cada bus aporta un valor y se excluye el evaluado. Al alcanzar el límite con
   tolerancia se publica un caso por OT. Los valores vigentes de los cinco controles
   generales son 15.000 km, 10 otros buses y 20 % de tolerancia.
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

El control general de líquidos convierte litros y galones reconocidos a la unidad
configurada y conserva la unidad y cantidad ERP en cada evento de evidencia.
Los cupos de unidades instaladas y los controles de líquidos por familia que aún
existan exigen la unidad configurada. El borde exacto queda fuera de la ventana.
Kilometraje ausente en la OT, cantidades o unidades no comparables, o una muestra
insuficiente incluso en la flota producen `Revisar`. El tipo de control se guarda
explícitamente desde Componentes.

El worker publica `derived_repeated_output_cases`; la API `GET /analisis/salidas-repetidas`
solo filtra y pagina. La pantalla muestra resumen, filtros, episodios y el detalle de cada salida
con fecha, kilometraje, OT, codigo, descripcion ERP y cantidad. `0012_salidas_repetidas` crea el
primer esquema y `0014_liquidos_historicos` agrega la configuracion de referencia familiar.

### Repeticiones en Datos

`/app/datos/salidas/repeticiones` usa una lista por severidad, con componente,
padrón/familia, motivo, prioridad y resultado. Piezas muestran recorrido o tiempo;
líquidos/cupos muestran cantidad y límite publicado. Cada fila abre un `Modal`
compartido con evidencia de todas las salidas del caso, de diez en diez. Descripciones
destacan sobre códigos. Referencia, tolerancia, cupo, mediana/muestra y ventana se
conservan bajo un despliegue; los problemas de datos se muestran explícitamente.

El panel admite publicación preventiva opcional, búsqueda DEC-075, orden por
prioridad o fecha e `include_events=false`. La presentación nueva pide páginas de
25 sin evidencias, y GET `/analisis/salidas-repetidas/{id}` carga el caso al abrirlo.
Con comodín, cada código y cada valor de la evidencia se compara por separado.
Por ejemplo, `OT-12*` encuentra una OT que empieza por ese texto y `*.N` un
código que termina en `.N`. El total y los conteos por tipo incluyen todas
las coincidencias antes de paginar.
La búsqueda en las evidencias JSON compara valores escalares, incluidas las
descripciones acentuadas y las cantidades pequeñas. El adaptador de pruebas de
SQLite usa la misma normalización textual y la representación decimal de JSONB.
Los casos de equivalencia incluyen `válvula` y `0.000001` en PostgreSQL.
`repeatedCalculation` fija panel, detalle y cobertura. Sigue la referencia al producto
`repeated`, incluso si procede de otra ejecución/lote. La caché respeta el UUID
solicitado, sin consultar primero la última publicación para reemplazarlo.

Fechas filtran casos cuyo intervalo intersecta el período. En líquidos/cupos, las
salidas de evidencia pertenecen a la ventana kilométrica publicada: no deben rotularse
como todas ocurridas el día del caso. Se indica «Al» para ese corte. La severidad
publicada no se recalcula en React. Orden: crítico, alto, medio, revisar y valores
desconocidos al final; dentro de cada nivel, fecha e ID descendentes. No se modifican
umbrales, reglas de condición, eventos ni identidades de Alertas.

El lector anterior mantiene páginas de 30, orden por fecha y evidencias incluidas
por defecto para clientes existentes; la interfaz usa la vista canónica paginada de 25.
Ver [entrega](../reviews/repeated-outputs-2026-11-10.md) y DEC-083.

## Consultas preparadas (DEC-068)

La ampliación de [DEC-084](../decisions/084-dashboard-catalog-and-filter-scopes.md)
mantiene seis tarjetas iniciales; su primera ampliación habilitó 24 tipos, agrupados y
buscables. Familia/padrón son globales; período solo afecta historial. Componentes
y MPs muestran el corte; demanda usa horizonte local 30/60/90. Los locales se
guardan en `cardFilters` en URL, con validación por capacidades. Limpiar globales
conserva locales; restablecimiento por tarjeta y eliminación conjunta disponibles.

`/analisis/panel/opciones` añade padrones, sistemas, condiciones, estados de piezas,
tipos/severidades y unidades de necesidades. Resumen añade `details` con buses,
códigos, OT, identidades componente/sistema distintas y última fecha. Ranking admite
también familia/sistema (incluido vacío). Ambos aceptan padrón, sistema y condición.

`GET /analisis/panel/tarjeta` exige cálculo y dominio
`historical|preventive|composition|parts|projection`. Devuelve agregados pequeños,
sin evidencias masivas: intervalos terminados en período, estados publicados,
o necesidades de siguiente MP hasta el horizonte. Demanda usa los pendientes del
worker y distingue costo desconocido de cero. Falta de preparación/contrato antiguo
se comunica con 409; no se reconstruye con reglas actuales. Los lectores siguen
referencias de producto reutilizado. No hay cambios de esquema ni worker.

Profundizar conserva `outputsCondition`/`outputsExactSystem` o `exactSystem` en
Repeticiones, además de identidad exacta, familias/padrones, fechas y regreso.
Los adaptadores anteriores conservan sus contratos sin estos parámetros nuevos.

Las dimensiones, opciones y rangos se publican una vez por cálculo. Las agregaciones
filtradas conservan su alcance y usan una caché acotada por publicación y filtros.
Si un cálculo reutiliza Análisis, Histórico o Salidas Repetidas, la API sigue la referencia
explícita al producto original; nunca combina las últimas filas independientes de cada
tabla. Cambiar publicaciones invalida las consultas afectadas.

### Catálogo ampliado por categoría y visualización

Las tarjetas mantienen un único contenedor desplazable para el contenido. El
título, el contexto y los controles de paginación quedan fuera de ese contenedor.
Tablas, matrices, gráficos largos y cronologías comparten el mismo patrón; no
añaden una segunda barra vertical. «Ver datos» usa también un solo cuerpo
desplazable, con cabecera y acciones fijas. Se conserva la página completa de
resultados al reducir una tarjeta; el tamaño no limita las filas consultadas.

Se añaden 366 variantes al catálogo compartido (390 opciones, 16 categorías),
con tipos de barras agrupadas/apiladas/divergentes, Pareto, matrices, histogramas,
cajas, dispersión, cascadas, calendarios, cronologías y tablas paginadas. Se mantienen
los 24 IDs y la distribución existente. El lector `/analisis/panel/elemento` devuelve
resultados acotados, cobertura y motivos de indisponibilidad; todas las lecturas
fijan la publicación. Los hechos compartidos tienen caché acotada y las tarjetas
se consultan al acercarse al área visible. Los selectores de opciones añaden unidades
y tipos MP de la publicación. Los filtros locales incorporan código/OT con `*`,
Top N, tipo MP, selección de caso y página independiente.

355 opciones tienen lectores; 35 señalan productos aún no migrados. La demanda
histórica y sus 24 tarjetas usan el producto del worker de DEC-085: ventana 12/24
meses y horizonte 30/60/90, descontando el MP por bus. «Ver eventos de respaldo»
ofrece evidencia paginada de la familia/componente. La distribución y el único
contenedor desplazable se conservan. No se declara equivalencia de engrase,
overhaul ni verificaciones físicas. Ver [matriz, fuentes y pruebas](../reviews/dashboard-complete-catalog-2026-11-11.md).


## Sede histórica de los movimientos

Ver [DEC-088](../decisions/088-historical-movement-sites.md). `site` es repetible y
exacto; `__none__` representa una Sede ausente, no la ausencia de filtro. Afecta a
cantidades y costos atribuibles y a conteos distintos calculados tras filtrar.
La consulta mantiene una fila por evento, incluso al seleccionar varias sedes.
El detalle de salida incluye `sites` y `site_attributions` con las filas originales.

Panel, Movimientos, Por componente y los lectores contextuales comparten el alcance.
Repeticiones e intervalos se seleccionan por participación y conservan toda la
observación. En Líquidos se seleccionan ventanas que contienen salidas de esas
sedes; las referencias familiares/de flota y kilómetros no se recalculan por sede.
Las tarjetas no compatibles conservan su geometría y muestran «Global · Sede no
aplica». La matriz de capacidades reside en el registro compartido, no en listas
independientes de React y API.

`GET /analisis/sedes?calculation_id=…` ofrece opciones pequeñas de la publicación;
Panel y Movimientos reutilizan las que ya obtienen en su lector inicial. Los
campos `sites_available` y `sites` distinguen publicaciones sin atribución de una
selección sin coincidencias. La primera situación devuelve 409 al solicitar Sede;
la segunda devuelve vacío. No se cambia la versión fijada.
