# Comparar críticos en Flota

Fecha: 2026-11-05. Implementación autorizada por el usuario como siguiente vista de
la etapa 5. Se conservan los cambios anteriores del árbol de trabajo.

## Resultado

`/app/flota/estado-piezas/criticos` presenta una sola cabecera y un selector desplegable
de componentes. El selector pagina todos los resultados, busca con `*`, distingue
componente/sistema, conserva la selección entre páginas y limita a 20 identidades.
La opción de componentes de planes preventivos permanece secundaria y conserva la
selección manual al alternarla; no crea dependencia nueva de MP.

Refinamiento solicitado posteriormente el mismo día: el selector comienza cerrado
y muestra opciones en un desplegable con buscador, filtro de sistema, lista de
altura acotada, paginación y botón Listo. Apertura con clic/teclado, foco inicial
en búsqueda y cierre con Listo, Escape, Tab hacia fuera o clic exterior, conservando
selección. La casilla de planes deja paso a «Origen: Selección manual / Planes
preventivos», alineado a la derecha del selector en escritorio y debajo en móvil.
No ocupa el centro del listado ni muestra todos los componentes permanentemente.

Para este refinamiento se aprobaron las tres pruebas existentes de críticos,
adaptadas al desplegable y al selector de origen, build y formato. Navegador real:
inicio/recarga cerrados, comodín, foco, cierre, conservación de selección manual al
alternar planes, Escape del filtro anidado, escritorio y móvil sin desbordamiento.
Sin errores JavaScript o solicitudes de escritura. Evidencias privadas en
`data/local/critical-selector-20261105/`. Sin cambios de API, esquema ni datos.

La tabla agrupa por bus: familia/estado operativo, situación, mayor exceso en km y
mayor desfase porcentual. Cualquier parte de la fila despliega los componentes del
bus; el botón del padrón ofrece el mismo comportamiento por teclado. El desglose
presenta descripción de producto, estado, recorrido/frecuencia, vida consumida y
saldo, sin placa ni código ERP. Cualquier parte de una fila de componente abre el
detalle compartido con Estado de piezas, con descripción completa, códigos en
segundo plano y últimas cinco salidas del componente para ese bus.

No cambian criterios ni orden del núcleo. Un bus entra si al menos uno de los
componentes seleccionados coincide con Vencido, Próximo o Revisar; su desglose
conserva también otros estados relacionados de la selección. El mayor desfase es
el exceso sobre el 100 %, distinto del porcentaje completo de vida consumida.
Se mantienen familias y estados operativos múltiples y los cuatro órdenes previos.

## Publicación y recorrido

- `criticalCalculation` fija el cálculo; una publicación nueva solo se adopta al
  actualizar explícitamente. Se reutiliza el estado pequeño compartido.
- `critical` conserva las identidades y `criticalScope` la opción manual/planes.
  `criticalPickerOffset` pagina el selector; `offset` pagina los buses de 25 en 25.
- `criticalVehicle` repetido conserva los buses abiertos. `criticalPadron`,
  `criticalComponent` y `criticalSystem` reconstruyen la evidencia al recargar.
- Cambiar filtros reinicia la página de buses. Buscar en el selector reinicia
  únicamente su página. Las páginas y aperturas permiten Atrás/Adelante.
- Ficha canónica, historial del bus y Catálogo reciben `partsReturn`, validado por
  el componente existente. El regreso conserva selección, página y evidencia.
- La tabla móvil se desplaza dentro del panel y los filtros reutilizan su plegado.

El lector existente `GET /ficha/componentes/comparacion` añade `calculation_id`
opcional y `code_descriptions` para códigos de evidencia de la página. La selección
de publicación reutiliza el validador existente; omitirla conserva el último cálculo.
Las descripciones se consultan conjuntamente desde el resumen ERP/Maestro del lote,
sin consultas por bus ni recorridos individuales de Salidas. Sin nuevo esquema,
migraciones, operaciones editables o cambios de reglas; la ruta clásica se conserva.

## Comprobaciones

- 20 pruebas Python pertinentes aprobadas; 18 no seleccionadas. Incluyen lectores,
  núcleo de comparación, publicación fija/default, publicación inexistente,
  filtrado antes de paginar, límites y descripciones limitadas a la evidencia de
  la página. Bases temporales aisladas; no se ejecutó toda la suite Python.
- 57 pruebas web de Ficha y compatibilidad técnica aprobadas, incluidas tres nuevas
  de críticos: selector completo y comodín, homónimos por sistema y sistema vacío,
  límite de 20, filtros y vacío, recarga de página/detalle, teclado, retorno desde
  Catálogo, actualización explícita, error/reintento y selección manual/planes.
  Las tres de críticos se repitieron tras retirar la cabecera duplicada: aprobadas.
- Build, formato, Ruff y `alembic check` aprobados. Esquema sin diferencias;
  revisión existente `0039_alert_query_indexes`. Sin archivos de migración nuevos.
- App integrada en 8002 verificada a 1440×1000 y 390×844: una cabecera, catálogo
  paginado, búsqueda `*FILTRO*AIRE*`, lista y desglose, descripción coincidente con
  evidencia, recarga de detalle y segunda página, teclado y regreso desde ficha.
  Móvil sin desbordamiento de página, con desplazamiento interno de tabla.
  Sin errores JavaScript ni solicitudes de escritura en la revisión real.
- Primeros intentos de las pruebas nuevas detectaron datos incompletos en sus
  fixtures de evidencia/publicaciones; corregidos y comprobados en la ejecución
  final. No se identificó un fallo preexistente del recorrido. El favicon 404
  observado al abrir el navegador continúa siendo ajeno a esta entrega.

Evidencias, capturas antes/después y registros privados:
`data/local/fleet-critical-20261105/`, excluido de Git. Se reinició únicamente el
supervisor propio para cargar la ampliación del lector. La app queda encendida en
8002 con PostgreSQL 5434 y base `allin_analisis`; sin escrituras operativas, fuentes
o legacy modificados, otras instalaciones, oficina o remotos. Sin nuevos commits,
etiquetas ni ramas en esta entrega.

Vida histórica, líquidos y los demás recorridos pendientes conservan su alcance.
Este corte no completa toda la etapa 5 ni acredita paridad adicional con XLSM o
validación de uso con personas nuevas.

### Distinción de filas desplegadas

Por solicitud del usuario se recupera el contorno naranja que reúne el bus abierto
y su desglose. Cabecera cálida suave, área interior verde grisácea y sangría separan
el conjunto de las demás filas. Las esquinas superiores e inferiores delimitan el
mismo grupo y al cerrar desaparece el resaltado. No cambian datos o interacciones.

Tres pruebas de críticos, build y formato aprobados. Navegador real: contorno en
los cuatro lados con color común, cabecera/interior distintos, dos buses abiertos
independientemente, cierre con clic/teclado y apertura de evidencia; móvil sin
desbordamiento de página. Sin errores JavaScript ni solicitudes de escritura.
Capturas antes/después y registros privados en `data/local/critical-group-20261105/`.
