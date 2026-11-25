# Piloto Preventivos por padron

## Objetivo

Construir el primer corte operativo de appAllin: importar copias locales de las fuentes, consultar el estado preventivo por padron, registrar MP y gestionar alertas sin modificar Excel.

## Fuentes

Cada importacion usa un directorio inmutable bajo `data/local/sources/batches/<ID_LOTE>` con estos archivos:

- `BD_Flota_Allin.xlsx`
- `BD_Kilometraje_Allin.xlsx`
- `BD_SalidasERP.xlsx`
- `BD_Maestro_Componentes.xlsx`
- `BD_Plan_Componentes_Familia.xlsx`
- `BD_Historico_Preventivo_Allin.xlsx`
- `Parametros.xlsx`

La preparacion del lote copia, no mueve, los originales; valida nombres y SHA-256. Los XLSX no se agregan a Git, no se modifican y no se consultan desde cada pantalla. El worker los importa a PostgreSQL y publica una version solo si el lote completo es valido.

## Usuario inicial

El piloto tiene un unico actor local con acceso completo y sin pantalla de login. Toda escritura conserva su identificador, fecha, valores anteriores y nuevos. La ausencia de login no elimina la auditoria ni condiciona la identidad futura.

## Registro de MP

Campos obligatorios:

- padron;
- tipo de MP;
- fecha;
- orden de trabajo.

La observacion es opcional. Los estados son `BORRADOR`, `CONFIRMADO` y `ANULADO`. Solo `CONFIRMADO` participa en calculos. Un registro confirmado no se elimina: se corrige o anula con trazabilidad.

La fecha del formulario se propone con el dia calendario anterior y puede corregirse. El estado inicia Confirmado. No se solicita kilometraje: se guarda la fecha y el calculo espera una lectura importada de ese mismo dia. Elegido el padron, el tipo de MP se limita a los MP activos de su familia y se carga la lista completa, separando trabajos independientes de repuestos agrupados por actividad exacta. Cada repuesto muestra codigo y componente controlado asociado. Todos aparecen realizados; desmarcar uno abre una observacion obligatoria. La API vuelve a construir el plan desde el lote vigente, exige exactamente sus filas y guarda una fotografia operativa. El historial resume las excepciones.

## MP extraordinarios

Desde `preventive-status-v2`, MP5, MP6 y siguientes se programan por el kilometraje acumulado
frente a su objetivo y tolerancia, aunque el ultimo mantenimiento ordinario haya sido MP1,
MP2 o MP3. Tienen prioridad mientras corresponden. Si varios hitos quedaron atras, se muestra
el mas reciente; si coinciden, prima el MP de numero mayor. Registrar un extraordinario crea
un punto de control que cubre hitos anteriores. El ciclo ordinario no se reinicia: continua
desde el ultimo MP1-MP4 registrado. Ver DEC-043.

Desde `preventive-status-v4`, el indicador de un MP extraordinario vencido en
Programación y Ficha muestra los km recorridos desde el último MP registrado.
Usa la misma regla de kilometraje del último MP que el ciclo ordinario. El detalle
identifica el hito del plan y la consulta conserva la fecha en que se alcanzó.

Un cambio de repuesto realizado solo afecta el recorrido por componente cuando el MP esta confirmado y existe lectura importada en la fecha del mantenimiento. Confirmarlo no inventa kilometraje: si esa lectura falta, el registro espera una importacion posterior.

Los datos importados y los MP registrados por la app permanecen separados. Para calcular Preventivos se construye una vista efectiva con el historico importado mas los MP confirmados de la app.

## Alertas

Los estados operativos son `PENDIENTE`, `REVISADA`, `ACCION_EN_CURSO`, `RESUELTA` y `DESCARTADA`. Descartar requiere motivo.

La alerta calculada es inmutable respecto de la version que la genero. Las revisiones, comentarios y acciones humanas se registran por separado. Un recalculo no borra la historia de atencion.

## Alcance funcional acordado para el piloto

El objetivo completo del piloto incluye las capacidades siguientes. La lista no indica que
todas esten terminadas; el estado implementado se resume mas abajo.

- historial de importaciones;
- Resumen Preventivos;
- busqueda y detalle por padron;
- proximo MP, kilometraje, cumplimiento, engrase y alertas;
- registro, confirmacion y anulacion de MP;
- revision y resolucion de alertas;
- auditoria;
- paridad contra Excel.

Fuera del alcance inicial, aunque algunas capacidades se agregaron despues mediante
decisiones posteriores (ver [registro de decisiones](../../decisions/README.md)):

- escritura de regreso a Excel;
- clasificacion de codigos;
- edicion de planes y maestros;
- multiples usuarios y permisos;
- identidad corporativa y hosting;
- migracion completa de Ficha, Analisis y Proyeccion.

## Criterios de aceptacion

- Un lote incompleto o invalido no reemplaza la ultima version valida.
- Los resultados del resumen se reconcilian contra Excel con las mismas fuentes y fecha de corte.
- Un MP confirmado actualiza el estado preventivo mediante un trabajo trazable del worker.
- Cada escritura conserva actor, fecha y cambios.
- Resolver o descartar una alerta no elimina la evidencia que la origino.
- Ningun flujo modifica los XLSX originales, sus copias o los XLSM publicados.

## Implementado en el primer corte tecnico

- Migracion inicial de PostgreSQL con tablas separadas para importaciones, datos normalizados, operaciones, resultados derivados y auditoria.
- Worker que verifica el manifiesto y SHA-256 antes de leer los diez origenes logicos de los siete XLSX.
- Publicacion transaccional: un lote solo queda disponible para consultas cuando termina completo.
- Normalizacion consultable de flota, kilometraje e historico preventivo; las filas completas de cada tabla se conservan con alias y numero de fila de origen.
- API para historial de lotes, busqueda y detalle por padron, registro y cambio de estado de MP y acciones sobre alertas calculadas.
- Concurrencia optimista por version y auditoria del actor local para los MP.
- Lista de ejecucion por MP separada, versionada contra el lote y validada por fila del plan.
- Calculo versionado de ultimo MP, siguiente MP, intervalo, kilometraje objetivo, kilometros restantes y estado preventivo, extraido a `allin_core`.
- Vista efectiva que combina el historico importado con los MP confirmados en la app, sin escribir en Excel.
- Casos de alerta estables, ocurrencias inmutables por recalculo y acciones humanas separadas.
- Cola persistente de recalculo para que confirmar o anular un MP no ejecute trabajo prolongado dentro de la peticion web.
- Comparador reproducible contra la hoja tecnica `Preventivo`, con 309 padrones y cero diferencias en los 14 campos del contrato base.

- Primera interfaz React para busqueda paginada por padron/placa, filtros exactos, detalle y procedencia de datos, registro/confirmacion/anulacion de MP y seguimiento de alertas.
- Worker continuo con cola persistente, recuperacion de trabajos interrumpidos y estado de recalculo visible.
- Arranque unico de web, API y worker; pruebas de escritura con datos sinteticos y prueba real de consulta sin escrituras.

Todavia no se han migrado cumplimiento completo, el ciclo de engrase ni la verificacion
fisica de componentes. La interfaz es un corte operativo parcial. Esos resultados se
extraeran de manera incremental a `allin_core` y se compararan contra Excel antes de
presentarlos como equivalentes.

El detalle del proximo MP ya muestra repuestos, cantidades especificas y otros trabajos del plan. Se publica junto al estado preventivo y conserva trazabilidad. Ver `next-maintenance.md`; no equivale a verificar ejecucion.
