# Detalle del proximo MP

## Alcance aprobado

El usuario aprobo mostrar los trabajos y repuestos del proximo mantenimiento por vehiculo y posteriormente integrar el recorrido y ultimo cambio por componente. No se implementan cumplimiento del ultimo MP, verificacion fisica de instalacion, recomendaciones que alteren el paquete ni control del ciclo de engrase. La importacion incremental diaria queda para otra etapa.

DEC-023 fue integrada el 4 de septiembre de 2026, tras trabajar la vista con datos ficticios en un taller local aislado. Esta integracion usa exclusivamente las fuentes reales ya importadas. Ver `interface.md` y las reglas de recorrido abajo.

En el detalle del padron, antes del historial:

- **Repuestos**: nombre corto, codigo, cantidad/unidad, frecuencia del plan, km desde el ultimo cambio y porcentaje. Incluye referencias pendientes sin asignarles datos ficticios.
- Abrir una pieza muestra frecuencia, recorrido, porcentaje, restante/exceso, fecha y OT del ultimo registro, kilometrajes, cantidad/unidad y corte. Se conserva el aviso breve de que no mide desgaste fisico; no aparece al pie de la lista.
- **Inspecciones y otros trabajos**: actividades desplegables y piezas relacionadas con nombre/codigo, sin cantidades ni marcas de ejecucion en esta vista de consulta. El formulario Registrar MP contiene la lista operativa separada. Si hay ENGRASE se presenta como trabajo programado, no como calculo de su ciclo.
- No hay bloques de origen, actividad extensa, ecuaciones, hashes ni filas tecnicas en esta vista. Lote, calculo, versiones, archivos, tablas y filas permanecen en el resultado persistido/API. Los avisos relevantes de actividad mixta, ambiguedad o contradiccion se muestran al abrir la pieza.

Sin MP calculado o sin plan se explica la ausencia. No se asume el plan de otra familia ni se agregan campos editables. Todo es consulta.

## Contrato

La seleccion de cambios procede de `build_preventive_tracking`, `parse_mp_list` y `plan_quantity_for_mp` del generador fotografiado en legacy.

- Familia normalizada, `ACTIVO_PLAN` activo y MP incluido explicitamente en `MP_APLICA`. Un MP mayor no incluye automaticamente los anteriores.
- `CANTIDAD_POR_MP` tiene prioridad sobre `CANTIDAD` para el MP seleccionado; hasta seis decimales.
- El plan manda: un repuesto sigue visible aunque este inactivo en el maestro; esa inactividad no produce advertencias.
- Descripcion del plan antes que la del maestro. Seleccion estable de maestro activo/completo, como legacy.
- Clasificacion ambigua: conservar codigo, no asignar un componente contradictorio y mostrar un aviso.
- No agrupar ni sumar filas repetidas del plan; cada una mantiene su procedencia.
- El paquete comparable con `Seguimiento Padron` incluye CAMBIO con codigo valido. Otros trabajos y codigos pendientes son una exposicion adicional separada de filas del plan.
- Cantidad ausente es `null`. Una cantidad ilegible o no finita se muestra pendiente, no como un cero aparente: diferencia explicita de presentacion de calidad respecto del fallback legacy. No se modifica el calculo preventivo ni se declara paridad para entradas invalidas.

## Implementacion

- `packages/allin_core/src/allin_core/maintenance_package.py`: catalogo y seleccion reutilizables, sin HTTP, SQL ni Excel COM.
- El worker carga una vez PlanComponentes/Maestro del lote y publica el detalle con el calculo preventivo.
- Alembic `0004_paquete_proximo_mp`: JSONB nullable `derived_preventive_status.next_maintenance_package`. Los calculos antiguos quedan inmutables con `null`; una nueva ejecucion genera el detalle.
- `PadronDetail.next_maintenance_package` devuelve el detalle del mismo calculo publicado que el estado del vehiculo. La API y React no reconstruyen las reglas.
- Version del paquete `maintenance-package-v1`; `preventive-status-v2` conserva la regla
  de MP extraordinarios de DEC-043. El worker publica ahora `preventive-status-v3`, que
  limita el corte a la última fecha común con al menos 20 registros de Salidas y
  Kilometraje; un `FECHA_CORTE` manual anterior se conserva.

## Recorrido al corte: `component-progress-v3`

- `erp_events.py` extrae del generador congelado conciliacion de anulaciones, agrupacion por fecha/OT/padron/codigo/descripcion, cantidad minima, expansion de grupos y precedencia directa sobre heredada. DEC-058 actualiza la condicion compartida: `.R/.U` Reparado; cualquier otro codigo presente Nuevo; prevalece Reparado en multicodigo. No importa legacy durante ejecucion productiva.
- `component_progress.py` selecciona eventos y calcula el nuevo indicador. Solo considera movimientos hasta el corte de Parametros (o la fecha actual segun el contrato existente). Anulaciones posteriores al corte no reescriben ese corte. Cantidades no finitas detienen la publicacion, conservando la anterior.
- Los km de entrada son recorridos diarios, no odometros absolutos: se acumulan en orden fecha/fila. El km al cambio usa el ultimo acumulado en o antes de su fecha, como Excel; el km al corte usa la misma serie hasta el corte. Se informa la ultima fecha de lectura si es anterior al corte.
- Frecuencia: plan activo CAMBIO por familia/codigo; como alternativa, componente uniforme segun el mismo lookup legacy. No se usan frecuencia del maestro ni promedios de duracion historica como frecuencia del plan. Frecuencia ausente, contradictoria o no positiva: porcentaje `null`.
- Recorrido = km acumulado al corte menos km acumulado al ultimo evento del componente/sistema. Porcentaje = recorrido / frecuencia del plan * 100, a un decimal. El numero puede superar 100; solo la barra visual se limita a 100. Cero recorrido es valido si ambas referencias son utilizables.
- Diferencia intencional respecto de la recomendacion legacy: no se proyecta al kilometraje objetivo del proximo MP. Se muestra lo registrado hasta el corte, conforme a DEC-023. No se cambia el estado preventivo ni se elimina una pieza del paquete por su porcentaje.
- Politica conservadora de calidad: seleccionar el evento mas reciente del componente/sistema por fecha, km y OT; no saltar uno nuevo ambiguo para mostrar uno antiguo como vigente. Multicodigo, condicion no resuelta, clasificacion ambigua, km no positivos, retroceso entre cambio/corte o evento posterior a la ultima lectura impiden calcular. Conservar el evento y motivo para revision. Esta politica no equivale al indice historico legacy, que admite limites generales y puede omitir eventos no utilizables.
- El ultimo evento ERP pertenece al componente y por si solo no demuestra que el codigo planificado este instalado. Un repuesto marcado realizado en la lista de un MP confirmado si se conserva como evidencia directa `app_confirmation`; un no realizado, borrador o anulado no genera el cambio. Cuando la evidencia corresponde a otro codigo se muestra un aviso especifico.
- Sin evento: `Sin registro`; con evento no utilizable: `Revisar`; sin base suficiente: `No calculable`. No son estados adicionales del filtro del vehiculo.
- Procedencia interna: filas originales de plan/maestro, filas de movimientos netos y referencias de conciliacion por padron/OT/codigo, SHA de las fuentes, lote, version y calculo. Las filas de anulacion son candidatas del grupo conciliado, no una asignacion uno-a-uno de cantidades a cada salida.
- Inspecciones: solo agrupar texto completo identico (espacios normalizados) con los mismos tipos de actividad; conservar todas las referencias y filas de `tasks`. No sumar cantidades, fusionar textos parecidos ni modificar el catalogo de CAMBIO.

### Persistencia y compatibilidad

`next_maintenance_package` agrega `progress_version`, `cutoff_date`, `cutoff_odometer_km`, `last_reading_date` e `inspection_groups`. Cada repuesto puede contener `progress` con frecuencia/procedencia, recorrido, porcentaje/barra, restante/exceso, motivo y evidencia ERP o confirmada en la app. Contratos tipados en `allin_contracts/maintenance_package.py`.

Se amplian claves de la columna JSONB existente: no hay cambio de tablas, columnas o restricciones y no corresponde una migracion DDL nueva. Los snapshots antiguos conservan sus valores y la API admite las claves nuevas ausentes. La nueva informacion aparece mediante un nuevo calculo, nunca reescribiendo el anterior. El worker valida el contrato completo antes de publicar atomicamente resultados y alertas.

## Verificacion

Ejecutar `uv run python scripts/check_next_mp_parity.py`, ademas de pytest, Ruff, Alembic y las pruebas web habituales.

El comparador usa el generador legacy en memoria con las mismas filas importadas y el mismo siguiente MP por vehiculo. No lee ni guarda XLSM ni escribe en legacy. Compara sistema, componente, codigo, descripcion, actividad, cantidad y unidad.

Evidencia del lote `20260903-144348`, calculo `42812e8d-c09d-4cb8-bb58-8f56fbe06902`:

- 309 vehiculos, 4415 filas de cambios previstas: cero paquetes distintos o faltantes frente al generador Excel.
- 3872 filas adicionales de otros trabajos del plan, presentadas aparte.
- Cero diferencias en los campos del estado preventivo respecto del calculo anterior del mismo lote; se mantienen 77 alertas.
- 46 pruebas Python y 10 pruebas de navegador con datos sinteticos.
- Pantalla real comprobada en escritorio y movil mediante `node scripts/smoke-next-mp.mjs` desde `apps/web`, con solo consultas. Capturas privadas en `apps/web/test-results`, excluidas de Git.

Esto no declara equivalencia del tablero completo ni confirma ejecucion fisica.

En esta implementacion, `$allin-excel-ui` solo guio jerarquia, colores y legibilidad; `$modificar-fichas-allin` no se uso para construir la web.

### Integracion verificada el 4 de septiembre de 2026

- Calculo publicado `56848a04-df2a-4e07-8acf-be1ef8526612`, mismo lote `20260903-144348`, corte 2026-09-04. Los ultimos km disponibles siguen llegando al 2 de septiembre; no se importaron fuentes nuevas.
- 309 paquetes persistidos comprobados; 4415 repuestos, 2288 porcentajes calculables y 2127 no calculables por referencias insuficientes o ambiguas. 418 exceden el intervalo del plan.
- Cero diferencias en movimientos netos (360602), eventos (73796) y frecuencias respecto del generador congelado con las mismas entradas al corte. `check_component_progress_parity.py` valida tambien los 309 paquetes publicados y la aritmetica al corte.
- `check_next_mp_parity.py`: cero diferencias en las 4415 filas de cambios. Se conservan 3872 filas originales de otros trabajos.
- Comparacion del nuevo calculo con `42812e8d-c09d-4cb8-bb58-8f56fbe06902`: cero diferencias en los 20 campos del estado preventivo; mismas 77 alertas, incluidos texto, severidad y caso asociado.
- 67 pruebas Python y 10 pruebas de navegador satisfactorias. Incluyen rollback de resultados si el enriquecimiento falla, paridad sintetica con legacy, anulaciones, grupos, cantidades minimas, porcentajes >100, datos incompletos y detalle anidado con teclado/movil.
- Ruff, compilacion TypeScript/Vite, Prettier y `alembic check` satisfactorios (sin operaciones DDL pendientes). Pruebas reales de solo lectura `smoke:local` y `smoke-next-mp.mjs`: escritorio, movil, OT real, inspecciones y ausencia de errores de navegador. Capturas privadas en `apps/web/test-results`, fuera de Git.
- App iniciada en `http://127.0.0.1:8000`, API y worker separados. No se modificaron XLSX/XLSM, importaciones, operaciones humanas ni acciones de alerta; solo se agrego un snapshot derivado. No se hicieron commits.

Durante esta validacion reaparecio el fallo de sockets temporales de Docker. Se apartaron de forma recuperable `Docker/run` y `docker-secrets-engine` a carpetas `.stale-20260904-003056` en AppData Local y se reinicio Docker. Se conservo el volumen PostgreSQL y no se hizo factory reset. Esta recuperacion no demuestra una solucion permanente del problema recurrente de Docker.

### Ejecucion confirmada en la app: `component-progress-v2`

DEC-028 agrega evidencia directa desde la lista de ejecucion de un MP confirmado, sin cambiar la conciliacion ERP. Solo filas CAMBIO realizadas y clasificadas son candidatas; no realizados, inspecciones, pendientes, borradores y anulados quedan fuera. La evidencia conserva registro, fila de plan, fecha, OT, kilometraje y cantidad. Si es posterior a la ultima lectura de km se muestra, pero el porcentaje espera datos suficientes.

El calculo `9f3ccc00-9f03-4650-9a4d-5cb01b9f3b97` publico v2 para 309 vehiculos. Sin listas previas, conservo los 4415 repuestos, 2288 porcentajes calculables, 418 sobre el plan, 2127 no calculables y las 77 alertas del corte anterior. Las pruebas sinteticas verifican que una confirmacion mas reciente prevalece sobre ERP y que la lista no realizada no se usa.


## Alternativas vigentes en el detalle de repuesto

Programación muestra «Repuestos compatibles vigentes» mediante una lectura bajo demanda
al abrir el componente del bus. Incluye todos los códigos activos con compatibilidad
confirmada del mismo componente y sistema para ese padrón, aunque no figuren en el MP.
Reutiliza la publicación del evaluador técnico del mismo lote, con control de vigencia
de sus entradas. La compatibilidad es actual y tiene su propio identificador; el recorrido,
la frecuencia y la evidencia siguen perteneciendo al cálculo preventivo abierto.

Las descripciones destacan sobre los códigos. La referencia original y sus avisos
quedan plegados en «Detalle de la referencia del plan»; no cambian las cantidades del MP,
las listas para registrar su ejecución ni la evidencia del último cambio. Falta de cálculo,
actualización pendiente, lista vacía y error se presentan por separado. Un resultado
sin regla o pendiente de datos no constituye compatibilidad confirmada.

La proyección de demanda es una consulta separada del paquete operativo. Según DEC-081,
elige un código `.N` desde la salida compatible más reciente del padrón o, si no existe,
de la flota; comprueba siempre la compatibilidad contra el destino. Sin candidato o con
unidad no convertible la necesidad queda por resolver. Esta selección no cambia el plan
que presenta el formulario Registrar MP.
