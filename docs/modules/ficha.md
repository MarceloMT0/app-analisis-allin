# Ficha del vehiculo

Los filtros de consulta admiten varias familias y estados operativos en Por vehiculo y en la
comparacion de componentes criticos, varios sistemas en el catalogo de componentes y varias
familias y estados en la ficha de un componente. Dentro de un vehiculo, Sistema y Estado tambien
permiten varias opciones; los contadores de estado activan o desactivan cada opcion sin sustituir
las demas. Se aplica OR dentro de cada filtro y AND entre filtros. Sin seleccion no se restringe
esa dimension; los cambios de filtros paginados vuelven a la primera pagina.

La navegacion actual ofrece Vehiculos, Componentes en flota y Componentes criticos.
Vehiculos abre directamente la ficha del ultimo bus consultado en la sesion, o del primero
disponible. La cabecera compacta permite cambiar mediante padron exacto y **Abrir ficha**.
**Ver lista de vehiculos** conserva el acceso secundario a la lista y sus filtros.
Ver [rutas y regreso con filtros](../reference/navigation.md).

## Alcance del primer corte

Ficha es un modulo principal de la misma appAllin. Su primera version ofrece dos consultas
complementarias sobre datos ya importados y resultados publicados: **Vehiculos** y
**Componentes en flota**. No modifica Excel ni agrega campos operativos editables.

La pantalla permite:

- buscar exclusivamente por padron exacto y filtrar por familia y estado operativo;
- abrir la ficha desde cualquier parte de la fila;
- consultar identidad, kilometraje al corte, proximo MP y componentes que requieren
  atencion;
- filtrar componentes por texto, sistema y estado;
- abrir un componente para consultar ultimo registro, OT, kilometraje, codigo, condicion,
  frecuencia y recorrido respecto de la referencia.
- cambiar a **Componentes en flota**, buscar un Componente Controlado y consultar en que padrones
  aparece, sus estados, familias, frecuencias y ultimos registros.
- seleccionar varios componentes criticos y comparar los padrones con mayor desfase.

## Ficha por componente

DEC-036 agrega una lectura transversal del mismo snapshot. La identidad se forma con
`Componente Controlado + Sistema`, para no mezclar piezas homonimas de sistemas distintos.
La lista prioriza componentes con padrones Vencidos, Proximos o por Revisar. Su detalle
muestra tarjetas por padron, con familia, estado operativo, kilometraje actual, recorrido,
frecuencia y evidencia del ultimo cambio; la familia y el estado se pueden filtrar.

`allin_core.component_fleet_sheet` realiza la agrupacion y el orden determinista. FastAPI
obtiene los `vehicle-sheet-v1` del ultimo calculo publicado y aplica paginacion y filtros;
React no deriva estados ni porcentajes. Es una proyeccion de consulta, por lo que no agrega
una tabla ni exige recalcular los snapshots ya existentes.

## Comparacion de componentes criticos

DEC-037 agrega una consulta combinada, ahora accesible como vista propia **Componentes criticos** (DEC-056). La seleccion conserva la
identidad `Componente Controlado + Sistema`. Un padron se incluye cuando al menos uno de
los componentes relacionados coincide con las situaciones elegidas: Vencido, Proximo o
Revisar; Vencido queda marcado inicialmente. Si un componente seleccionado no pertenece
al plan ni tiene evidencia para ese padron, no se inventa una relacion ni se presenta como
vigente: el resumen indica cuantos de los seleccionados estan realmente relacionados.

El orden recomendado es determinista:

1. mayor cantidad de componentes seleccionados Vencidos;
2. mayor exceso porcentual sobre la frecuencia aplicable;
3. mayor exceso en kilometros;
4. padron.

Tambien se puede ordenar por porcentaje, exceso en km o padron. El porcentaje permite
comparar intervalos de distinta longitud; los km permanecen visibles para explicar la
magnitud real. Cada padron se despliega para mostrar estado, recorrido/frecuencia y exceso
de cada componente relacionado, y permite abrir la evidencia existente.

`build_critical_component_comparison` vive en `allin_core` y consume exclusivamente los
snapshots `vehicle-sheet-v1` publicados. La API filtra familia y estado operativo y pagina el
resultado ya ordenado; React no calcula un puntaje. Este corte no agrega pesos de
criticidad, listas guardadas ni programacion de reparaciones. Tampoco incorpora la vida
historica alternativa del perfil legacy: usa la frecuencia familiar ya publicada por
`component-progress-v3`.

## Presentacion por sistemas

La presentación modular aprobada el 2026-10-02 evoluciona la agrupación de DEC-035. Un resumen
compacto reúne ilustración del bus, identidad, kilometraje, próximo MP y cantidades. Cada
`Sistema` publicado aparece como un módulo con icono y conteos. Abrirlo muestra sus componentes
y **Todos los sistemas** vuelve al resumen. El sistema abierto se conserva en `focusedSystem`
en la URL y se reconstruye al recargar.

Debajo de los módulos, **Por atender en toda la ficha** reúne Vencido, Proximo y Revisar.
Con búsqueda o filtros activos se muestran todos los componentes coincidentes, incluidos
Vigente, Sin registro y Sin referencia. Cada fila abre el diálogo de evidencia existente.

Esta agrupacion pertenece solo a React: no reclasifica componentes, no altera las reglas
de atencion y no requiere una nueva columna ni recalculo.

## Seleccion de componentes

`allin_core.vehicle_sheet` incluye un componente cuando cumple por lo menos una de estas
condiciones:

1. pertenece a un cambio activo del plan de la familia del vehiculo; o
2. existe un movimiento ERP o una confirmacion valida de la app para ese componente y
   padron; o
3. esta configurado como control independiente fuera del plan y es compatible con la familia.

No se asignan al vehiculo todos los componentes del catalogo global. Un control independiente
compatible sin movimiento aparece como Sin registro. Si existe evidencia con un codigo marcado
como incompatible, aparece como Revisar. La seleccion usa la clasificacion efectiva publicada,
incluidos los ajustes operativos de Componentes.

## Estados del componente

- **Vencido**: el recorrido calculable alcanzo o supero la frecuencia aplicable.
- **Proximo**: esta dentro del umbral final del intervalo. El umbral procede del parametro
  `UMBRAL_PROXIMO_PCT`; ante un valor invalido se usa 10 %.
- **Vigente**: tiene evidencia y referencia valida, y aun no esta proximo.
- **Sin registro**: no existe una evidencia utilizable del ultimo cambio.
- **Sin referencia**: existe evidencia, pero falta una frecuencia valida.
- **Revisar**: la evidencia o correspondencia no permite un calculo confiable.
- **Inoperativo**: el vehiculo no esta operativo; no se presenta una vigencia engañosa.

Estos estados son del componente dentro de la Ficha. No sustituyen ni cambian los seis
filtros del estado preventivo del vehiculo.

## Calculo y publicacion

El worker construye `vehicle-sheet-v3` con la misma evidencia conservadora y la misma frecuencia
familiar de `component-progress-v3` para piezas del plan. La condicion ERP compartida sigue
DEC-058: `.R/.U` Reparado, otros codigos presentes Nuevo y prevalencia de Reparado en
eventos multicodigo. La condicion no elimina la advertencia de codigo instalado ambiguo.
Para controles independientes aplica
la frecuencia base o la excepcion exacta habilitada por codigo/familia. El documento tipado se guarda en
`derived_preventive_status.vehicle_component_sheet` y se publica atomica e inmutablemente
con el resultado preventivo. FastAPI solo consulta el snapshot; React solo lo presenta.

Endpoints de solo lectura:

- `GET /ficha/padrones`
- `GET /ficha/padrones/{padron}`
- `GET /ficha/componentes`
- `GET /ficha/componentes/detalle`

La columna se incorpora mediante la migracion `0008_ficha_vehiculo`.

## Limites y paridad pendiente

Esta version no declara equivalencia total con el perfil legacy Ficha. Aun faltan extraer
y validar, antes de incorporarlos:

- vida historica como referencia alternativa;
- variantes por condicion Nuevo/Reparado;
- estimacion de dias y fecha futura por kilometraje;
- criterios de overhaul;
- verificacion fisica y confirmacion de la pieza instalada;
- cumplimiento y engrase;
- decisiones sobre campos editables propios de Ficha.

Una salida ERP se muestra como evidencia del movimiento, no como comprobacion fisica de
instalacion. Los porcentajes expresan recorrido contra una frecuencia, no desgaste real.

## Pruebas

- `tests/core/test_vehicle_sheet.py`: seleccion, estados y umbral.
- `tests/core/test_component_fleet_sheet.py`: identidad, resumen y orden por padron.
- `tests/api/test_preventivos.py`: identidad y snapshot publicado.
- `apps/web/tests/ficha.spec.ts`: navegacion por fila, detalle, filtros, ausencia de
  escrituras, agrupacion/despliegue por sistemas, consulta por componente y vista movil.
- `npm run smoke:ficha`: datos reales en escritorio y movil, bloqueando toda escritura.
