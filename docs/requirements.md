# Requisitos y contratos de negocio

appAllin debe reunir Ficha, Analisis, Preventivos y Proyeccion en una sola aplicacion, con Componentes como seccion operativa transversal. El usuario inicial es un actor local con acceso completo y operaciones auditadas; los roles e identidad corporativa futuros estan **Por confirmar**. Excel sigue funcionando en paralelo hasta validar equivalencia por dominio.

Este documento distingue el contrato aprobado de su cobertura actual. El comportamiento implementado se comprueba en el codigo y las pruebas; el legado fotografiado en `legacy/` sirve como referencia durante la extraccion. Si hay una discrepancia, se registra antes de cambiar la regla. `$modificar-fichas-allin` se reserva para editar el sistema Excel.

| Area | Cobertura actual |
| --- | --- |
| Preventivos | Estado y paquete del proximo MP, registro de ejecucion, alertas, importaciones, frecuencia y recorrido por componente. Cumplimiento completo, ciclo de engrase y verificacion fisica siguen pendientes. |
| Componentes | Clasificacion, equivalencias, frecuencias, secuencia familiar, controles independientes y politicas de Salidas Repetidas. |
| Ficha | Por vehiculo, Por componente y comparacion critica; datos tecnicos editables y compatibilidad actual por codigo. Paridad total con Ficha XLSM pendiente. |
| Analisis | General, Por componente, Vida historica y Salidas Repetidas; algunas reglas historicas del XLSM aun no se migran. |
| Proyeccion | Primer corte web de demanda preventiva a 90 dias desde el siguiente MP real; demanda historica externa y paridad total pendientes. |

Los detalles de cada corte estan en [modules/](modules/), los cambios aprobados en [decisions/](decisions/) y los pendientes de migracion en [plans/active/migration.md](plans/active/migration.md).

## Presentación de kilómetros

Las distancias, lecturas, frecuencias, recorridos, ventanas y estimaciones de km
se muestran redondeadas al entero más cercano, sin decimales, en listas, detalles,
alertas y tarjetas. Se conserva el separador de miles, el cero y la ausencia de dato.
Las cantidades, tasas de líquidos y costos mantienen su formato propio. El formato
no modifica las fuentes, cálculos, comparaciones ni valores enviados al registrar
una lectura automática.

## Seguimiento del componente y uso del código

Aclaración del usuario del 2026-11-17: son dos conceptos independientes.
`Activo en Ficha` expresa si un componente controlado (que agrupa varios códigos)
requiere seguimiento en Ficha, Estado de piezas y Comparar críticos. No expresa
la disponibilidad actual de cada producto. `En uso / Fuera de uso` identifica
si se utiliza actualmente un código específico; se conserva esa identificación
para su uso posterior, sin confundirla con la importancia del componente.

Salidas ERP debe conservar la consulta de todas las salidas netas, después de
conciliar anulaciones, aunque el código esté fuera de uso, sin clasificar o su
componente no tenga seguimiento en Ficha. Los cambios históricos válidos de un
componente seguido no se invalidan por el desuso actual de su código.

Implementado el 2026-11-17 según [DEC-089](decisions/089-component-tracking-and-output-history.md):
la atribución histórica no filtra por `Activo en Ficha`. El seguimiento se resuelve
por componente y sistema exactos: una declaración afirmativa habilita el componente
y sus códigos clasificados; si todas son negativas, permanece fuera de Ficha.
La proyección conserva sus requisitos de código nuevo, en uso y compatible;
el flag de seguimiento del Maestro no determina el estado de uso del código.

En Catálogo → Componentes → Configuración, «Controlar en Ficha» permite fijar Sí/No
por componente y sistema exactos, con prioridad sobre el Maestro. «Usar valor
importado» restaura la herencia. Se guarda al cambiar, con permisos, versión y
auditoría, y solicita recálculo. Solo afecta Ficha, Estado de piezas y Comparar
críticos; no altera planes, demanda, líquidos ni historial. Las consultas fijadas
adoptan el resultado mediante Actualizar datos después del cálculo.

## Búsqueda transversal de texto

Todos los buscadores actuales y futuros admiten el comodín `*` para ignorar cero
o más caracteres, respetando el orden de los fragmentos. Ejemplos: `*aceite*motor*`,
`0108*` y `*.N`. Sin comodines se conserva la búsqueda habitual de la vista, incluido
el padrón exacto. Los desplegables siguen ignorando mayúsculas/tildes y admitiendo
palabras en cualquier orden cuando no se escribe `*`. Las selecciones exactas,
filtros, orden, total y paginación siguen vigentes. Los valores SQL `%` y `_` son
literales; `~*` permite buscar un asterisco. Contrato y componentes reutilizables:
[DEC-075](decisions/075-text-search-wildcards.md).

## Ficha tecnica y compatibilidad actual

DEC-062 incorpora motor, caja, chasis y otros atributos de Flota a la ficha del padron.
Las correcciones verificadas de la app prevalecen sobre importaciones posteriores y
conservan procedencia, fecha, actor, version y diferencias con Excel. Restaurar usa el
valor importado sin borrar historia.

Cada codigo puede declarar varias configuraciones compatibles, con alternativas OR,
condiciones AND y valores explicitos. Un codigo configurado no autoriza configuraciones
no declaradas; datos faltantes, ausencia de regla y conflictos se distinguen. La familia
conserva planes y secuencias; DEC-067 agrega frecuencias actuales por componente,
variante y codigo. La primera entrega consulta y simula; no bloquea MP ni
reinterpreta salidas historicas. Inicialmente solo se cargan las reglas de aceite de
motor aprobadas. Ver [contrato](modules/technical-compatibility.md).

## Nucleo comun de eventos

- Reutilizar una sola interpretacion de Salidas ERP para Ficha, Analisis, Preventivos y Proyeccion.
- Conciliar anulaciones antes de usar cantidades.
- Conservar solamente cantidades netas positivas cuando la regla requiera un cambio efectivo.
- Normalizar padrón, fecha, OT, codigo, unidad, condicion y kilometraje antes de agrupar.
- Aplicar cantidades minimas, expansion de grupos y condicion historica desde una fuente comun.
- No volver a interpretar Salidas independientemente dentro de cada dashboard.

## Eventos multicodigo

- Un evento con varios codigos permanece advertido operativamente como multiples codigos.
- Un codigo que termina en `.R` o `.U` es Reparado, sin distinguir mayusculas/minusculas.
- Cualquier otro codigo presente se asume Nuevo, incluso sin `.N`.
- En un evento con varios codigos, basta uno Reparado para clasificarlo como Reparado.
  Si todos son Nuevos, el evento es Nuevo. DEC-058 reemplaza el antiguo estado General/Mixto.
- Resolver la condicion no asigna una pieza unica: se conservan todos los codigos y la
  advertencia operativa multicodigo. La vida del conjunto no se duplica por codigo.
- La ausencia real de codigo sigue siendo un problema de datos; un sufijo distinto de
  `.R/.U` ya no produce No resuelta.

## Salidas Repetidas y costo

- El costo es estimado: `cantidad x precio referencial`, no costo contable de la OT.
- Moneda vigente: PEN.
- Los hijos conservan su costo individual.
- El padre suma una sola vez los hijos visibles solo si todos tienen costo valido y la misma moneda.
- Si falta cualquier costo o hay monedas distintas, no se muestra una suma parcial como total.
- El padre indica `Costo incompleto; ver detalle`.
- Agregar costo no cambia deteccion, agrupacion, severidad ni cantidad de casos.

## Analisis General

- Usa exclusivamente salidas ERP netas despues de conciliar anulaciones y limitar el corte.
- Una salida participa cuando su codigo tiene una clasificacion efectiva con Componente Controlado
  y Sistema. Los codigos sin clasificar permanecen fuera de los indicadores y rankings hasta su
  correccion; no se asignan por coincidencia de texto.
- Los filtros de la primera vista son fecha inicial, fecha final, familia, sistema, componente y
  padron. Cambian la consulta, no el resultado publicado.
- `Salidas clasificadas` cuenta filas normalizadas por fecha, OT, padron, codigo, descripcion y
  clasificacion. `Cantidad registrada` suma cantidades netas, pero se presenta como dato
  informativo porque puede combinar unidades diferentes.
- El costo es estimado con precio referencial y moneda PEN. La respuesta informa cuantas salidas
  carecen de precio; no debe etiquetarse como costo contable ni presentarse como cobertura total
  cuando faltan precios.
- La evolucion se agrupa por mes. El ranking admite Componente, Sistema, Familia o Padron y se
  ordena por numero de salidas, cantidad o costo estimado.

## Analisis: vida historica

- Es un apartado de consulta por Componente Controlado + Sistema, con condicion Global,
  Nuevo o Reparado, familia y codigo. La mediana historica y la frecuencia vigente
  se muestran como datos distintos; no se cambia automaticamente el plan.
- Usa intervalos ERP completos entre eventos consecutivos. El codigo y condicion iniciales
  son los dueños del intervalo; no se salta evidencia intermedia dudosa.
- La mediana requiere al menos cuatro intervalos validos o el minimo configurado si es mayor.
  Se muestran conteos de intervalos, padrones y exclusiones, y se pueden abrir las OT de respaldo.
- Km faltantes/no positivos y recorridos sin avance o con retroceso se excluyen con motivo.
  En piezas tambien se excluyen salidas el mismo dia, condicion inicial no resuelta y
  conjuntos sin posicion individual. En liquidos (DEC-059) se mide el intervalo historico
  entre salidas, incluyendo rellenos pequenos sin cantidad minima de cambio; no es vida
  del liquido ni consumo por km. Se mantienen anulaciones y eventos directos, sin herencia de grupos.
  Los eventos multicodigo alimentan su condicion y el alcance familiar/global, sin
  asignarlos arbitrariamente a un codigo.
- El worker publica estadisticas exactas e intervalos junto al calculo completo. La API
  filtra y pagina; el detalle conserva su calculo original ante publicaciones concurrentes.
- Para liquidos se muestra tambien Salida de liquido por recorrido (DEC-060), por unidad
  original: cantidad neta de las primeras salidas de intervalos validos dividida entre sus
  kilometros, multiplicada por 15.000 (DEC-061). No se promedian tasas ni se convierten unidades.
  Se publican cantidad, recorrido, intervalos y buses incluidos; el ultimo evento abierto
  queda fuera. Se conserva el minimo de muestras y se informa cantidad/unidad incompleta
  o anulacion sin unidad. No es consumo real del motor ni cambia frecuencias vigentes.

## Preventivos: autoridad del plan

- Un codigo del paquete preventivo activo se muestra aunque este inactivo en el maestro.
- Una fila cuyo `TIPOS_ACTIVIDAD` contiene a la vez `CAMBIO` e `INSPECCION` se trata y
  presenta como cambio. La inspeccion es el paso previo normal a decidir o ejecutar el
  cambio; no crea una segunda actividad de revision ni duplica el componente en pantalla.
- `ACTIVO_EN_FICHA` es auditoria tecnica, permanece oculto y no genera por si solo una observacion.
- La recomendacion sobre cambio reciente es informativa; no elimina componentes del paquete.
- Estados orientativos del ultimo cambio: `Corresponde cambiar` desde 75 %, `Revisar necesidad` desde 50 %, `Cambio reciente` debajo de 50 % y `Sin evidencia; mantener plan` sin referencia confiable.
- Pendientes de verificacion solo muestran padrones operativos; los problemas generales de plan solo corresponden a familias con buses operativos.
- Ausencias diferenciadas: `FAMILIA_SIN_PLAN_MP`, `MP_SIN_PAQUETE_COMPONENTES` y `FAMILIA_SIN_PLAN_ENGRASE`.

## Preventivos: ejecucion registrada en la app

- Al registrar un MP se toma una fotografia completa de los repuestos y trabajos activos del MP para la familia del padron, usando el mismo catalogo de `allin_core` que el detalle preventivo.
- La interfaz inicia todos los elementos como realizados. Todo elemento no realizado exige una observacion; el backend verifica que no falten ni se repitan filas del plan y guarda las descripciones desde la fuente, no desde el navegador.
- El formulario no registra kilometraje manual. Guarda la fecha del MP aunque todavia no exista lectura; el nucleo solo usa una lectura importada de ese mismo dia y espera una importacion posterior si falta. No toma silenciosamente una fecha anterior ni inventa un valor.
- El estado inicial propuesto es `CONFIRMADO` y la fecha inicial es el dia calendario anterior; ambos pueden cambiarse antes de guardar dentro de las opciones permitidas.
- Para presentar la ejecucion, los trabajos sin cambio de repuesto quedan separados. Los repuestos se agrupan solo cuando comparten exactamente actividad y tipos; cada fila conserva codigo, descripcion y componente controlado obtenidos del plan/maestro. La agrupacion no fusiona ni elimina filas de ejecucion.
- La fotografia conserva lote, familia, version de reglas y fila de plan. Una importacion posterior no reescribe listas ya registradas.
- Solo un repuesto de tipo CAMBIO marcado como realizado dentro de un MP confirmado constituye evidencia directa de cambio. Borradores, anulados, trabajos no realizados, inspecciones y codigos pendientes no reinician el recorrido del componente.
- Si falta la lectura de kilometraje de la fecha del MP, se conserva el registro pero no se calcula un porcentaje ficticio. La siguiente importacion y recalculo puede completar el recorrido.

## Gestion operativa de componentes

La interfaz organiza Productos y uso, Frecuencias y Consumo en la ficha del componente.
Cada operacion se guarda desde un formulario puntual y conserva los valores ajenos a
esa tarea. La compatibilidad se previsualiza en contexto; solo una simulacion vigente
habilita Guardar uso. La jerarquia es componente > variante con nombre > codigos ERP.
Cada variante comparte una compatibilidad; cada codigo puede heredarla o declarar una
excepcion propia. Cambiar el uso compartido conserva las excepciones. Las asignaciones
son explicitas y versionadas; no conceden equivalencia, sustitucion ni frecuencia.

- Las clasificaciones y frecuencias vigentes en la app son una capa operativa; nunca
  reescriben el Maestro o el Plan importados.
- Una clasificacion aprobada aplica al codigo y a los equivalentes declarados. Dos grupos
  activos no pueden asignar clasificaciones incompatibles al mismo codigo.
- La edicion actual de frecuencias usa prioridad codigo > variante > componente, tanto dentro
  como fuera del plan. Los codigos sin variante heredan del componente. Una excepcion puede
  quitarse para restaurar la herencia; cambiar un padre conserva las excepciones explicitas.
  La app conserva la autoridad y una importacion no sustituye estas correcciones.
- Las excepciones heredadas de frecuencia por familia/código del workspace están
  retiradas (DEC-076): no se editan ni intervienen en el cálculo, tampoco mediante
  condiciones técnicas de familia nuevas. Las frecuencias generales, de variante y
  de código, y las demás excepciones técnicas mantienen su autoridad. No se infieren
  valores generales a partir de las excepciones retiradas.
- Las frecuencias del plan por familia y politicas independientes se conservan como respaldo
  para configuraciones sin una frecuencia nueva. Solo se muestra una frecuencia general inicial
  si los valores conocidos coinciden; diferencias o ausencias no se resuelven inventando un valor.
  No se pide editar la frecuencia nuevamente por cada familia. El worker aplica la nueva
  jerarquia al progreso actual y al criterio de salidas repetidas, sin reescribir publicaciones
  historicas, planes ni secuencias de MP (DEC-067).
- Para inicializar una politica fuera del plan desde el Maestro, todos los codigos actuales del
  componente deben tener exactamente una frecuencia positiva. Si coinciden, se usa ese valor; si
  difieren, se usa como base el mas repetido —o el menor en empate— y se conservan las diferencias
  como excepciones por codigo. Datos faltantes o contradictorios no generan una frecuencia.
- La compatibilidad codigo-familia es independiente de la frecuencia. Si se restringe, cada
  codigo debe admitir al menos una familia y una evidencia incompatible queda en Revisar.
- Estas reglas no alteran cantidades, actividades, tipos de MP ni activacion del plan.
- El recorrido editable de la secuencia se identifica por familia, MP actual y MP siguiente.
  Superpone solamente `INTERVALO_KM`: el valor importado permanece disponible para consulta
  y restauracion. Una correccion no se reutiliza silenciosamente si cambia la transicion.
- La pertenencia a un MP no exige frecuencia en Catálogo (DEC-078). Si no hay
  frecuencia conocida, conserva null y muestra «Sin frecuencia definida», sin
  marcar Pendiente por esa ausencia. Los datos técnicos faltantes y conflictos
  de reglas operativas de frecuencia explícitas conservan su revisión; las
  frecuencias conocidas y sus respaldos siguen bajo el contrato vigente.
- La clasificación del catálogo no se compara con actividades ni tipos de MP
  (DEC-077). Las diferencias de texto no generan Pendiente ni observaciones. Se
  conservan los conflictos reales del maestro y las comprobaciones de configuración;
  las asignaciones de componente y sistema son explícitas.
- Las descripciones distintas observadas para el codigo en Salidas ERP se agrupan como
  evidencia de consulta, con cantidad de movimientos y ultima fecha. Se mantienen
  separadas de la referencia del Maestro/Plan y tampoco clasifican automaticamente. En listas
  de clasificacion, la variante con mas movimientos es la principal; un empate se resuelve por
  la fecha mas reciente y luego alfabeticamente.
- Guardar una frecuencia registra actor, valores y version, y solicita un recalculo al worker.
  El motivo es opcional en la edicion de componentes; la reversion sigue solicitandolo.
  La API conserva el ultimo resultado publicado mientras termina.
- La gestion ofrece dos proyecciones sobre la misma capa operativa: por codigo y por
  Componente Controlado. Editar un grupo actualiza atomicamente las clasificaciones de sus
  codigos; quitar uno crea una desclasificacion explicita y no borra la fuente importada.
- El modo agrupado permite cambiar nombre y sistema del componente y administrar codigos.
  Desasociar el ultimo codigo conserva el contenedor y su configuracion; no permite agregar
  codigos ausentes del catalogo publicado. Las frecuencias se editan en la mesa del componente.
- En el detalle individual del código, elegir componente completa su sistema si es
  único; si tiene varios se exige una elección. Si no tiene sistema, puede guardarse
  sin él. Cambiar componente descarta el sistema de la selección anterior. Las
  asociaciones proceden del catálogo efectivo completo, incluidos códigos inactivos;
  un campo vacío no debe impedir clasificar un componente que carece de sistema.

- Si el componente/sistema elegido tiene variantes activas, el detalle del código
  permite escoger una existente, de forma opcional. Clasificación y asociación se
  guardan juntas, con versiones, auditoría y conservación de declaraciones propias.
  Cambiar componente o sistema limpia la elección anterior; un conflicto cancela
  toda la operación. Sin cambios en el selector se conserva la asociación existente.

## Analisis: salidas repetidas

- `repeated-outputs-v5` conserva la detección y aplica la condición de DEC-058 al
  consolidar fecha, OT, padron, componente y sistema. Una politica explicita
  de liquido o unidades instaladas reemplaza la regla ordinaria para esa familia y componente.
- En piezas ordinarias, se compara cada par de eventos consecutivos. Se marca cada codigo instalado
  en la salida anterior si la siguiente ocurre en 20 dias o menos, o si el recorrido entre ambas
  es menor al 75 % de la frecuencia de ese codigo. Frecuencia o kilometraje ausente no bloquean
  la deteccion por dias. La severidad por vida es Critico (<20 %), Alto (20 a <40 %) o Medio
  (40 a <75 %); un caso detectado solo por dias queda en Revisar. Varios codigos en una misma OT
  conservan su frecuencia propia y solo se marcan los que cumplen la regla.
- En conjuntos de varias unidades se suma la cantidad de la unidad configurada en una ventana
  movil de kilometraje equivalente a la frecuencia. Solo superar estrictamente la capacidad
  instalada produce `Cupo excedido`. Dos salidas validas separadas por 20 dias o menos, sin
  exceso de cupo, producen `Salida cercana`; no se usa el umbral individual del 75 %.
- Un liquido se identifica mediante una politica `liquid`, no por coincidencias de texto dentro
  del calculo. Consumo permite guardar un control general por componente, aplicable tambien a
  futuras familias; hasta hacerlo se conservan las politicas anteriores por familia y se
  consultan sus diferencias. Todos los codigos asociados cuentan juntos.
- Para cada salida de líquido se acumula el volumen del padrón en el recorrido configurado.
  El borde exacto queda fuera. Para cada OT se usa la mediana del último acumulado válido
  de otros buses de la familia. Si faltan, se usa la flota con el mismo mínimo, excluyendo
  siempre al padrón evaluado. Al alcanzar la referencia más su tolerancia se publica un caso
  de revisión por OT. Preventivo, correctivo y relleno cuentan igual.
- Los valores provisionales de capacidad instalada siguen pendientes de validacion fisica.
- El control general de líquidos convierte litros y galones reconocidos a su unidad de
  evaluación y conserva la evidencia original. Las unidades incompatibles y los datos
  insuficientes se muestran en Revisar.

## Preventivos: MP extraordinarios

- Los MP extraordinarios se comparan con el kilometraje acumulado y su tolerancia de manera
  independiente del siguiente MP ordinario.
- Entre los hitos ya alcanzados se propone el objetivo mas reciente; si dos coinciden, prima
  el MP de numero mayor.
- Un MP extraordinario confirmado establece un punto de control y evita volver a proponer
  hitos anteriores. El ciclo ordinario continua desde el ultimo MP ordinario registrado.
- En Programación y en la ficha del bus, un extraordinario vencido muestra el recorrido
  desde el último MP registrado. El hito del plan determina qué MP está pendiente.
  Sin kilometraje aplicable al último MP, el recorrido se presenta sin dato.

## Preventivos: engrase ERP (pendiente de implementar)

- El ancla inicial es el ultimo MP registrado.
- Solo son candidatos los codigos del plan activo de la familia con `TIPOS_ACTIVIDAD=ENGRASE`.
- No identificar engrase por palabras libres como grasa o lubricante.
- Considerar solo salidas posteriores al ultimo MP.
- Lineas del mismo padron, fecha y OT forman un posible evento.
- OT y kilometraje validos: `Engrase probable por ERP` y puede reiniciar el ciclo.
- Sin OT o kilometraje: `Salida de grasa por revisar`; no reinicia el ciclo.
- Fuentes visibles: `Incluido en MP` o `Probable por salida ERP`.
- Una salida ERP es evidencia probable, no confirmacion fisica del trabajo.

## Proyección preventiva

- El worker publica junto al estado preventivo `preventive-projection-v2` para 90 días.
  API y web consultan la publicación del cálculo.
- Proyecta solo el siguiente MP de cada bus operativo con ancla y kilometraje validos. Usa el promedio diario de hasta 90 dias de lecturas continuas, con al menos 60 dias y ultima lectura no mayor a 7 dias. Un MP vencido se situa en la fecha de corte.
- Selecciona un código nuevo, activo y compatible a partir de salidas netas previas del
  padrón y luego de la flota, según componente y sistema exactos. La cantidad procede del
  paquete del siguiente MP. Conserva las necesidades que requieren resolver código o unidad.
- El costo usa el precio referencial disponible del codigo nuevo; las cantidades sin precio permanecen visibles y el costo conocido se presenta como parcial. No descuenta stock ni compras en transito.
- La demanda histórica adicional complementa el MP y conserva las exclusiones y la evidencia
  del respaldo. Ver [contrato vigente de Proyección](modules/proyeccion.md).

## Proyección: criterios de diagnóstico del diseño inicial

La selección y el adicional vigentes se describen en el
[contrato de Proyección](modules/proyeccion.md).

- Un codigo del paquete MP puede proyectarse aunque `Activo en Ficha = NO`.
- Separar `FAMILIA_SIN_SECUENCIA_MP`, `BUS_SIN_ULTIMO_MP` y `KM_ANCLA_ULTIMO_MP_INVALIDO`.
- Con secuencia pero sin componentes: `MP_SIN_PAQUETE_COMPONENTES`.
- Reparado sin equivalente nuevo resoluble: `CODIGO_NUEVO_NO_RESUELTO`.
- Clasificacion contradictoria en el maestro: solo `CODIGO_MAESTRO_AMBIGUO`; no duplicar consecuencias.
- Codigo nuevo resuelto sin precio: `CODIGO_NUEVO_SIN_PRECIO`; proyectar cantidad y dejar costo pendiente.
- Una salida debajo del minimo puede identificar el codigo compatible, pero no sumar demanda historica.
- Si hay varios codigos nuevos en la ultima fecha, elegir el de mas eventos; desempatar por el ultimo registro original y dejar observacion.
- Unidad vacia solo puede completarse con `UN` o `UND` usando la variante mas frecuente del mismo codigo; registrar observacion.
- Una salida nueva descartada debe identificar los campos faltantes.
- No mostrar simultaneamente una causa raiz y alertas que sean solo consecuencias de ella.

## Presentacion y valores

- Mantener numeros y fechas como datos tipados; formatear solo para presentar.
- Graficos, KPI y tablas deben derivar del mismo resultado contractual.
- El color nunca sustituye el texto de un estado.

## Por confirmar

- Proveedor de identidad y modelo de permisos para uso compartido.
- Proveedor de hosting y topologia de despliegue final.
- Validacion fisica por familia de cupos provisionales de unidades instaladas.


### Estado de uso de codigos ERP

Un codigo puede marcarse Inactivo y reactivarse sin perder clasificacion, variante,
compatibilidad ni historial. El estado es por codigo exacto, versionado, auditado y
persistente entre importaciones. Productos y uso conserva los codigos fuera de uso
en su ubicacion y permite reactivarlos desde la misma casilla. El catalogo general
mantiene el filtro de actividad. Las nuevas selecciones operativas omiten inactivos; los planes y
relaciones existentes permanecen identificados y no se reescriben automaticamente.
No modifica frecuencias, registros de MP, importaciones ni publicaciones historicas.


### Incorporacion automatica desde Salidas

Todo codigo no vacio de Salidas del lote publicado aparece en Componentes > Codigos
ERP y, cuando corresponde, Con observaciones, aunque falte en Maestro/Plan.
Se incluye lo ya cargado y las siguientes importaciones. Se deduplica por codigo
normalizado completo y se conserva toda clasificacion o estado Activo/Inactivo existente.
Un codigo nuevo queda Sin clasificar; no se deduce componente, equivalencia, plan,
frecuencia ni compatibilidad desde su descripcion o sus movimientos.


### Sugerencias por palabras clave de componente y variante

Cada componente y variante admite patrones editables tipo Excel (*, ?, escape ~), sin distinguir
mayusculas, buscados en cualquier posicion de descripciones ERP/Maestro. Varias
palabras funcionan como alternativas OR. Se proponen solo codigos activos Sin
clasificar, con evidencia de coincidencia y aviso de multiples variantes posibles.
Guardar patrones no clasifica ni cambia compatibilidad ni frecuencias. Asociar exige
una accion humana y asigna componente/sistema y uso compartido de forma atomica,
con versiones y control de lote. Se conservan configuraciones y otros codigos.
Todas las sugerencias se concentran en Sin clasificar. La coincidencia especifica de
variante prevalece sobre la general; si solo coincide el componente, se asocia sin
variante. Las coincidencias multiples exigen elegir destino. Descartar no borra el
codigo y puede revertirse. Eliminar variante mantiene sus codigos en el componente,
con sus estados y excepciones propias.

## Rendimiento y consistencia de publicaciones (DEC-068)

- Mantener apariencia, reglas y todo histórico/auditoría; no archivar ni eliminar publicaciones.
- Preparar resúmenes ERP y representaciones de Ficha, Proyección y metadatos de Análisis
  en el worker, activándolos atómicamente. HTTP de consulta no crea entidades operativas.
- Proyección usa páginas y detalle bajo demanda con `calculation_id` explícito; indicadores
  y demanda mantienen alcance global. Los filtros de vehículos afectan solo su lista/contador.
- Reutilizar productos únicamente con firmas coincidentes de fuentes, operaciones y reglas,
  conservando su origen inmutable. El cálculo completo sigue disponible para contraste.
- Agrupar trabajos pendientes equivalentes sin perder disparadores ni cambiar entradas activas.
  Diferenciar lote solicitado y efectivo; las importaciones permanecen vinculadas a su lote.
- Conservar los resultados válidos durante cálculo y recuperación. Las correcciones operativas
  prevalecen sobre Excel y la concurrencia continúa devolviendo HTTP 409.
- El sondeo consulta estado pequeño: 3 s con trabajos activos, 30 s en reposo visible y pausa
  con la pestaña oculta. Los documentos se invalidan al cambiar publicación/revisión pertinente.
- Registrar métricas técnicas sin parámetros SQL ni datos de vehículos/documentos. Las pruebas
  y evidencias reales quedan excluidas de Git. Los objetivos temporales son locales y se
  contrastan con el informe de optimización, no se presentan como garantías de producción.

### Mínimo de cambio por componente

Control de salidas en Catálogo → Componentes permite editar una cantidad por
componente y sistema. Cantidad positiva y finita, máximo 1.000.000 y seis decimales.
La edición prevalece sobre el mayor valor positivo del Maestro efectivo. Si el
Maestro carece de valor, se usa 1. Se compara en la unidad de cada salida ERP.
Guardar requiere lote y versión actuales, queda auditado y encola el recálculo.
Ver [DEC-090](decisions/090-component-change-minimum.md).

Ficha denomina «Sin cambio registrado» al estado que no tiene evidencia válida de cambio.
El detalle muestra también las salidas netas inferiores al mínimo aplicado en su publicación,
sin tratarlas como cambios ni reiniciar recorrido. La ausencia de evidencia preparada en
publicaciones antiguas se distingue de cero salidas. La consulta es paginada y no reevalúa
mínimos actuales sobre históricos.

## Frecuencias por características técnicas (DEC-071)

Productos y uso es la autoridad de nombres, variantes, códigos y compatibilidad.
Frecuencias presenta la general y la de variante, con excepciones técnicas en ambos
niveles. La excepción de variante conserva su prioridad. La excepción general se aplica
cuando se hereda la frecuencia general, respetando valores explícitos de variante o código.
Usar general conserva excepciones; los datos desconocidos relevantes no se suponen.
Reglas superpuestas se rechazan; cada cambio mantiene versión, auditoría y publicación
atómica. No se cargan frecuencias ficticias ni se modifican publicaciones históricas.

## Plan del componente por familia y MP (DEC-091)

Plan preventivo en la ficha permite quitar o volver a incluir un componente para la
familia y el MP elegidos. También permite asociar una actividad de la familia o registrar
una nueva, indicar el código, la cantidad para un cambio y los MP en que aplica. Allin
guarda y audita el ajuste y solicita el recálculo. Excel y la clasificación conservan
sus propios contratos.
# Servidor de oficina y operacion diaria (DEC-072)

Oficina aloja BD, API, worker y web en Windows x64 dentro de la LAN; desarrollo usa
su propia BD. Cuentas individuales de consulta y administrador, con permisos en
backend y actor responsable en auditoria. No hay registro publico ni exposicion
de PostgreSQL a clientes. Se conservan cinco apartados y reglas existentes.

La actualización conserva la modalidad de acceso configurada. 1.1.1 reconoce la
excepción HTTP explícita existente, sin cambiar autenticación ni roles; las nuevas
instalaciones mantienen HTTPS. Ver DEC-072 y ACTUALIZAR-1.1.1.md.

Las capturas completas de kilometraje y salidas deben acreditar el mismo dia antes
de publicar automaticamente. Stock conserva original, filas repetidas, signo y
hora acreditada. Stock y cobertura (DEC-087) compara una captura fijada con demanda
publicada, sin modificar la proyección ni el almacén. Las advertencias requieren revisión;
una fuente pendiente conserva la ultima publicacion valida. Las extracciones y
correos corporativos existentes no se repiten desde el puente de appAllin.

Por confirmación del usuario del 2026-11-14, las cargas manuales de Excel de Stock
se consideran completas para todas las sedes, sin volver a elegir alcance. Se
conservan fecha, revisión y aceptación de incidencias; el alcance completo no
convierte posiciones ambiguas o negativas en disponibilidad válida. Las correcciones
de alcance preservan las declaraciones/publicaciones anteriores y usan la declaración
más reciente cuando la fecha de captura coincide.

Las versiones se actualizan conservando shared, cuentas, operaciones y certificados.
Respaldo cifrado diario antes de OneDrive, clave de recuperacion separada y
recuperacion explicita en BD vacia. Solo se revierte codigo compatible; nunca se
descartan automaticamente operaciones posteriores. La aceptacion exige pruebas
reales de oficina; un ZIP candidato no acredita un servidor operativo.

## Consumo de líquidos en Ficha

Ficha permite comparar padrones por líquido en galones de sus últimos 15.000 km,
hasta el corte seleccionado, con filtros de familia y ranking paginado. El detalle
de 3/6/12 meses muestra ventanas al cierre mensual, sin extrapolar historiales
insuficientes. Incluye cambios y rellenos ERP;
no incorpora confirmaciones MP. Litros y sus abreviaturas reconocidas se convierten
a galones US (1 GLN = 3,785411784 L) antes de comparar. Los originales se conservan;
unidades desconocidas no se interpretan como volumen. Familia y flota se comparan
mediante promedios de otros buses con ventana completa, incluyendo ceros válidos.
Familia requiere 4 buses comparables en total y Flota usa su mínimo de muestra
configurado. Datos inciertos no producen tasas
ni posiciones ficticias. La evidencia conserva OT, código, descripción y origen.
En esta evaluación, un día sin registro aporta 0 km. Se evalúan los padrones de
las familias cubiertas por el control de líquidos vigente. En una ventana válida,
la ausencia de salidas netas atribuibles aporta 0 GLN.
Los hechos diarios y sus referencias pertenecen a una publicación atómica del
worker; la API no reconstruye fuentes. Consultar el contrato de Ficha para calidad,
precedencia de publicación y diferencias con la tasa histórica entre salidas.


## Intervenciones de componentes (DEC-073)

Ficha registra reemplazos externos y reparaciones, individuales o por campaña, sin
salida de almacén. Guarda padrón/componente/sistema, código opcional, fecha/km, vida
asignada, cantidad de piezas (1 por defecto) y observación. La cantidad se conserva
por trabajo y padrón sin multiplicar vida útil ni generar consumo ERP.
Nuevo usa frecuencia completa y reparación mitad por defecto,
editable. No reducir de nuevo la mitad de una vida reparada. Cada ejecución conserva
su configuración, es atómica/idempotente, auditable y anulable con versión. Worker
publica el progreso actual sin modificar fuentes ni publicaciones históricas.

Frecuencias heredadas deben integrarse a general/variantes/excepciones manteniendo
su valor por configuración conocida, incluidas las ausencias Por revisar. El filtro
Familia se retira únicamente de Pendientes de clasificación. Porcentaje de vida en
Ficha debe acompañarse de km recorridos; detalle enlaza Componente sin nota ERP extensa.

## Alertas severas (DEC-074)

Se añade Alertas como sexta entrada principal de la misma app. Reúne únicamente
incompatibilidades demostrables, consumo elevado, salidas próximas severas y vencimientos
severos, con los umbrales, vigencias y atención de [su contrato](modules/alerts.md).
Los casos legacy y sus auditorías permanecen intactos; no implica actualizar oficina.


## Consulta transversal del estado de piezas

Flota consulta los resultados publicados por componente/sistema y código, con estados,
último registro, recorrido y evidencia. Conserva la fuente al filtrar/paginar y ofrece
actualización explícita al publicarse otro resultado (DEC-079). El porcentaje representa
recorrido frente a una frecuencia, sin acreditar desgaste ni instalación física.
El último uso de un código reemplazado y la vida actual del componente se presentan
como datos distintos. Las ausencias no se convierten en cero ni en una referencia
ficticia. Configurar el componente y consultar el bus abren sus superficies canónicas,
con retorno a los mismos filtros y página.
La ficha canónica de Flota organiza Resumen, Historial y Datos técnicos. El estado
de piezas y sus salidas conservan una publicación explícita; las intervenciones
y correcciones técnicas mantienen su vigencia operativa actual. Los historiales
son paginados y sus evidencias/retornos se conservan. Reutiliza el editor técnico
y los lectores de operaciones, sin duplicar formularios ni modificar reglas.
El detalle ofrece hasta cinco salidas ERP netas recientes del componente y bus,
incluidos otros códigos, con descripción, fecha, OT y cantidad/unidad. Conserva
el origen publicado, no confunde una salida con un cambio y omite el bloque vacío.


## Sede histórica de Salidas

La columna opcional Sede pertenece al movimiento del bus. Los análisis deben
conservarla después de conciliar anulaciones, admitir búsqueda de opciones con
`*` y mantener publicaciones, filtros y regresos. No determina la sede actual del
bus ni el destino de MP o demanda. Las observaciones compartidas se consultan
completas y sin duplicarlas. Stock puede limitar existencias por sede declarada,
comparándolas explícitamente con demanda global. Ver DEC-088.
