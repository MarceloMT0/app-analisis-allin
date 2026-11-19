# Ficha canónica del bus en Flota

Fecha: 2026-11-05. Entrega autorizada por el usuario para continuar la etapa 5.

## Resultado

`/app/flota/vehiculos/{padron}` organiza Resumen, Historial y Datos técnicos con el
estilo acordado: encabezado compacto, familia/estado operativo, kilometraje y
componentes por atender. El producto se reconoce por su descripción; el código y
la placa no ocupan las filas del resumen. Los resultados incompletos conservan
ausencias explícitas. Una fila o su control de teclado abren la evidencia compartida
de Estado de piezas, incluidas las cinco últimas salidas del componente.

Resumen prioriza vencidos, próximos y por revisar; permite ver todos, buscar con
`*`, filtrar sistema/estado y recorrer páginas de 25. La ficha publicada completa
del bus ya era el contrato existente: no se descarga toda la flota ni se consulta
por cada componente. Las descripciones se enriquecen conjuntamente desde el resumen
ERP del lote. El cálculo, frecuencia, porcentaje y saldo siguen siendo publicados.

Historial separa salidas ERP netas publicadas de intervenciones actuales, incluidas
anuladas. Cada lectura tiene páginas independientes y evidencia. La búsqueda de
salidas filtra antes de contar/paginar sobre el origen `analysis` de la publicación
seleccionada. El acceso de gestión reutiliza Intervenciones, filtrado por padrón;
mantenimiento abre su lector existente. No se duplican formularios de operaciones.

Datos técnicos reutiliza `VehicleTechnicalPanel`, sus validaciones, motivos,
versiones, conflictos y restauración. La administración global de catálogos no se
incluye en la nueva ficha. Un panel visitado permanece montado al cambiar sección,
incluso si falla una actualización de la ficha. El editor registra su borrador
para proteger una salida; un selector de navegación no cuenta como borrador.
Actualizar consulta el perfil técnico solo si no hay borradores en curso.

Publicación, filtros, páginas y evidencias abiertas se conservan en URL y tras
recargar. Una publicación nueva ofrece actualización explícita. Los trabajos y datos
técnicos mantienen su vigencia propia. El retorno interno `vehicleReturn` conserva
la ficha desde Catálogo/Mantenimiento; `partsReturn` conserva Estado de piezas.
La navegación anterior conserva su distribución y operaciones. Ver
[DEC-080](../decisions/080-canonical-fleet-vehicle.md).

## Comprobaciones

- 16 pruebas Python pertinentes de Ficha, publicaciones y lectores aprobadas;
  otras 15 no seleccionadas por el filtro. Incluyen origen reutilizado, publicación
  fija/default, búsqueda con `*` antes de paginar, otros buses excluidos, página
  vacía, límites y validación. No se ejecutó toda la suite Python.
- 54 pruebas web de Ficha y compatibilidad técnica aprobadas. Incluyen la ficha
  anterior y Estado de piezas, resumen paginado, descripciones, otro bus, historial
  y fuentes separadas, registro tras recargar, retorno validado desde Catálogo,
  publicación nueva sin reemplazo automático, móvil, teclado y editor técnico.
  El borrador conserva el valor después de cambiar pestaña y de un error 503 al
  actualizar; salir pide continuar o descartar. Las correcciones, restauraciones y
  errores 409 existentes se verifican con datos aislados.
- Tres pruebas adicionales de intervenciones aprobadas: campaña/ejecución,
  frecuencia ausente y kilometraje automático/editable. Total web de las suites
  afectadas: 57 aprobadas.
- Ruff, build y formato aprobados. Alembic sin diferencias, revisión
  `0039_alert_query_indexes`. No hay tablas o migraciones nuevas.
- La app integrada en 8002 se revisó con datos reales a 1440×1000 y 390×844.
  Resumen, salidas, intervenciones vacías, datos técnicos, evidencia, recarga y
  regresos desde Catálogo/Estado de piezas aprobados. Sin errores JavaScript ni
  solicitudes de escritura; móvil sin desbordamiento de página. Se compactaron
  controles e indicadores móviles después de revisar las capturas.
- Comparación PostgreSQL antes/después: 39 tablas operativas con huellas idénticas,
  secuencias y esquema sin cambios. No se registraron operaciones de prueba,
  auditorías o recálculos en la base real. Evidencias, huellas y capturas privadas:
  `data/local/fleet-vehicle-20261105/`, excluido de Git.

Una consulta de la ficha enriquecida se observó alrededor de 256 ms HTTP en una
ejecución; no se atribuye una mejora ni se extrapola a todos los buses. Las salidas
se consultan bajo demanda, con filtros por publicación/lote/padrón e índices existentes.

Se reinició solo el supervisor de esta copia para cargar los lectores. Un primer
arranque encontró el puerto aún en cierre; el siguiente arranque normal fue
satisfactorio, sin terminar procesos ajenos. La app quedó encendida en 8002 y
PostgreSQL 5434, base `allin_analisis`, conserva sus datos. La advertencia 404 del
favicon sigue siendo preexistente y no forma un fallo del recorrido verificado.

## Continuidad

Esta entrega completa el recorrido solicitado de la ficha, no la etapa 5 completa.
Críticos, vida histórica, líquidos, catálogos técnicos y los otros recorridos del
plan mantienen sus pendientes. La lista de vehículos conserva su lector existente.
No acredita paridad adicional con XLSM, instalación física de piezas ni pruebas de
uso con usuarios nuevos. Sin cambios en reglas, MP, fuentes, legacy, otra instalación,
oficina o remotos. No se crearon commits, etiquetas ni ramas en esta entrega y se
conservaron los cambios anteriores del árbol de trabajo.

### Posición del selector: 2026-11-05

Por solicitud del usuario se retira el formulario aislado de la barra superior.
«Cambiar padrón», junto al título, despliega el mismo campo y navegación exacta;
cerrado no repite el identificador. Escape o salir del control lo cierran, y sigue
disponible al consultar un padrón inexistente. En móvil se expande dentro de la
cabecera. Cuatro pruebas de la nueva ficha, build, formato y revisión en navegador
de escritorio/móvil aprobados; no hay cambios de backend, esquema o datos.
Evidencia privada en `data/local/vehicle-selector-20261105/`.

### Historial compacto: 2026-11-05

Se implementa la primera de las dos propuestas visuales aprobadas por el usuario:
encabezado «Historial», enlace «Gestionar trabajos», pestañas «Salidas ERP» y
«Trabajos», y búsqueda sin rótulo redundante en la barra de escritorio. Se retiran
las explicaciones generales. La tabla de salidas queda en Fecha/OT, Producto y
Cantidad; toda la fila y el botón del producto abren el mismo detalle.

El primer segmento de la descripción destaca y las referencias restantes se
presentan debajo con menor peso. No se adivinan marcas ni se eliminan fragmentos
de las descripciones originales. Código ERP, componente y sistema se consultan
en el detalle. Trabajos conserva condición, cantidad, vida asignada, estado y
observaciones. Se mantienen las fuentes independientes, publicación fija,
búsqueda con `*`, paginación, recarga y retorno.

Comprobaciones: cuatro pruebas web de la ficha aprobadas, build y formato
aprobados, Alembic sin diferencias. Revisión de la app integrada en 8002 a
1440×1000 y 390×844: tres columnas, apertura desde cantidad y por teclado,
metadatos del detalle, segunda página tras recargar, búsqueda `*ACEITE*TOTAL*`,
pestaña de trabajos y móvil sin desbordamiento de página. La tabla móvil conserva
desplazamiento interno; el buscador pasa a otra línea. Sin errores JavaScript ni
solicitudes de escritura en esta revisión. Capturas antes/después y registros
privados en `data/local/history-compact-20261105/`, excluido de Git.

Cambio de presentación sin modificaciones de API, esquema, datos operativos ni
legacy. Se conservan los cambios previos y la app queda disponible en 8002.

### Limpieza de Datos técnicos: 2026-11-05

Se retiran las instrucciones generales, la nota de persistencia de correcciones,
el estado habitual «Actualizado», su detalle de publicación y la fecha de fuente
al pie del panel técnico. Los grupos y controles Editar quedan directamente bajo
el título. Se conservan los avisos de actualización pendiente, cálculo o fallo;
el origen y cambios de cada campo, la restauración de Excel, los errores y los
borradores permanecen en el editor. Los otros paneles de compatibilidad conservan
su presentación de publicación completa.

Cinco pruebas existentes de edición/restauración, conflicto, creación de valor y
borradores entre pestañas aprobadas; build y formato aprobados. Navegador real en
8002: escritorio/móvil, edición/cancelación y origen bajo demanda, sin desbordamiento,
errores JavaScript ni escrituras. Avisos pendiente/fallido comprobados mediante
respuestas de lectura sustituidas solo en el navegador. Evidencia privada excluida
de Git en `data/local/technical-cleanup-20261105/`. Sin cambios de esquema, API,
reglas, datos operativos o legacy.

### Recuperación de la organización por sistemas

Por preferencia del usuario se recuperan las tarjetas de sistemas del resumen
anterior, compartiendo `VehicleSystemTiles` con la ficha clásica: icono, cantidad y
estados publicados. Abrir un sistema muestra sus componentes completos y «Todos
los sistemas» recupera las tarjetas. Debajo queda «Por atender en toda la ficha»
con contorno y cabecera cálidos, manteniendo descripción del producto y las
métricas y evidencia actuales. La búsqueda y los filtros recuperan todos los
resultados coincidentes, como en la organización anterior. El sistema abierto se
conserva en `busFocusedSystem`; cambiar sistema reinicia la página y conserva foco
de teclado. No se restauran datos, frecuencias ni reglas históricas de las capturas.

57 pruebas web de Ficha y compatibilidad técnica aprobadas; la prueba del resumen
comprueba también tarjetas, sistema vacío, estado vigente, teclado, recarga y
regreso. Build y formato aprobados. Navegador real en 8002 a 1440×1000 y 390×844:
ocho sistemas con cantidades coincidentes con la ficha publicada del padrón 2001,
Por atender, sistema Motor y recarga, descripción en evidencia, búsqueda con `*`,
foco al volver, Historial y Datos técnicos. Sin desbordamiento de página, errores
JavaScript ni solicitudes de escritura. Evidencias privadas excluidas de Git en
`data/local/vehicle-systems-20261105/`. Sin cambios de API, esquema, cálculos,
datos operativos, legacy ni otras instalaciones.

### Nombre del componente en las filas

Por solicitud del usuario, Resumen y las listas dentro de cada sistema muestran
solo el nombre del componente controlado como identidad principal de la fila.
La cabecera cambia a «Componente». La descripción del producto deja de repetirse
en la lista y se conserva al abrir la evidencia; buscar por descripción con `*`
sigue funcionando. Se mantiene sistema, fecha/OT, estado y métricas publicados.
Se retiran los estilos de descripción de fila que quedan sin uso.

Cuatro pruebas existentes de la ficha canónica, build y formato aprobados. La
prueba del resumen verifica el nombre del componente y la ausencia de descripción
en la fila, búsqueda por descripción y presencia de esta en el detalle tras clic
y recarga. Evidencia privada en `data/local/vehicle-component-label-20261105/`.
Sin cambios de API, esquema, reglas ni datos operativos.

### Cabecera anterior del padrón

Por solicitud del usuario, la cabecera reúne nuevamente imagen del bus e identidad
con cinco indicadores en una franja de escritorio. Recupera placa/familia,
marca/año/combustible y estados operativo/preventivo; muestra kilometraje/lectura,
próximo mantenimiento/km restantes, componentes relacionados, por atender y fecha
de corte publicada. Reutiliza los recursos de la ficha anterior y los campos del
lector actual. Cambiar padrón permanece desplegable dentro del bloque; no se
reintroduce un formulario aislado. Por atender sigue abriendo el resumen completo.

Cuatro pruebas de la ficha, build y formato aprobados. Navegador en 8002: imagen
cargada, identidad y mantenimiento coincidentes con el lector de la publicación
fijada, cinco indicadores, selector/Escape, Historial, Datos técnicos y acceso a
Por atender. Verificado en 1440 px y en 1024, 390 y 320 px sin desbordamiento;
incluye el formulario de padrón abierto en móvil. Sin errores JavaScript ni
solicitudes de escritura. Evidencias privadas excluidas de Git en
`data/local/vehicle-header-20261105/`. Sin cambios de API, esquema, datos o reglas;
no se recuperan los valores antiguos de la captura de referencia.
