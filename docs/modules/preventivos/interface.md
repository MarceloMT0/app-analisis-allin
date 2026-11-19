# Primera interfaz local de Preventivos

## Abrir y cerrar

Desde la carpeta del proyecto, ejecutar:

```powershell
.\scripts\start_app.ps1
```

El comando inicia PostgreSQL, prepara dependencias bloqueadas, aplica migraciones, compila la web y abre `http://127.0.0.1:8002`. La API y el worker quedan supervisados en segundo plano, sin ventanas de consola adicionales. Repetir el comando no crea otra sesion.

Para cerrar solo la aplicacion:

```powershell
.\scripts\stop_app.ps1
```

Para cerrar tambien el PostgreSQL de esta copia, usar `scripts/stop_local.ps1`. Ninguno elimina el volumen de PostgreSQL ni los registros. Los logs y marcadores temporales quedan en `data/local/runtime`, excluido de Git.

## Uso

Desde Inicio elegir Mantenimiento → Programación. Los accesos clásicos se adaptan
a la misma interfaz; se retiran su selector y sus vistas reemplazadas (DEC-083).
Ver [navegacion](../../reference/navigation.md).

1. Buscar un padron o placa; opcionalmente filtrar por familia, Estado y Proximo MP. Los tres permiten marcar varias opciones.
2. Abrir el detalle para consultar kilometraje, ultimo/proximo MP, historial y procedencia del calculo.
3. Registrar MP, inicialmente como confirmado. Solo los confirmados participan en los calculos. La fecha inicia en el dia calendario anterior y no se ingresa kilometraje. Seleccionar padron y MP carga trabajos independientes y repuestos de la familia; desmarcar lo no realizado y explicar el motivo.
4. Confirmar o anular los registros de la app desde su historial. Los importados de Excel son de solo lectura.
5. Usar Alertas para registrar revision, accion en curso, resolucion o descarte. Descartar exige motivo. Las alertas atendidas siguen consultables por su estado.
6. Revisar Datos → Importaciones para conocer las fuentes y el lote publicado.
7. Abrir Catálogo → Componentes para clasificar códigos, gestionar variantes,
   compatibilidad, frecuencias y control de salidas. Las correcciones del bus
   permanecen en Flota → Datos técnicos; valores y alias compartidos se administran
   en Catálogo → Catálogos técnicos. No hay excepciones de frecuencia por familia.

La interfaz muestra si existe un recalculo pendiente o en ejecucion. Conserva el ultimo resultado publicado hasta que el worker termina. Un fallo de guardado no limpia el formulario ni se informa como exito. Una respuesta incierta no se reintenta automaticamente: se pide revisar el historial para evitar duplicados.

## Contrato visual de este corte

- Una aplicacion para cuatro modulos funcionales. Preventivos, Ficha, Analisis y Proyeccion
  tienen cortes habilitados; Componentes es transversal.
- Lienzo claro, paneles blancos, acentos naranja Allin y estados con texto ademas de color.
- Busqueda y filtros sobre la tabla paginada; conteos superiores explicitamente del lote completo.
- Detalle en dialogo accesible con foco retenido y retorno al control de apertura.
- Las filas de vehiculos y componentes abren su detalle al pulsar cualquier punto de la fila; conservan un control identificable para teclado y lectores de pantalla.
- Formularios solo con los campos operativos ya confirmados.
- Sin graficos inventados ni cifras de cumplimiento o engrase todavia no migradas.
- Tablas desplazables en pantallas pequeñas sin desbordar la pagina.
- Componentes usa una lista compacta de pendientes, catalogo filtrable, detalle de
  correccion con impacto y un historial legible. Pendientes y Por codigo muestran primero
  la descripcion mas frecuente de Salidas ERP, separada de la referencia del Maestro/Plan;
  el detalle conserva todas las variantes. No presenta una tabla tecnica masiva.
- Las filas de **Componentes controlados** representan componentes controlados, no productos. Su
  detalle permite editar nombre, sistema, frecuencias familiares y codigos asociados. Un
  codigo quitado se informa antes de guardar y queda pendiente de clasificar.
- Las pantallas operativas no muestran explicaciones sobre worker, tablas internas,
  publicacion o separacion tecnica de Excel. Esos detalles permanecen en documentacion y
  trazabilidad; la interfaz conserva solo mensajes accionables, errores y confirmaciones.

La referencia visual `$allin-excel-ui` influyo solo en identidad, jerarquia y colores; no se aplicaron procedimientos de edicion Excel ni se modifico legacy.

## Verificacion

```powershell
uv run pytest -q
uv run ruff check .
uv run alembic check
Set-Location apps/web
npm ci
npm run build
npx playwright install chromium
npm test
npm run format:check
npm run smoke:local
```

`npm test` intercepta todas las solicitudes a la API con datos ficticios. Prueba consulta, busqueda vacia, navegacion por teclado, registro, confirmacion, anulacion, errores de guardado, descarte de alertas y ancho movil. No escribe en PostgreSQL real.

`smoke:local` requiere la app encendida, consulta los datos reales y bloquea cualquier metodo distinto de GET/HEAD. Sus capturas se guardan en `apps/web/test-results`, excluido de Git. No usar esas capturas privadas como fixtures publicos.

## Limites

Este arranque es exclusivamente local, sin login ni acceso desde otros equipos. No publicar esta configuracion en Internet. Cumplimiento, engrase y verificacion por componentes siguen pendientes. La paridad del calculo base se conserva; no se declara equivalencia total del dashboard Excel.

## Analisis

La entrada principal **Analisis** abre **Resumen de salidas** y permite cambiar a
**Salidas por componente** o **Salidas repetidas** desde su navegacion local. Por componente selecciona una identidad Componente
Controlado + Sistema, permite filtrar por fecha, familia, padron, condicion y unidad, y muestra
indicadores, cantidades separadas por unidad, evolucion, concentracion y las salidas recientes con
descripcion ERP. Es de solo lectura. No presenta todavia vida historica ni alertas heuristicas del
perfil legacy.

`$modificar-fichas-allin` sigue reservado al sistema Excel.

## Filtros de Preventivos: implementados

Solicitud del usuario del 3 de septiembre de 2026, implementada el 4 de septiembre (DEC-026). No cambia el calculo preventivo.

- El filtro **Estado** tiene solamente seis opciones: **Vencido**, **Proximo**, **Al dia**, **Sin plan**, **Revisar** y **Sin registro**. No incluye variantes como `Vencido MP1` o `Proximo MP2`.
- El MP que toca se elige en un filtro independiente **Proximo MP** (MP1, MP2, etc., segun los tipos del calculo publicado y ordenados numericamente). No corresponde al ultimo MP realizado.
- Ambos filtros permiten seleccionar varias opciones con casillas, sin requerir Ctrl. Escape cierra y devuelve el foco; Tab recorre los controles. Se mantiene la seleccion durante las consultas y al actualizar.
- Comportamiento previsto: alternativas dentro de cada filtro y combinacion entre ambos. Por ejemplo, estados Vencido/Proximo y MP1/MP2 muestran los vehiculos que cumplan cualquiera de esos dos estados y cualquiera de esos dos MP. Sin seleccion, ese filtro no restringe resultados.
- **Familia** tambien permite varias opciones con casillas. **Quitar seleccion** limpia solo ese filtro; **Limpiar** reinicia busqueda, familia y ambos filtros. Cada cambio vuelve a la primera pagina. El filtrado se realiza antes de paginar; las opciones proceden del lote completo, no de las filas visibles.
- El usuario confirmo expresamente: `Corresponde MP...` se incluye en **Vencido** porque ya debe realizarse. La etiqueta original sigue intacta en el resultado y en el detalle.
- `Inoperativo`, valores desconocidos y vehiculos sin calculo no se convierten en otro estado. Permanecen visibles al dejar Estado sin seleccion y pueden buscarse por padron, familia o proximo MP. Seleccionar las seis categorias no equivale a quitar el filtro si existen valores fuera de ellas. `Sin registro` es el resultado calculado, no un resultado aun inexistente.

La API acepta listas repetidas `states` y `next_mp`. La correspondencia de etiquetas a categorias se define solo en `allin_core/preventive_filters.py`; SQL compara etiquetas persistidas ya seleccionadas por el nucleo y React presenta el catalogo de la API. El parametro antiguo `state` exacto se conserva para compatibilidad y pruebas. No hay nuevas columnas ni migraciones, escrituras o recalculos.

Validado con 85 pruebas Python, 12 pruebas de navegador y 14 comparaciones reales de filtros sin diferencias. La vista mantiene entradas blancas, acento naranja, etiquetas superiores y casillas legibles siguiendo la referencia visual Allin. Capturas privadas en `apps/web/test-results/local-filters-desktop.png` y `local-filters-mobile.png`; no incorporarlas a Git. Ver `../../reference/excel-equivalence.md`.

## Orden del panel: implementado

El selector **Ordenar por** conserva inicialmente **Padron: A a Z** y ofrece tambien Z a A, prioridad de atencion y kilometros restantes en ambos sentidos. Cambiarlo vuelve a la primera pagina; **Limpiar** restaura el orden inicial.

**Prioridad de atencion** adapta el orden operativo de Excel a las seis categorias confirmadas para la web: Vencido (incluye `Corresponde MP`), Proximo, Revisar, Sin registro, Sin plan y Al dia. Los estados fuera de esas categorias aparecen al final. Dentro de cada grupo se muestran primero los menores km restantes y luego el padron. El orden se aplica en la API antes de paginar y no modifica datos.

Verificado sobre la app real con 309 vehiculos: 17 comparaciones de filtros/orden sin diferencias, 86 pruebas Python y 13 pruebas de navegador. El control se reviso en escritorio y movil sin habilitar escrituras.

## Recorrido y detalle por repuesto: implementado

Solicitud del usuario del 3 de septiembre de 2026 (DEC-023), implementada el 4 de septiembre tras el taller local aislado. Los mockups solo orientan el diseño; sus cifras no constituyen datos reales ni frecuencias aprobadas.

### Vista general simplificada

- Cada fila representa un repuesto del plan, no una actividad. Mantener nombre legible, codigo y cantidad/unidad.
- Agregar **Frecuencia del plan**: intervalo de cambio en km aplicable a esa pieza y familia.
- Agregar **Km desde el ultimo cambio**: recorrido acumulado desde el ultimo cambio registrado utilizable hasta la fecha de corte; no es una frecuencia historica promedio ni el recorrido desde el ultimo MP del bus.
- Agregar **Recorrido / plan**: porcentaje numerico y barra discreta. Formula conceptual: `km desde el ultimo cambio / frecuencia del plan en km * 100`.
- El porcentaje mide avance respecto del intervalo previsto, no desgaste fisico comprobado ni vida util restante garantizada. Puede superar 100 %; no ocultar ese exceso limitando el numero a 100.
- Sin ultimo cambio utilizable, mostrar **Sin registro** o el motivo de revision y no calcular un porcentaje ficticio de 0 %. Sin frecuencia valida, mostrar **Sin frecuencia** y porcentaje no disponible. Estos son avisos del repuesto, no nuevas opciones del filtro de estado del vehiculo.
- Mantener actividades extensas y datos tecnicos fuera de la lista principal. Por ajuste aprobado en el taller, tampoco se muestran origen, hashes, tablas, filas, versiones ni formulas en el detalle; permanecen en el contrato y almacenamiento interno.

### Detalle al abrir un repuesto

- Mostrar nombre/codigo y contexto del vehiculo.
- Mostrar frecuencia del plan, km recorridos y porcentaje; indicar km restantes o exceso respecto del intervalo cuando sea calculable.
- Mostrar ultimo cambio registrado: fecha, OT, km del vehiculo al cambio y cantidad/unidad registrada.
- Mostrar km del vehiculo al corte, fecha de corte y ultima lectura si es anterior. No mostrar ecuaciones ni bloque «Como se calcula».
- Mostrar el ultimo registro del componente con fecha, OT, km y cantidad/unidad. Mantener avisos de actividad mixta, datos contradictorios o codigo diferente. No presentar una salida como confirmacion fisica de instalacion.
- No mostrar el aviso explicativo de vida util al pie de la lista. En el detalle conservar solo: «Avance respecto del plan, no desgaste fisico medido ni vida util garantizada».
- Vista de consulta: este acuerdo no agrega formularios para registrar cambios de piezas ni editar frecuencias.

### Condiciones aplicadas en la integracion

- Inspeccionar y extraer los contratos legacy de frecuencia y ultimo cambio; validar que ambos kilometrajes usen la misma base. No usar las frecuencias, fechas, OT o cantidades ilustrativas de los mockups como configuracion.
- Resolver la correspondencia entre repuesto, componente, codigos equivalentes y actividades mixtas sin agrupar filas, sumar cantidades ni asignar un cambio obligatorio silenciosamente. Conservar los casos ambiguos como pendientes de revision.
- Calculos y seleccion de evidencia en `allin_core`, publicados por el worker con procedencia; no reimplementar reglas en React o SQL. Mantener las reglas de eventos, anulaciones y cantidades minimas documentadas.
- Probar paridad con Excel usando las mismas fuentes y corte, incluidos falta de registro/frecuencia, km inconsistentes y porcentajes mayores al 100 %. El recorrido informado no elimina automaticamente una pieza del paquete ni cambia los estados preventivos existentes.
- No adelantar cumplimiento completo, ciclo de engrase, importacion diaria incremental ni cambios en los Excel. La autorizacion posterior del usuario habilito solo integrar esta vista y su logica documentada.
- Inspecciones y otros trabajos se muestran como actividades desplegables, con nombre/codigo de piezas relacionadas y sin cantidades ni casillas de ejecucion. Solo se agrupan actividades completas identicas con los mismos tipos; no se suman cantidades ni se pierden las filas originales. No hay agrupacion semantica de textos parecidos.

## Actualizacion cotidiana

La vista **Importar archivos** permite elegir los XLSX actualizados, revisarlos y aplicar la actualizacion. Muestra errores de filas, fechas validas, advertencias por menor cantidad de filas o fechas anteriores y estado persistente al recargar la pagina. Los Excel no seleccionados se conservan. Se exige confirmar que son bases completas, no solo filas nuevas. Ver [excel-imports.md](excel-imports.md).

## Preparar el proximo MP

Abrir un padron y consultar **Detalle del proximo MP**, antes del historial. La pestaña Repuestos muestra cantidades, frecuencia y recorrido; pulsar una pieza abre su detalle. La segunda pestaña muestra inspecciones y otros trabajos. Los datos faltantes no generan cifras ficticias. No hay nuevas escrituras ni verificacion de ejecucion. Ver `next-maintenance.md`.

## Registrar ejecucion del MP: implementado

El formulario **Registrar MP** propone el dia calendario anterior y estado **Confirmado**. No solicita kilometraje. Al reconocer el padron muestra su familia, permite elegir uno de sus MP activos y presenta una lista compacta. Cada fila empieza marcada **Realizado**; al desmarcarla aparece inmediatamente **¿Por que no se realizo?**, obligatoria. **Marcar todo realizado** revierte rapidamente las excepciones.

La lista se desplaza dentro del formulario para no extender excesivamente la ventana y funciona con teclado y movil. Al guardar, el historial muestra cuantos elementos se realizaron y las observaciones de las excepciones. Los nombres enviados por el navegador no son autoridad: la API los toma nuevamente del plan importado.

Smoke real sin escrituras: padron 2001, familia `AG MA17 FPT N60`, MP3 y 23 elementos del plan; 13 trabajos independientes y 10 repuestos agrupados en 7 actividades. Fecha de ayer, Confirmado predeterminado, ausencia del campo de kilometraje, excepcion y ancho movil correctos; cero escrituras. Capturas privadas en `apps/web/test-results/maintenance-form-*.png`, excluidas de Git.

## Ajuste del registro de MP: implementado

Solicitud confirmada e implementada el 4 de septiembre de 2026 (DEC-029):

- Se retiro del formulario **Kilometraje registrado**. Al guardar se conserva la fecha del mantenimiento sin kilometraje y el registro no se bloquea por su ausencia. El calculo espera una lectura importada del mismo padron y fecha; una importacion y recalculo posteriores pueden completar el ancla sin inventar un valor.
- Proponer inicialmente como **Fecha del mantenimiento** el dia calendario anterior a la fecha local actual. El usuario podra corregirla antes de guardar.
- Iniciar **Estado** en **Confirmado** de forma predeterminada. Esto no elimina la trazabilidad ni los estados borrador y anulado del modelo hasta evaluar por separado si siguen siendo necesarios.
- La lista se divide mediante una separacion visual simple entre **Trabajos independientes** y **Repuestos**.
- En **Trabajos independientes**, mostrar como elemento principal la actividad que no contiene un cambio de repuesto.
- En **Repuestos**, mostrar la actividad como encabezado y, debajo, cada codigo junto con el nombre exacto de **Componente Controlado** asociado en el maestro. En trabajos con una referencia asociada se aplica la misma linea secundaria. Esta vista no muestra la descripcion larga ERP. No agrupar por similitud de texto ni crear asociaciones que no existan en el plan o en el maestro.

Se elimina solamente el kilometraje manual: padron, MP, fecha, OT y la lista de ejecucion siguen formando parte del registro. Las relaciones actividad-codigo-repuesto se resuelven en `allin_core` y se publican por la API; React solo presenta la estructura. Se agrupan exclusivamente actividades completas y tipos identicos, preservando cada fila del plan para ejecucion y auditoria. Las asociaciones vacias se muestran como no clasificadas y no se inventan.

## Seccion principal Componentes: implementada

**Componentes** se elige desde Inicio o Cambiar modulo, fuera de Preventivos. Su menu
local contiene **Componentes controlados**, **Codigos ERP**, **Planes por familia**,
**Pendientes de clasificacion** e **Historial**. Planes por familia permite escoger familia y MP para consultar su
contenido sin repetir el intervalo del plan como si fuera la vida de cada pieza. La vista
muestra el flujo `MP actual -> km del tramo -> MP siguiente` y separa los MP mayores.
El kilometraje del tramo funciona como boton: abre un editor breve con familia, transicion,
valor vigente, valor original e impacto en vehiculos. Guardar exige un motivo; cuando existe
una correccion, la vista la identifica y ofrece restaurar el valor original.

El contenido del MP sigue DEC-042: muestra primero **Cambios de repuesto**, luego
**Revisiones** y, si existen, **Otros trabajos**. Cada fila principal es una actividad exacta
del plan y puede desplegarse para ver todos sus componentes controlados y codigos. La
frecuencia queda como informacion secundaria del componente. Solo el MP abierto se ve activo;
el MP repetido al final del ciclo representa el retorno y permanece neutral.
Abrir un codigo muestra la clasificacion importada, la efectiva, sus actividades y familias. La correccion solicita
componente, sistema y motivo; acepta codigos equivalentes y, opcionalmente, una frecuencia
para una familia del plan. **Guardar y recalcular** conserva Excel intacto, registra la
operacion y deja el trabajo al worker. Ver `../components.md`.

## Ficha: primer corte implementado

**Ficha** se elige desde Inicio o Cambiar modulo. Su vista Vehiculos permite buscar por padron
o placa y filtrar por familia y estado operativo; cualquier parte de una fila abre el
vehiculo. La vista interna resume kilometraje, proximo MP e identidad. Los componentes se
agrupan en tarjetas por sistema: cada tarjeta muestra sus conteos y presenta primero los
Vencidos, Proximos y casos por Revisar. Un sistema sin esos tres estados permanece resumido;
**Ver los componentes** lo despliega. La busqueda y los filtros muestran directamente todos
los resultados coincidentes. Cada componente se puede abrir para consultar fecha, OT,
kilometraje, codigo, condicion, frecuencia y recorrido.

Es una vista de consulta: no muestra botones de registro ni modifica Excel. Un componente
se incluye solo si pertenece al plan de la familia o existe evidencia para el padron. La
vista funciona en escritorio y movil. Alcance y pendientes de paridad en `../ficha.md`.

La navegacion local ofrece Vehiculos, Componentes en flota y Componentes criticos.
**Componentes en flota** permite buscar un Componente Controlado y abrir una ficha transversal:
resume en cuantos padrones aparece y cuantos requieren atencion, y presenta tarjetas por
padron con estado, familia, recorrido, frecuencia, kilometraje actual y ultimo registro.
Cada tarjeta abre el mismo detalle de evidencia. Esta consulta no es la seccion operativa
**Componentes**: no clasifica ni corrige codigos y no guarda cambios.

**Componentes criticos** abre una consulta propia desde la navegacion local de Ficha.
Permite marcar varios componentes con casillas visibles, elegir Vencido, Proximo o Revisar,
filtrar por familia y estado operativo y ordenar el resultado. Inicialmente muestra los
padrones con al menos un seleccionado Vencido y los ordena por cantidad vencida y gravedad
porcentual. Cada fila resume cantidad vencida, mayor porcentaje y mayor exceso en km; al
abrirla se ve cada componente relacionado y se puede consultar su evidencia. La seleccion
y el ranking son temporales: no guardan una programacion ni modifican datos.

La comparacion fue verificada sobre la aplicacion local con componentes publicados,
incluido el desglose y la ausencia de desborde en movil. El smoke bloquea escrituras y no
registro operaciones. La validacion completa termino con 109 pruebas Python y 21 pruebas
de navegador, ademas de compilacion, formato, Ruff y esquema Alembic sincronizado.


### Protección y regreso (2026-11-11)

Registrar, confirmar y anular MP conservan el borrador en memoria. Cancelar, X,
Escape, clic fuera o salir con campos modificados requieren descarte explícito.
La petición en curso bloquea el cierre; una respuesta incierta no se reintenta.
Programación conserva pestaña y repuesto abierto al recargar, y enlaza a la ficha
canónica del bus con regreso a la consulta y página originales.
