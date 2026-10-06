# Gestion de componentes

Los filtros de consulta por componente, sistema, familia y estado del catalogo admiten varias
opciones con casillas. En componentes controlados se pueden combinar varios sistemas y familias;
en el plan por familia, varios tipos de trabajo y MP. Se aplica OR dentro de cada filtro y AND
entre filtros; sin seleccion no hay restriccion. Los cambios de filtro de catalogo reinician la
paginacion. La familia que define un plan y los campos de edicion mantienen seleccion unica.

## Alcance aprobado

La seccion principal **Componentes** permite revisar y corregir la clasificacion usada por
la app, relacionar codigos equivalentes y ajustar la frecuencia de un componente para una
familia. Esta separada de Preventivos en la navegacion, pero es una seccion transversal de
la misma aplicacion y reutiliza su API, base de datos, worker y reglas. No modifica el
Maestro, el Plan, Salidas ni ningun otro Excel importado.

La navegacion local ofrece **Componentes controlados**, **Codigos ERP**,
**Planes por familia**, **Pendientes de clasificacion** e **Historial**.
Ver [rutas y regreso con filtros](../reference/navigation.md).

Sus tareas son:

- **Componentes controlados** y **Codigos ERP**: consultas complementarias con entradas propias.
  El primero es la entrada recomendada y muestra los codigos asociados y las familias del
  plan donde se acepta/usa cada componente; el segundo permite revisar una referencia ERP
  individual. El historial tiene una entrada propia en la navegacion local.
- **Planes por familia**: conserva el ciclo ordinario, los kilometros entre MPs, el retorno y
  los mantenimientos extraordinarios arriba. Debajo muestra una tabla de actividades con
  busqueda por actividad, componente o codigo ERP, filtros de tipo de trabajo y MP, y columnas
  que indican los MPs aplicables a cada actividad. El MP elegido arriba se resalta en la tabla.
  Una actividad ocupa una fila aun si contiene varios componentes. El detalle permanece
  cerrado hasta pulsar cualquier parte de una fila; entonces el panel lateral muestra sus
  componentes con su codigo principal del plan y sus sustitutos compatibles. Inicialmente
  propone como sustitutos los otros codigos asociados al componente efectivo; cada lista
  puede ampliarse o reducirse y se guarda por codigo principal. El panel se puede cerrar
  desde su encabezado. `MP0` no se presenta
  como MP. Los puntos de la tabla indican pertenencia de la actividad a cada MP; no expresan
  frecuencia individual por codigo.
- **Pendientes**: codigos sin clasificacion, clasificaciones ambiguas, frecuencias
  contradictorias y posibles diferencias entre el componente del maestro y la actividad
  del plan. Esta ultima deteccion es una ayuda para revision; no reclasifica por texto.

Las capacidades compartidas siguen siendo:

- **Detalle y correccion**: descripciones observadas en las Salidas ERP, evidencia del
  maestro/plan, componente y sistema efectivos, codigos equivalentes, usos del plan,
  frecuencia familiar e impacto aproximado en vehiculos.
- **Historial**: actor, fecha, motivo cuando exista, valores anteriores/nuevos y opcion de deshacer una
  correccion activa.

## Contrato de datos

Las fuentes se mantienen en cuatro capas distintas:

1. `import_source_rows`: Maestro y Plan originales e inmutables por lote.
2. `operation_component_classifications`: clasificacion general aprobada por codigo y
   sus equivalentes.
3. `operation_component_frequencies`: frecuencia aprobada por componente y familia.
4. `operation_plan_sequence_intervals`: recorrido vigente aprobado para una transicion
   concreta de la secuencia familiar.
5. `operation_independent_component_policies`: frecuencia y compatibilidad de componentes
   fuera del plan.
6. `operation_plan_code_substitutions`: lista de sustitutos aprobados por codigo principal.
7. `audit_events`: historia de altas, cambios y reversiones.

La lista de sustitutos se propone inicialmente desde los codigos del mismo componente, pero
una edicion aprobada prevalece sobre esa propuesta. Puede quedar vacia. Esta operacion no
reclasifica codigos ni altera cantidades, MP, frecuencias o fuentes importadas. La sustitucion
registrada se consulta en Planes por familia; su aplicacion automatica en ejecuciones o
calculos requiere un contrato posterior.

Las tablas operativas tienen version para concurrencia optimista. Deshacer no borra la
fila ni su auditoria: la desactiva, incrementa su version y solicita otro recalculo.

Los modos por codigo y por componente son dos vistas de la misma capa efectiva. Guardar
un componente agrupado valida el conjunto y las versiones vistas por el usuario, aplica
todas sus clasificaciones y frecuencias en una sola transaccion, registra auditoria por
correccion y crea un solo trabajo de recalculo. Quitar un codigo superpone componente y
sistema vacios para dejarlo pendiente; nunca elimina su fila del Maestro, Plan o Salidas.

La clasificacion es general para el grupo de codigos equivalentes. La frecuencia se
define por **componente + familia** y se aplica a las filas activas del plan que resuelven
ese componente. No se modifica `ACTIVO_PLAN`, `Activo en Ficha`, cantidades, MP aplicables
ni actividades.

`PlanSecuencia` tiene otra responsabilidad: define el paso desde `MP_ACTUAL` hasta
`MP_SIGUIENTE_BASE` y el kilometraje que separa ambos. Ese intervalo no significa que el MP
actual se repita a esa distancia. `PlanEspeciales` define los MP extraordinarios y sus hitos
de kilometraje. La pantalla conserva estas tres ideas separadas:

1. recorrido entre MPs;
2. programacion de MP extraordinarios por kilometraje objetivo;
3. frecuencia efectiva de Componente Controlado + familia.

El kilometraje del primer punto ahora puede editarse al pulsarlo en el flujo. La correccion
se identifica por familia, MP actual y MP siguiente; conserva por separado el valor original
importado y el valor vigente. Guardar exige un motivo y crea un trabajo de recalculo. Restaurar
desactiva la correccion, incrementa su version y vuelve a aplicar el valor importado, sin borrar
la fila ni su auditoria. Si la fuente deja de contener esa misma transicion, la correccion no se
aplica silenciosamente a otro tramo.

Para ayudar a leer el contenido, `allin_core` marca como **intervalo propio** una frecuencia
positiva que no coincide con ninguno de los intervalos ordinarios activos de esa familia.
Una coincidencia se muestra dentro del paquete normal; datos faltantes o contradictorios
quedan visibles para revision. Esta agrupacion no decide si un trabajo fue ejecutado ni
modifica la regla usada por el calculo preventivo.

Para organizar el contenido de un MP, una actividad con `CAMBIO` e `INSPECCION` se clasifica
una sola vez como cambio. La inspeccion se entiende como paso previo al cambio y no genera
otro elemento bajo componentes a revisar. Solo las actividades sin `CAMBIO` pueden aparecer
como revisiones independientes. Ver DEC-041.

La API publica para cada fila de componente el campo `activity_role` (`change`, `review` u
`other`) calculado en `allin_core`, junto con las piezas del plan y sus cantidades por MP.
React agrupa por el texto de actividad, presenta una fila por actividad y une
sus MPs aplicables. No vuelve a inferir el rol desde el texto. Las actividades de cambio se
ordenan primero, luego revisiones y otros trabajos; dentro de cada rol se prioriza la mayor
cantidad de componentes y se usa el nombre como desempate. Ver DEC-042.

Al entrar en la vista se selecciona el primer MP del ciclo ordinario. Si una familia no tiene
ciclo, se usa su primer extraordinario o, como ultimo recurso, el primer tipo distinto de
`MP0`. Todos los MP reales del lote vigente estan cubiertos por los controles superiores.

En esta etapa, las frecuencias se administran solo en kilometros. Si un componente esta
incluido en el plan, la autoridad es su frecuencia efectiva para la familia; el codigo o
marca sirve como referencia de la pieza y no recibe una frecuencia propia por defecto. La
vista Planes por familia agrupa estas filas en `allin_core` y conserva su pertenencia a MP.
Las familias mostradas como aceptadas son las familias donde alguno de los codigos del
componente aparece en el plan activo.

Si el componente esta fuera del plan, el editor agrupado muestra **Control por kilometraje**.
El caso normal tiene una frecuencia base unica. Tres opciones independientes permiten:

- crear excepciones por codigo;
- crear excepciones por familia;
- limitar las familias validas de cada codigo.

Activar simultaneamente las dos primeras hace que una excepcion pertenezca al par exacto
codigo + familia. No es obligatorio llenar todas las combinaciones: las ausentes usan la
frecuencia base. La compatibilidad no cambia la frecuencia; determina si un codigo puede
usarse en una familia. Cada codigo debe conservar al menos una familia valida. Una evidencia
incompatible queda en Revisar en vez de recibir un calculo inventado.

La inicializacion desde el Maestro se ejecuta de forma explicita con
`scripts/seed_independent_component_frequencies.py`. Solo propone componentes fuera del plan
cuando todos sus codigos actuales tienen exactamente una `Frecuencia Km` positiva. Si los valores
coinciden, crea una base uniforme. Si varian, usa el valor mas repetido como base, el menor en caso
de empate, activa la variacion por codigo y conserva como excepciones los valores distintos. No
rellena datos faltantes, no resuelve conflictos, no sobrescribe una politica existente y no cambia
los archivos importados. `--apply` registra auditoria y solicita un unico recalculo al worker.

DEC-050 elimina de la experiencia operativa la distincion entre frecuencia importada y
frecuencia corregida. Existe un unico valor vigente por Componente Controlado + familia,
administrado desde la app y utilizado por todos sus codigos. El worker toma el valor importado
solo para inicializar pares sin registro cuando todos los cambios activos coinciden en una cifra
positiva. Una vez creado, no lo sobrescribe con importaciones posteriores. Los valores ausentes
o contradictorios quedan en Revisar. Cada edicion conserva valor anterior, valor nuevo, actor,
fecha y version en `audit_events`. El motivo escrito es opcional al editar un componente o codigo.

El mismo editor agrupado define el tratamiento para Salidas Repetidas por familia. **Liquido**
guarda unidad exacta, ventana, margen y minimo de otros buses validos; el worker obtiene la mediana
familiar o, si falta muestra, la de la flota. **Unidades instaladas** guarda la capacidad fisica y
una ventana de respaldo; el calculo usa primero la frecuencia vigente y no agrega tolerancia al
cupo. Sin politica, el componente usa 20 dias o menos o menos del 75 % de la frecuencia del codigo
instalado. Esta seleccion es explicita: el calculo no decide que algo es liquido por contener
palabras como aceite.
La inicializacion controlada de los componentes liquidos ya confirmados se puede previsualizar y
aplicar con `scripts/seed_liquid_analysis_policies.py`; nunca modifica Excel y audita cada alta.

Para ayudar a clasificar, el detalle consulta la columna `Descripcion` de las Salidas ERP
del lote publicado para el codigo seleccionado. Muestra cada variante distinta, la cantidad
de movimientos donde aparece y la fecha de la ultima salida. Esta evidencia no cambia ni
recomienda automaticamente el componente, el sistema o las equivalencias. Cuando el codigo
no aparece en Salidas, la pantalla lo indica expresamente y mantiene separada la referencia
disponible en el Maestro o el Plan.

Pendientes y Por codigo muestran esa evidencia junto al codigo. La variante principal es la
que tiene mas movimientos; en empate se usa la mas reciente. La referencia del Maestro/Plan
aparece en otra linea y nunca ocupa su lugar. El detalle y las listas de codigos del modo Por
componente conservan todas las variantes con cantidad y ultima fecha. Si no existen movimientos,
la interfaz lo indica expresamente. Ver DEC-044.

## Aplicacion de reglas

`allin_core.component_management` construye una vista efectiva en memoria:

- normaliza codigo, componente, sistema y familia;
- rechaza grupos equivalentes que asignen significados incompatibles;
- superpone clasificaciones y la frecuencia vigente sobre copias de las filas importadas;
- conserva intactos los `payload` originales;
- alimenta el catalogo del paquete, los eventos ERP y `component-progress-v3`.

La API nunca recalcula todos los componentes dentro de la peticion. Guardar o deshacer
una correccion crea un `recalculation_job`; el worker publica despues una nueva version
completa. Mientras tanto permanece visible el ultimo calculo valido.

## API

Prefijo: `/preventivos/componentes`.

El prefijo se conserva por compatibilidad con el piloto y porque sus primeros consumidores
son los calculos preventivos. La ubicacion principal de la pantalla no cambia el contrato
HTTP ni crea un servicio independiente.

| Metodo y ruta | Funcion |
|---|---|
| `GET /` | Catalogo paginado, filtros, opciones y conteos de revision. |
| `GET /historial` | Ultimos cambios de clasificacion y frecuencia. |
| `GET /planes?family=` | Secuencia ordinaria, MP especiales y cambios efectivos agrupados por familia y MP, con el rol de su intervalo. |
| `POST /planes/secuencia/intervalo` | Guarda una correccion versionada del recorrido entre dos MP y solicita recalculo. |
| `POST /planes/secuencia/intervalo/restaurar` | Desactiva la correccion y vuelve al valor importado, conservando auditoria. |
| `GET /{codigo}` | Evidencia del Maestro/Plan y descripciones de Salidas ERP, usos del plan y correcciones activas. |
| `POST /{codigo}/correccion` | Guarda clasificacion/equivalencias y una frecuencia opcional; puede solicitar recalculo. |
| `POST /correcciones/{tipo}/{id}/deshacer` | Desactiva una clasificacion o restaura la frecuencia vigente anterior; conserva historia y puede solicitar recalculo. |
| `GET /agrupados` | Lista filtrable y paginada de componentes controlados. |
| `GET /agrupados/detalle?component=` | Detalle agrupado con codigos, evidencia y frecuencias. |
| `POST /agrupados/correccion` | Renombra, cambia sistema/frecuencias, administra codigos y guarda atomicamente las politicas de frecuencia independiente y analisis de salidas. |

## Limites del primer corte

- No se escriben los cambios de regreso a Excel.
- No se acepta una recomendacion automatica como decision: el usuario confirma el cambio al guardar.
- No se modifica la actividad del plan, cantidades, unidades o MP aplicables desde esta
  pestaña. Solo el recorrido de una transicion confirmada es editable.
- Las excepciones de componentes fuera del plan solo usan kilometros. No existen reglas por
  tiempo ni excepciones por codigo para componentes gobernados por el plan.
- La semilla desde Maestro no completa componentes con codigos sin frecuencia ni elige entre
  valores contradictorios; esos casos permanecen pendientes de definicion humana.
- El conteo de impacto indica vehiculos de familias relacionadas; no promete una cifra
  final antes de que el worker recalcule.
- Solo se catalogan codigos presentes en Maestro o Plan. Incorporar codigos que aparezcan
  exclusivamente en Salidas requiere una ampliacion posterior del indice de revision.
- Las correcciones son funcionalidad nueva de la web y no paridad literal con Excel.
- Las frecuencias del plan sin un valor importado unico y positivo no se completan
  automaticamente; permanecen en Revisar hasta una decision humana.
- El grupo debe conservar al menos un codigo. Solo pueden agregarse codigos presentes en
  el catalogo cargado. Renombrar a un componente que ya existe se rechaza para evitar una
  fusion accidental; para mover codigos se abre el componente de destino.

## Verificacion

- `tests/core/test_component_management.py`: superposicion inmutable, equivalencias,
  frecuencia familiar, pertenencia a MP y agrupacion del plan.
- `tests/api/test_preventivos.py`: catalogo, plan familiar, correccion, auditoria, recalc y deshacer.
- `apps/web/tests/components.spec.ts`: recorrido visible, guardado y ancho movil con API
  simulada.
- `npm run smoke:components`: catalogo y detalle reales en escritorio/movil, bloqueando
  cualquier metodo de escritura.
- Las pruebas de `component-progress-v3` deben seguir pasando para asegurar que, sin
  correcciones activas, el resultado anterior no cambia.

En esta implementacion, `$allin-excel-ui` se uso solo como referencia de jerarquia,
paleta y legibilidad, y `$modificar-fichas-allin` no se uso para desarrollar la web.
