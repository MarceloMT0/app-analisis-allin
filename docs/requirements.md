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
- Las frecuencias anteriores por familia y politicas independientes se conservan como respaldo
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
- Las coincidencias de texto entre actividad y componente solo generan un pendiente para
  revision; nunca deciden automaticamente la clasificacion.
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

## Analisis: salidas repetidas

- `repeated-outputs-v4` conserva la deteccion de v3 y aplica la condicion de DEC-058 al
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
- Para cada salida de liquido se acumula la misma unidad del padron en los 15.000 km anteriores.
  El borde exacto queda fuera. Para cada OT se usa una mediana de por lo menos 10 *otros buses*
  validos de la familia, con un valor por bus. Si faltan, se usa la flota con el mismo minimo,
  excluyendo siempre el bus evaluado. Se usa el ultimo acumulado valido de cada bus hasta la OT.
  Al alcanzar el 120 % de esa referencia se publica un caso por OT alertada. Preventivo,
  correctivo y relleno cuentan igual; la alerta expresa revision, no un error confirmado.
- Los valores provisionales de capacidad instalada siguen pendientes de validacion fisica.
- No se convierten unidades ni se inventan kilometrajes, cantidades o referencias insuficientes.
  Esos casos se publican como Revisar.

## Preventivos: MP extraordinarios

- Los MP extraordinarios se comparan con el kilometraje acumulado y su tolerancia de manera
  independiente del siguiente MP ordinario.
- Entre los hitos ya alcanzados se propone el objetivo mas reciente; si dos coinciden, prima
  el MP de numero mayor.
- Un MP extraordinario confirmado establece un punto de control y evita volver a proponer
  hitos anteriores. El ciclo ordinario continua desde el ultimo MP ordinario registrado.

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

## Proyeccion preventiva: primer corte

- El worker publica junto al estado preventivo un snapshot `preventive-projection-v1` para 90 dias. API y web lo consultan sin recalcular.
- Proyecta solo el siguiente MP de cada bus operativo con ancla y kilometraje validos. Usa el promedio diario de hasta 90 dias de lecturas continuas, con al menos 60 dias y ultima lectura no mayor a 7 dias. Un MP vencido se situa en la fecha de corte.
- Suma las cantidades del paquete del siguiente MP por codigo y unidad. El codigo reparado `.R` se convierte a `.N` solo si existe una coincidencia no ambigua en el maestro. Si no se resuelve, mantiene la cantidad bajo el codigo original con observacion y sin costo.
- El costo usa el precio referencial disponible del codigo nuevo; las cantidades sin precio permanecen visibles y el costo conocido se presenta como parcial. No descuenta stock ni compras en transito.
- La demanda historica de salidas ERP y las reglas de seleccion de codigo observadas abajo siguen pendientes en este corte.

## Proyeccion: causas raiz y demanda historica pendientes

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
ERP y, cuando corresponde, Pendientes de clasificacion, aunque falte en Maestro/Plan.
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

### Mínimo de cambio por componente, variante y código

El mínimo de Maestro es editable desde Componentes → Consumo, con
corrección operativa persistente sobre Excel y restauración auditada. Cantidad positiva
y finita, máximo 1.000.000 y seis decimales; unidad visible sin conversión automática.
Hereda código exacto > variante actual > componente/sistema > Excel, sin familias.
Las excepciones propias se conservan al modificar o restaurar sus padres. La unidad es
la de cada salida ERP; un valor uniforme se muestra como general sin crear ajustes.
No configura alertas de consumo. Guardar requiere lote y versión actuales, encola cálculo
preventivo y conserva históricos publicados. DEC-069 y DEC-070.

Ficha denomina «Sin cambio registrado» al estado que no tiene evidencia válida de cambio.
El detalle muestra también las salidas netas inferiores al mínimo aplicado en su publicación,
sin tratarlas como cambios ni reiniciar recorrido. La ausencia de evidencia preparada en
publicaciones antiguas se distingue de cero salidas. La consulta es paginada y no reevalúa
mínimos actuales sobre históricos.

## Frecuencias por características técnicas (DEC-071)

Productos y uso es la autoridad de nombres, variantes, códigos y compatibilidad.
Frecuencias presenta general, por variante y excepciones técnicas de cada variante,
sin subvariantes ni nuevos ajustes por código. Coincidencia de excepción prevalece
sobre variante y general; los ajustes anteriores se conservan durante la transición.
Usar general conserva excepciones; los datos desconocidos relevantes no se suponen.
Reglas superpuestas se rechazan; cada cambio mantiene versión, auditoría y publicación
atómica. No se cargan frecuencias ficticias ni se modifican publicaciones históricas.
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
hora acreditada, sin pantalla ni uso en calculos. Las advertencias requieren revision;
una fuente pendiente conserva la ultima publicacion valida. Las extracciones y
correos corporativos existentes no se repiten desde el puente de appAllin.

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
mediante promedios de otros buses con ventana completa, incluyendo ceros válidos
y respetando el mínimo de muestra configurado. Datos inciertos no producen tasas
ni posiciones ficticias. La evidencia conserva OT, código, descripción y origen.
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
