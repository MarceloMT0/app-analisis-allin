# Registro de decisiones

Las decisiones confirmadas solo cambian con una razon explicita. Las cuestiones pendientes no deben tratarse como acuerdos.

Este registro conserva la secuencia historica DEC-001 a DEC-066. Algunas filas describen
el estado al tomar la decision y fueron ampliadas o sustituidas por decisiones posteriores;
no deben leerse como un inventario del estado actual. Para ese inventario consultar
[ARCHITECTURE.md](../../ARCHITECTURE.md) y [requirements.md](../requirements.md).
Los motivos aqui son los ya documentados; no se reconstruyen fechas ni alternativas que
no constan en la fuente original. Si una decision estable cambia, agregar un nuevo ID y
marcar expresamente la anterior como reemplazada, conservando su texto historico.

DEC-073: [intervenciones externas, campañas y frecuencias integradas](073-component-interventions.md).

## Confirmadas

| ID | Decision | Motivo |
|---|---|---|
| DEC-001 | Una aplicacion con cuatro modulos | Evita duplicar autenticacion, datos, componentes y reglas. |
| DEC-002 | Local primero, alojable despues | Permite validar resultados antes de asumir costos y operacion online. |
| DEC-003 | Reutilizar las reglas Python en `allin_core` | Evita una segunda fuente de verdad en React o SQL. |
| DEC-004 | PostgreSQL en desarrollo integrado y produccion | Reduce diferencias de esquema y concurrencia al alojar. |
| DEC-005 | Worker separado para calculos largos | Mantiene la API receptiva y los trabajos trazables. |
| DEC-006 | Excel permanece en paralelo durante la migracion | Permite equivalencia, recuperacion y adopcion gradual. |
| DEC-007 | Importaciones, derivados, operaciones y auditoria separados | Protege las fuentes y explica cada cambio. |
| DEC-008 | No escribir de regreso a Excel inicialmente | Evita sincronizacion bidireccional ambigua. |
| DEC-009 | Lenguaje visual Allin compartido | Conserva identidad y reduce cambios repetidos. |
| DEC-010 | Primer piloto: Preventivos por padron | Prueba consulta, calculo y trabajo operativo en un corte vertical. |
| DEC-011 | Fuentes del piloto como lotes XLSX locales e inmutables bajo `data/local` | Permite trabajar con copias sin modificar los originales ni incorporar datos privados a Git. |
| DEC-012 | Un unico usuario local sin login durante el piloto | Reduce alcance inicial, conservando actor y auditoria para una identidad futura. |
| DEC-013 | El piloto se implemento inicialmente con padron, tipo, fecha, kilometraje y OT obligatorios; observacion opcional | Decision historica sustituida para la siguiente iteracion del formulario por DEC-029. |
| DEC-014 | Estados de MP: borrador, confirmado y anulado | Solo un MP confirmado participa en calculos; las correcciones conservan historia. |
| DEC-015 | Estados de alerta: pendiente, revisada, accion en curso, resuelta y descartada | Separa la alerta generada de la accion humana y evita borrar evidencia. |
| DEC-016 | Clasificacion de codigos se implementa despues del primer corte del piloto de Preventivos | Decision historica: se cumplio al implementar primero consulta, registro de MP y alertas; sustituida para la ampliacion por DEC-030. |
| DEC-017 | Los modelos y sesiones de PostgreSQL se comparten mediante `packages/allin_persistence` | Evita definiciones divergentes entre API y worker sin trasladar reglas de negocio a la persistencia. |
| DEC-018 | El piloto web local se sirve desde el mismo origen que la API y escucha solo en `127.0.0.1`; el worker se ejecuta como proceso separado | Simplifica el arranque, evita CORS permisivo y no expone a la red un piloto sin login. |

### Importacion web confirmada

| ID | Decision | Motivo |
|---|---|---|
| DEC-019 | Actualizacion cotidiana mediante carga de XLSX en la web, revision del worker y confirmacion explicita | Permite actualizar muchas filas sin ingreso manual ni comandos, conservando el formato de las siete fuentes actuales. |
| DEC-020 | Cada Excel cargado es una fotografia completa de esa fuente; los no seleccionados se heredan del ultimo lote | La carga parcial de archivos no implica carga incremental de filas. Evita perder historico al cargar solo un dia. |
| DEC-021 | El lote subido permanece `staged` hasta publicar su calculo en la misma transaccion | Un archivo o calculo fallido no sustituye la ultima version utilizable. Operaciones y auditoria siguen separadas. |

## Detalle preventivo aprobado

| ID | Decision | Motivo |
|---|---|---|
| DEC-022 | Mostrar los trabajos y repuestos del proximo MP por familia, en modo consulta, calculados en `allin_core` y publicados con el estado preventivo | Permite preparar el mantenimiento con cantidades y fuentes trazables sin adelantar la verificacion de ejecucion ni agregar edicion del plan. |

## Recorrido y detalle por repuesto

| ID | Decision | Motivo |
|---|---|---|
| DEC-023 | Simplificar la lista de repuestos del proximo MP y mostrar frecuencia del plan, km desde el ultimo cambio registrado y porcentaje del intervalo recorrido; abrir un detalle con fecha, OT y kilometrajes | Implementada tras el taller aislado y la autorizacion de integracion. Es consulta, no medicion de desgaste fisico ni confirmacion automatica de instalacion. Contrato en `../modules/preventivos/next-maintenance.md`; ninguna cifra ficticia del taller configura la app. |
| DEC-024 | Publicar `component-progress-v1` con el paquete, calculado al corte de fuentes y no al objetivo del proximo MP | Eventos ERP, anulaciones y frecuencias se extraen a `allin_core`. Solo se usa frecuencia del plan familiar; no se sustituye por promedios historicos ni por frecuencia del maestro. Casos ambiguos no producen porcentajes. El estado preventivo existente no cambia. |
| DEC-025 | Perfeccionar vistas en un taller local aislado y trasladar solamente cambios aprobados a la app | El taller usa pocos casos ficticios, sin conexion ni escrituras a la base oficial. Al integrar se validan contratos y paridad. Para esta vista se retiran origen, hashes y formulas de pantalla, conservando trazabilidad interna y avisos necesarios. No se hereda ninguna apertura del taller a la red. |

## Filtros de Preventivos

| ID | Decision | Motivo |
|---|---|---|
| DEC-026 | Estado con seis opciones (Vencido, Proximo, Al dia, Sin plan, Revisar y Sin registro), separado de Proximo MP; ambos de seleccion multiple | Alternativas dentro de cada filtro y combinacion entre filtros. El usuario confirmo expresamente que `Corresponde MP` (0 km restantes) se incluye en Vencido. Es agrupacion para consultar, no cambio del estado calculado. Inoperativos, estados desconocidos y vehiculos aun sin calculo no se reclasifican: siguen visibles sin seleccion de Estado, con busqueda/familia/MP independientes. |
| DEC-027 | El panel permite ordenar todos los resultados por padron, kilometros restantes o prioridad de atencion antes de paginar | El orden por prioridad adapta la practica de Excel a las seis categorias web: Vencido (incluido `Corresponde MP`), Proximo, Revisar, Sin registro, Sin plan y Al dia; los estados no clasificados quedan al final. Dentro de cada grupo se usan km restantes ascendentes y padron. El orden inicial sigue siendo padron ascendente. Es una consulta, no cambia calculos ni registros. |

## Ejecucion del plan al registrar MP

| ID | Decision | Motivo |
|---|---|---|
| DEC-028 | Al registrar un MP, mostrar el plan completo de su familia y MP con todos los elementos realizados por defecto; desmarcar exige observacion | La lista se valida y guarda como operacion trazable contra lote/familia/fila del plan. Los cambios de repuesto realizados en un MP confirmado son evidencia directa para el recorrido del componente; los no realizados, borradores y anulados no lo reinician. Su fecha predeterminada inicial fue sustituida por DEC-029. |
| DEC-029 | El registro de MP guarda la fecha sin pedir kilometraje, propone por defecto el dia anterior, inicia el estado como confirmado y divide visualmente trabajos de repuestos | Implementada. El registro no se bloquea ni inventa kilometraje: espera una lectura importada del mismo dia. Se mantienen padron, MP, fecha, OT y ejecucion. Los trabajos independientes quedan separados; los repuestos se agrupan solo por actividad y tipos identicos, mostrando codigo y componente controlado desde el plan/maestro sin alterar las filas trazables. |

## Gestion de componentes

| ID | Decision | Motivo |
|---|---|---|
| DEC-030 | Incorporar la gestion de Componentes para clasificar codigos, declarar equivalencias y ajustar frecuencias por componente y familia | Implementada inicialmente como pestaña de Preventivos. Permite corregir casos como una salida clasificada en otro componente sin tocar Excel. Su ubicacion visual fue sustituida por DEC-031. |
| DEC-031 | Mostrar Componentes como seccion principal transversal, separada de Preventivos en la navegacion | El usuario necesita encontrar y gestionar componentes como un espacio propio. Sigue dentro de la misma aplicacion y reutiliza la API, base de datos, auditoria y `allin_core`; no crea una aplicacion independiente ni cambia los contratos de calculo. |
| DEC-032 | Mostrar en el detalle las descripciones realmente observadas para el codigo en Salidas ERP, separadas de la referencia del Maestro/Plan | La descripcion ayuda al usuario a clasificar codigos como `NO TOCAR`. Si existen variantes se muestran con cantidad y ultima fecha; si no hay salidas se informa. Son evidencia y no producen una clasificacion automatica. |
| DEC-033 | Mantener la gestion por codigo y agregar un modo complementario por Componente Controlado | El usuario necesita tanto clasificar un codigo individual como administrar el componente completo. El modo agrupado permite editar nombre, sistema y frecuencias, agregar o quitar codigos y guardar el conjunto en una sola transaccion auditada. Quitar un codigo lo deja sin clasificar; no lo borra de las fuentes ni del historial. |

## Primer corte de Ficha

| ID | Decision | Motivo |
|---|---|---|
| DEC-034 | Implementar Ficha inicialmente como consulta por vehiculo, reutilizando identidad, estado preventivo y `component-progress-v2`; incluir solo componentes del plan familiar o con movimiento registrado | Entrega una ficha util sin asignar a cada bus los cientos de componentes del catalogo global ni inventar edicion. El worker publica `vehicle-sheet-v1`; la API y React no recalculan. Vida historica alternativa, overhaul, cumplimiento, engrase y verificacion fisica requieren extraccion y paridad posteriores. |
| DEC-035 | Presentar los componentes de Ficha agrupados en tarjetas por sistema, mostrando primero Vencido, Proximo y Revisar y dejando los demas componentes disponibles al abrir cada sistema | El usuario eligio el concepto visual «Resumen por sistemas» para sustituir la tabla continua. La agrupacion es de presentacion sobre el snapshot publicado: no cambia estados, frecuencias, seleccion de componentes ni calculos. La busqueda y los filtros muestran todos los resultados coincidentes sin ocultarlos tras el resumen. |
| DEC-036 | Agregar a Ficha un modo complementario Por componente, que agrupa el snapshot publicado por Componente Controlado y Sistema y muestra sus padrones | Responde a la consulta transversal «como esta este componente en la flota» sin convertir Componentes en otra aplicacion ni recalcular dentro de HTTP. Reutiliza `vehicle-sheet-v1`; esta primera version muestra estado, frecuencia, recorrido y ultimo registro. Vida historica, proyeccion por dias/fecha y variantes Nuevo/Reparado del perfil legacy quedan pendientes de extraccion y paridad. |
| DEC-037 | Agregar en Ficha Por componente una comparacion de varios componentes criticos y ordenar los padrones por desfase | Es una consulta de solo lectura sobre `vehicle-sheet-v1`. Un padron aparece si al menos uno de los componentes seleccionados esta en una de las situaciones marcadas; inicialmente se marca Vencido. El orden recomendado prioriza cantidad de componentes vencidos, mayor exceso porcentual, mayor exceso en km y padron. Se muestran porcentaje y km para no comparar como equivalentes frecuencias distintas. No se asignan pesos de criticidad ni se guarda todavia una campaña de reparacion. |

## Organizacion de frecuencias de componentes

| ID | Decision | Motivo |
|---|---|---|
| DEC-038 | Organizar Componentes en tres vistas principales: Componentes, Planes por familia y Pendientes; conservar Por componente y Por codigo como modos internos | Reduce la mezcla entre catalogo, regla del plan y limpieza de datos. En esta etapa toda frecuencia se expresa solo en kilometros. Para componentes incluidos en el plan, manda la frecuencia efectiva de componente + familia y se consulta por familia y MP; el codigo identifica la pieza de referencia, pero no crea otra frecuencia. Las familias aceptadas son las familias donde el componente aparece en el plan activo. Las excepciones por codigo y los componentes fuera del plan requieren un contrato posterior y no se inventan en esta implementacion. |
| DEC-039 | En Planes por familia, separar visual y semanticamente la secuencia entre MPs, los MPs extraordinarios y los intervalos propios de componentes | Un intervalo como 15 000 km en `PlanSecuencia` significa recorrido desde el MP actual hasta el siguiente, no frecuencia de repeticion del MP seleccionado ni vida de cada codigo. La vista muestra primero el ciclo ordinario, luego los MP extraordinarios con su kilometraje objetivo y, al consultar un MP, separa las actividades alineadas con la secuencia de los controles cuya frecuencia efectiva es distinta. La programacion extraordinaria fue actualizada por DEC-043: ya no depende de sustituir un MP base. Esta clasificacion se resuelve en `allin_core` y no crea reglas por codigo. |
| DEC-040 | Permitir editar en la web el kilometraje de cada tramo de la secuencia familiar sin modificar Excel | El valor importado permanece como referencia inmutable. La app guarda una correccion operativa versionada por familia y transicion MP actual -> MP siguiente, exige motivo, registra auditoria y solicita al worker un recalculo. La pantalla distingue valor vigente y original y permite restaurar el original sin borrar historia. |
| DEC-041 | Tratar como cambio una actividad que tenga simultaneamente los tipos `CAMBIO` e `INSPECCION` | Todo cambio presupone una inspeccion previa. En la interfaz la fila aparece una sola vez bajo cambios; no se duplica como componente por revisar ni se suma en ambas categorias. Las revisiones independientes quedan reservadas para actividades sin tipo `CAMBIO`. El nucleo ya aplica esta precedencia al construir el paquete. |
| DEC-042 | Organizar el contenido del MP seleccionado por actividades, con cambios primero y revisiones despues | Cada fila principal representa la actividad exacta del plan. Dentro de cada bloque las actividades se ordenan de mayor a menor cantidad de componentes asociados y, en empate, alfabeticamente. Si tiene un solo componente, actividad y componente se muestran en dos bloques dentro de una misma fila compacta que abre su ficha; solamente las actividades con varios componentes son desplegables. Los componentes conservan sus codigos de referencia y la frecuencia efectiva como dato secundario. Los MP se eligen exclusivamente mediante los nodos del ciclo ordinario y las tarjetas extraordinarias superiores: no se duplica una lista inferior ni se presenta `MP0` como seleccion. Las actividades `CAMBIO + INSPECCION` obedecen DEC-041 y aparecen solo en Cambios; `ENGRASE` u otros tipos se conservan en un tercer bloque para no ocultar datos. El rol de la actividad lo determina `allin_core`, no React. |
| DEC-043 | Programar los MP extraordinarios directamente por kilometraje acumulado y tolerancia, con prioridad sobre el ciclo ordinario | `preventive-status-v2` busca el hito extraordinario mas reciente que ya entro en tolerancia o fue superado, sin depender del ultimo MP1-MP4. Si dos MP coinciden en el mismo hito, prima el de numero mayor. Un extraordinario confirmado establece un punto de control y no vuelve a encolar hitos anteriores; el ciclo ordinario continua desde el ultimo MP ordinario registrado. Esta diferencia frente a `preventive-status-v1` es intencional y requiere una nueva linea de paridad. |
| DEC-044 | Usar como descripcion principal de un codigo la variante mas frecuente observada en Salidas ERP | En Pendientes y Por codigo se muestra primero la descripcion con mas movimientos; en empate prima la mas reciente. La referencia del Maestro/Plan permanece separada. El detalle conserva todas las variantes, conteos y fechas. La evidencia ayuda a la clasificacion humana, pero nunca clasifica automaticamente. |
| DEC-045 | Administrar los componentes fuera del plan mediante una frecuencia base y tres opciones combinables: variar por codigo, variar por familia y restringir que codigos son validos para cada familia | Mantiene simple el caso normal y permite representar excepciones reales sin convertir cada codigo en otro componente. Si se activan variacion por codigo y por familia, la excepcion se identifica por la combinacion exacta codigo + familia. Una excepcion ausente usa la frecuencia base. Una combinacion codigo-familia declarada incompatible queda en Revisar y no recibe una frecuencia ficticia. Los componentes incluidos en un plan siguen obedeciendo la frecuencia del plan. La operacion se guarda, versiona y audita en la app; no modifica Excel. Ficha publica esta ampliacion como `vehicle-sheet-v2`. |
| DEC-046 | Inicializar desde el Maestro las frecuencias base de componentes fuera del plan solo cuando todos sus codigos actuales tienen una unica frecuencia positiva y sin conflicto | Si todos los codigos coinciden, ese valor se guarda como frecuencia base. Si difieren, el valor mas repetido es la base; un empate usa el menor kilometraje como criterio conservador y los demas valores se conservan como excepciones por codigo. Si falta una frecuencia o un codigo tiene valores contradictorios, no se propone nada y el componente queda pendiente. La carga no sobrescribe politicas existentes, se audita y solicita un unico recalculo al worker; no modifica Excel. |
| DEC-047 | Implementar el primer corte de Analisis General como consulta de salidas ERP netas y clasificadas | Reutiliza la conciliacion de anulaciones y la clasificacion efectiva de `allin_core`; el worker publica hechos derivados por lote y calculo. La pantalla filtra por fechas, familia, sistema, componente y padron, muestra indicadores, evolucion mensual y un ranking configurable por Componente, Sistema, Familia o Padron y por salidas, cantidad o costo. Cantidad se advierte como suma de unidades posiblemente distintas; costo es referencial, informa faltantes y no es costo contable. Los codigos sin clasificar quedan fuera hasta corregirse. Analisis por Componente y Salidas Repetidas siguen pendientes. |
| DEC-048 | Implementar Salidas Repetidas con prioridades mutuamente excluyentes y cupos editables por Componente Controlado + familia | Primero separa eventos con varios codigos o condicion no resuelta. Luego aplica una politica kilometral explicita; finalmente, a componentes normales les aplica 60 dias y mediana de cantidad con minimo 10 eventos por familia o respaldo de flota. Los cupos de unidades instaladas definen unidad exacta, cantidad, ventana y tolerancia. DEC-051 sustituye el cupo manual de liquidos por una referencia historica familiar. No se convierten unidades, un total igual al limite no excede y el borde exacto de la ventana queda fuera. Los episodios se publican en el worker y las configuraciones se versionan y auditan en PostgreSQL. |
| DEC-049 | Implementar el primer corte de Analisis por componente como consulta de las salidas netas publicadas, identificando cada componente por Componente Controlado + Sistema | La vista permite entender consumo, codigos ERP, padrones y familias sin volver a interpretar movimientos en React. Las cantidades se separan por unidad; no se presenta una suma mezclada. Incluye filtros, evolucion mensual, ranking por padron/familia/codigo y hasta 40 salidas recientes con descripcion ERP. No migra todavia la vida historica, proyecciones ni las alertas heuristicamente calculadas por el Excel legacy. |
| DEC-050 | Mantener una sola frecuencia vigente para cada Componente Controlado + familia incluido en el plan | El worker inicializa `operation_component_frequencies` una sola vez con los valores positivos y no contradictorios del plan importado. Desde entonces la app es la autoridad: nuevas importaciones no reemplazan la frecuencia vigente. Las pantallas y los calculos usan solo ese valor; los codigos asociados no crean otra frecuencia. Historicamente cada edicion exigia motivo; DEC-053 reemplaza solo ese requisito. Se conservan actor, fecha, valor anterior, valor nuevo y version en auditoria. Los casos sin valor unico permanecen en Revisar. La migracion `0013_frecuencia_jsonb` tambien alinea `codes`, `issues` y `events` de salidas repetidas con JSONB. |
| DEC-051 | Calcular el limite habitual de liquidos desde el historial de la familia | Los codigos se agrupan por Componente Controlado y se evalua cada padron sin mezclar familias. Para cada salida se acumula el mismo liquido y unidad en los 15.000 km anteriores; el borde exacto queda fuera. La mediana de por lo menos 10 acumulados familiares define el consumo habitual y se agrega un margen editable, inicialmente 20 %. Solo `total > limite` abre o prolonga un episodio de revision. Preventivos, correctivos y rellenos cuentan igual. No se convierten unidades; faltantes, unidades distintas o historia insuficiente quedan en Revisar. La cantidad manual anterior deja de gobernar a los liquidos y permanece solamente en auditoria. |
| DEC-052 | Clasificar explicitamente el analisis de salidas en liquidos, unidades instaladas y componentes normales | Una politica `liquid` activa la referencia historica de DEC-051; una politica `installed_units` activa un cupo fijo por kilometraje; la ausencia de politica usa la regla normal de 60 dias. En el grupo normal, cada evento se une al episodio si esta a 60 dias o menos del anterior, por lo que la cadena completa puede abarcar mas tiempo. La pertenencia se guarda por Componente Controlado + familia en la app y no se infiere por nombres dentro del calculo. Los cupos provisionales permanecen identificados como pendientes de validacion fisica, sin impedir el funcionamiento. |
| DEC-053 | Dejar de exigir un motivo escrito al editar componentes y sus frecuencias | En los editores por componente y por codigo el motivo es opcional en el contrato y no aparece en la interfaz. La auditoria conserva actor, fecha, valores anteriores y nuevos y version. La correccion del recorrido entre MP y las reversiones conservan sus requisitos propios. El resumen lateral del editor agrupado se retira para evitar que tape el formulario; sus cifras utiles quedan junto a los datos del componente. |
| DEC-054 | Registrar sustitutos compatibles por codigo principal del plan, separados de la clasificacion general | Planes por familia muestra un codigo principal por fila activa del plan y propone inicialmente como sustitutos los demas codigos del mismo componente efectivo. Una lista editada, incluso vacia, prevalece para ese principal en todas las familias donde aparezca. Las altas y bajas se versionan y auditan en `operation_plan_code_substitutions`, sin mover clasificaciones ni cambiar fuentes. Por ahora el registro es de consulta y edicion; su aplicacion automatica en calculos o ejecuciones queda pendiente de contrato. Sustituye la presentacion de detalle extenso de DEC-042. |
| DEC-055 | Sustituir la deteccion de Salidas Repetidas por vida de codigo, capacidad instalada y comparacion entre buses | `repeated-outputs-v3` reemplaza DEC-048, DEC-051 y DEC-052 en los umbrales y la agrupacion de casos. Piezas ordinarias: 20 dias o menos o vida del codigo anterior inferior a 75 %, con severidad Critico <20 %, Alto <40 %, Medio <75 % y Revisar si solo aplican dias. Varios codigos de la misma OT se evaluan por separado. Unidades instaladas: cupo estricto en ventana de frecuencia y Salida cercana cuando dos salidas validas estan a 20 dias o menos sin excederlo. Liquidos: total en los 15.000 km anteriores comparado con un valor por cada uno de al menos 10 otros buses validos de la familia o, en su defecto, de la flota; al alcanzar el 120 % se publica un caso por OT. No se escriben los Excel. |
| DEC-056 | Adoptar Inicio como selector de modulos y espacios con navegacion local y rutas bajo `/app` | Implementada a solicitud del usuario sobre la auditoria de arquitectura de informacion. Mantiene los cinco modulos principales y Componentes transversal. Las rutas reflejan vista y entidad; los filtros de consulta son reproducibles por URL y se recuerda la ultima consulta por vista durante la sesion. FastAPI sirve enlaces de interfaz sin ocultar errores API o de archivos. La seleccion de un componente conserva componente y sistema. No cambia reglas, fuentes, operaciones auditadas ni Excel. Contrato en `../reference/navigation.md`. |
| DEC-057 | Agregar Vida historica como cuarta consulta de Analisis, publicada por el worker | Autorizada al aprobar el mockup e indicar implementacion. `historical-life-v1` conserva intervalos ERP consecutivos y calcula medianas exactas por condicion y scopes global/familia/codigo/familia+codigo. Atribuye cada intervalo al evento inicial, informa muestra insuficiente y exclusiones, compara con la frecuencia vigente y conserva OT/km de ambos extremos. Global admite eventos mixtos sin codigo unico, que no alimentan scopes de codigo. No cambia frecuencias ni reglas de Ficha/Preventivos. Los criterios de calidad mas conservadores y limites de equivalencia estan en `../reference/excel-equivalence.md`. Persistencia mediante `0017_vida_historica`; detalle ligado al calculo publicado original. |
| DEC-058 | Clasificar como Reparado los codigos `.R/.U` y los eventos que contengan al menos uno; asumir Nuevo para cualquier otro codigo presente | Solicitud expresa del usuario: reemplaza la condicion General/Mixto y la exclusion por sufijo desconocido de DEC-057. `erp-condition-v2` comparte la regla en movimientos, eventos e historial. Se conservan codigos y advertencias multicodigo; no se atribuye arbitrariamente vida individual ni se alteran frecuencias, anulaciones o cantidades minimas. Publicacion como `historical-life-v2`, `analysis-general-v2`, `analysis-component-v2`, `repeated-outputs-v4`, `component-progress-v3` y `vehicle-sheet-v3`. Los resultados anteriores son inmutables; las nuevas condiciones aparecen mediante recalculo. Ausencia real de codigo sigue siendo problema de datos. Diferencia funcional aprobada respecto del generador congelado. |
| DEC-059 | Mostrar estadisticas de liquidos como intervalo historico entre salidas, incluyendo rellenos | Solicitud aprobada por el usuario: sustituye la exclusion total de liquidos de DEC-057. `historical-life-v3` usa salidas netas directas sin cantidad minima de cambio para familias con politica liquid. Excluye solamente kilometrajes faltantes/invalidos o sin avance positivo; conserva limites consecutivos y no duplica multicodigos. Publica medianas exactas por familia/codigo/condicion, muestra y padrones, con `metric_kind` por alcance. No mide vida fisica ni consumo y mantiene el minimo de cuatro intervalos, las frecuencias vigentes, las exclusiones installed_units y los eventos operativos de piezas. Resultados anteriores inmutables; nueva publicacion mediante recalculo. |
| DEC-060 | Agregar Salida de liquido por recorrido por unidad original, familia y codigo | Solicitud aprobada por el usuario. `historical-life-v4` suma cantidad neta de la primera salida y km del intervalo completo valido, y publica `sum(cantidad)/sum(km)*1000`, con totales, muestra y buses. No promedia tasas ni convierte unidades. Liquidos concilian anulaciones por unidad; anulacion sin unidad deja cantidades afectadas fuera de la tasa con evidencia de incertidumbre. Falta de cantidad/unidad no elimina intervalos de la mediana. Mantiene minimo de muestras, atribucion inicial, eventos abiertos fuera, no duplicacion multicodigo y frecuencias vigentes. Son salidas de almacen, no consumo real. Amplia payloads JSONB sin cambio de esquema; publicaciones anteriores inmutables. |
| DEC-061 | Normalizar Salida de liquido por recorrido a 15.000 km | Solicitud expresa del usuario. `historical-life-v5` publica `rate_per_15000_km = sum(cantidad)/sum(km)*15000` desde los totales originales, por unidad y con las mismas muestras, exclusiones y atribucion de DEC-060. Resumen y desglose usan la nueva base. Sustituye la base de 1.000 km; mantiene publicaciones anteriores inmutables y requiere recalculo del worker. Sin cambio de esquema. |
| DEC-062 | Incorporar ficha tecnica por padron y compatibilidades explicitas por codigo | Aprobado por el usuario al solicitar la implementacion del plan. Las correcciones tecnicas de la app prevalecen sobre Excel; alternativas OR con condiciones AND y valores explicitos. Solo se inicializan aceites: 15W40 para FPT, 10W40 para las otras marcas actuales declaradas y No aplica en electricos. La familia conserva planes/frecuencias. Publicacion independiente `component-compatibility-v1`; sin bloqueos de MP ni reinterpretacion historica. Contrato en [ficha tecnica y compatibilidad](../modules/technical-compatibility.md). |

## Trabajo operativo pendiente

- Clasificar progresivamente los codigos que aun no tienen Componente Controlado, usando siempre
  la descripcion observada en Salidas ERP como evidencia y sin clasificacion automatica.
- Validar fisicamente por familia los cupos de unidades instaladas que estan marcados como
  provisionales. Esto ajusta datos operativos; no cambia el contrato del calculo.
- Continuar comprobando paridad con Excel para cada lote y contrato; la carga web de bases
  completas ya existe, mientras que una importacion incremental de filas sigue sin contrato.

## DEC-063: variantes con nombre y uso heredado (2026-10-20)

A solicitud del usuario para acercar Componentes a la maqueta aprobada, persistir
componente > variante > codigos. Cada variante comparte una regla; cada codigo elige
herencia o excepcion propia. No se infieren asociaciones desde descripciones ni desde
igualdad de reglas. Las exclusiones conservan su alcance componente/sistema. Las
frecuencias y planes conservan sus contratos actuales. Migracion 0020; el evaluador
`component-compatibility-v2` resuelve y congela la variante con su version en cada
publicacion independiente. Renombrar conserva identidades. La organizacion inicial
se limita a los aceites ya autorizados y sin editar, con revision privada e idempotencia.

## DEC-064: disponibilidad por codigo ERP (2026-10-20)

El usuario solicita poder marcar un codigo como Inactivo. Guardar el estado por codigo
exacto, separado de clasificacion, variantes, equivalencias y compatibilidad. Activo
por defecto; Dejar de usar y Reactivar son reversibles y auditados con control de
version. Migracion 0021. La importacion no sustituye este estado. Los nuevos selectores
operativos omiten inactivos; los detalles y planes conservan las referencias marcadas.
No se modifican frecuencias, planes ni resultados historicos ni se solicitan recalculos.

## DEC-065: catalogo incluye codigos exclusivos de Salidas (2026-10-20)

A solicitud del usuario, incluir todos los codigos no vacios de Salidas del lote
publicado en la union del catalogo de Componentes. Los nuevos quedan Sin clasificar;
los conocidos conservan clasificacion y estado. Se reutilizan fuentes importadas,
normalizacion del nucleo y operaciones existentes. Una consulta de identidades
JSON distintas evita cargar el ERP completo en HTTP; no hay nuevas filas de Maestro,
clasificaciones inferidas ni cambio de esquema. La misma union se usa en gestion y
compatibilidad. El lote publicado determina la vigencia y la clave de cache.

## DEC-066: palabras clave como sugerencias, no clasificaciones (2026-10-20)

El usuario solicita patrones como *10*w*40* por variante. Persistirlos y auditarlos
separados de la compatibilidad, con version propia (0022). Comodines Excel y busqueda
sin distinguir mayusculas sobre descripciones ERP/Maestro. Solo codigos activos Sin
clasificar; evidencia por patron y aviso de coincidencias multiples. No hay asignacion
ni cambio de frecuencia automatico. La accion Asociar es explicita y atomica, asigna
componente/sistema y herencia, conserva el resto del componente y verifica versiones,
estado y lote publicado. Los patrones se reutilizan en nuevas importaciones.

## DEC-067: mesa de Componentes basada en el HTML aprobado (2026-10-22)

El usuario autoriza trasladar a la app la distribucion, menus y edicion del HTML v7,
conservando los colores de Allin. Sustituye el alcance anterior limitado al prototipo.
Sin clasificar concentra sugerencias de componente y variantes; clasificar siempre es
explicito, con arrastre o boton. Los codigos fuera de uso permanecen visibles y el check
individual representa su disponibilidad, sin seleccion multiple. Eliminar una variante
devuelve sus codigos al componente, conservando excepciones propias y auditoria.

La frecuencia actual tiene precedencia codigo > variante > componente. Las frecuencias
anteriores por familia se conservan como respaldo hasta definir la nueva configuracion;
si difieren, la interfaz permite consultarlas y no inventa un valor comun. Los planes,
secuencias de MP y publicaciones historicas conservan sus contratos. El worker aplica
los nuevos valores al progreso actual y a los criterios actuales de salidas repetidas,
con trazabilidad de version. Consumo configura un control general por componente;
las politicas anteriores se conservan hasta guardar explicitamente ese control.

Migracion 0023: ajustes operativos con FK al sujeto estable de compatibilidad y actor,
version, auditoria, palabras clave generales, descartes, frecuencias y control de consumo.
La compatibilidad general es heredable sin materializar una politica por cada codigo;
variante o declaracion propia prevalecen. Electrico es una opcion explicita junto a los
motores, mediante combustible ELECTRICO: sustituye la exclusion automatica inicial de
DEC-062. Su normalizacion tiene revision privada y aplicacion idempotente separada.
Los cambios de reglas solicitan al worker solo las publicaciones correspondientes;
los cambios de palabras clave y descartes no recalculan mantenimientos.

## DEC-068: consultas preparadas y reutilización verificable (2026-10-22)

Se aprueba la optimización de los 28 hallazgos conservando diseño, reglas, históricos
y auditoría. Componentes separa configuración/bandeja; Ficha publica índices; Proyección
pagina y fija publicación. El worker conserva entradas consistentes, artefactos tipados,
referencias de productos y todos los disparadores de trabajos agrupados. La compatibilidad
nueva comparte evidencia inmutable. Ver [decisión completa](068-performance-publications.md).

## DEC-069: mínimo de cambio por código ERP

Consumo permite corregir el mínimo de Maestro por código exacto y restaurar Excel,
con unidad visible, versión, auditoría y recálculo preventivo. No modifica el control
de salidas repetidas ni introduce herencia. Ver [decisión completa](069-minimum-change-quantity.md).

## DEC-070: mínimos con herencia de componente, variante y código

La cantidad mínima adopta la estructura de Frecuencias: general, variantes y excepciones
por código. 0029 agrega ajustes por sujeto estable sin transformar valores existentes.
Amplía DEC-069. Ver [decisión completa](070-minimum-change-hierarchy.md).

El alcance vigente es el [mínimo por componente de DEC-090](090-component-change-minimum.md).

## DEC-071: excepciones técnicas de frecuencia por variante

Productos y uso administra la estructura; Frecuencias presenta general, variantes y
excepciones técnicas sin subvariantes. Migración 0030 y progreso por padrón v5. Ver
[decisión completa](071-technical-frequency-exceptions.md).

## Decisiones futuras de identidad y alojamiento

DEC-072 aprueba servidor Windows nativo de oficina, cuentas locales, paquetes
offline y datos separados, capturas diarias verificadas, respaldo cifrado y
actualizaciones por versiones. Ver [decision completa](072-oficina-windows.md).

| ID | Pregunta | Estado |
|---|---|---|
| PEN-004 | Que identidad corporativa se usara online | OIDC futuro; oficina usa cuentas locales segun DEC-072. |
| PEN-005 | Que proveedor alojara la aplicacion | Resuelto para esta entrega: PC de oficina, sin proveedor externo (DEC-072). |

## Como modificar este documento

- Agregar una nueva decision cuando cambie arquitectura, contratos o responsabilidades.
- No registrar preferencias temporales, errores ya resueltos o cifras del dia.

DEC-074 añade [Alertas severas transversales](074-severe-alerts.md) con cuatro tipos,
umbrales versionados, referencias prospectivas y atención independiente del cálculo.

DEC-075 fija [comodines de texto en todos los buscadores](075-text-search-wildcards.md),
incluidas las vistas futuras; conserva búsquedas sin comodines, filtros exactos y paginación.

DEC-076 retira [excepciones de frecuencia por familia](076-retire-family-frequency-exceptions.md),
con respaldo privado y auditoría; sustituye esa capa de DEC-073, conservando los demás niveles.

DEC-077 hace la [clasificación del catálogo independiente de las actividades MP](077-catalog-classification-independent-of-mp.md),
eliminando el aviso por diferencias de texto y conservando los conflictos reales.

DEC-078 hace la [frecuencia opcional en Catálogo sin exigencia por MP](078-catalog-frequency-optional.md),
con ausencia explícita y revisión de reglas de frecuencia realmente configuradas.

DEC-079 fija [Estado de piezas sobre una publicación elegida](079-fleet-parts-published-view.md),
con búsqueda por código, evidencia compartida y retorno a la consulta original.

DEC-080 organiza la [ficha canónica del bus en Flota](080-canonical-fleet-vehicle.md),
con resumen, historial paginado, fuentes diferenciadas y el editor técnico existente.

DEC-081 unifica [Programación y Demanda de repuestos](081-projection-compatible-history.md)
y selecciona el producto proyectado por la última salida `.N` activa y compatible con
el padrón destinatario, primero en su historial y luego en el de la flota.

DEC-082 incorpora el [Panel de análisis con distribución local](082-local-analysis-dashboard.md),
publicación fija, componente/sistema exactos y compatibilidad de consultas anteriores.

DEC-083 establece la [interfaz reorganizada definitiva y lecturas acotadas](083-definitive-interface-and-read-efficiency.md):
retirada de la presentación clásica, adaptación de enlaces y un único sondeo de publicaciones.

DEC-084 amplía el [catálogo y los alcances de filtros del panel](084-dashboard-catalog-and-filter-scopes.md):
24 tarjetas, contexto global de flota y filtros locales explícitos; período, corte y horizonte separados.

DEC-087 incorpora [Stock y cobertura](087-stock-coverage.md): captura y demanda
fijadas, consolidación conservadora y alternativas compatibles sin asignación.

DEC-089 separa [seguimiento del componente y uso del código](089-component-tracking-and-output-history.md):
todas las salidas netas consultables y cambios históricos sin el filtro heredado por fila.

DEC-091 incorpora [edición del plan desde la ficha y excepciones de frecuencia general](091-component-plan-and-general-frequency.md).

DEC-092 [trata los días sin kilometraje como 0 km para el cálculo de Consumo de líquidos](092-liquid-missing-km.md).
