# Plan de reorganización gradual de Allin

Fecha inicial: 2026-11-04. Seguimiento actualizado: 2026-11-11. Etapas 0–3
completadas técnicamente. Mantenimiento, Flota, Datos y Alertas tienen sus vistas
canónicas implementadas; las comprobaciones transversales y sus límites se registran
en [el cierre técnico](../../reviews/reorganization-closure-2026-11-11.md).
Inicio conserva el selector visual aprobado (resumen con indicadores opcional).
La navegación nueva es predeterminada y se retira el selector temporal. La retirada
definitiva de interfaces clásicas, una entrega versionada y la validación con usuarios
nuevos no se dan por completadas.

Reorganizar la aplicación existente en Inicio, Alertas, Flota, Mantenimiento,
Catálogo y Datos. Cada tema tendrá una ubicación principal, con sus consultas,
acciones e historial conectados. Los resúmenes abrirán esos mismos detalles.

Este plan reorganiza la web actual. Es independiente de la migración de reglas
desde XLSM descrita en [migration.md](migration.md) y de las diferencias pendientes
de paridad. No convierte funciones pendientes del sistema legacy en funciones
terminadas. Las etapas siguientes son futuras; crear este plan no las ejecuta.

## 1. Forma de trabajo y alcance

- Mismo repositorio, stack y base de trabajo; sin crear otra aplicación ni otra
  base operativa que deba sincronizarse.
- Conservar una referencia estable del código y un respaldo privado de PostgreSQL
  antes de implementar. El último commit actual no representa todo el árbol local.
- Rama de implementación propuesta: `codex/reorganizacion-app`.
- Trabajar únicamente en esta copia: API/web 8002, PostgreSQL 5434,
  Compose `appallin-analisis`. Oficina, otra instalación y XLSM quedan fuera.
- Conservar cálculos de `allin_core`, importaciones, correcciones sobre Excel,
  auditoría, políticas, estados y publicaciones. Reorganizar una pantalla no cambia
  una frecuencia, clasificación, cantidad, compatibilidad ni vida asignada.
- Reutilizar formularios y lectores existentes. Extraer piezas comunes antes de
  sustituirlas; evitar copiar páginas enteras con lógica independiente.
- Cambiar etiquetas o rutas no renombra productos, componentes/sistemas, padrones
  ni identidades persistentes. Los ejemplos de las maquetas no se guardan como datos.
- Mantener los enlaces anteriores como adaptadores. Una lectura y un guardado
  tendrán una sola implementación operativa aunque existan varios accesos.
- Activar por etapas en esta copia, sin volver visible por defecto una pantalla
  incompleta. La transición puede tener una selección local de navegación actual
  o nueva; es temporal, de presentación y nunca modifica permisos.
- No planificar migraciones de esquema solo para renombrar menús. Si un recorrido
  necesita persistencia nueva, documentar el motivo y aplicar Alembic aditivo.

## 2. Distribución y autoridad de cada información

| Área principal | Contenido principal | Límite y accesos relacionados |
| --- | --- | --- |
| Inicio | Accesos ilustrados a las áreas, según el mockup aprobado del 2026-11-11 | Enlaza a consultas canónicas; añadir indicadores es opcional. |
| Alertas | Bandeja severa, evidencia, atención, historial y criterios de severidad | Un caso y sus acciones tienen una sola identidad; los indicadores de Inicio abren esta bandeja filtrada. |
| Flota | Vehículos, datos técnicos efectivos, estado de piezas, críticos, vida útil histórica y consumo de líquidos | Una ficha por padrón; una consulta del estado de piezas. La configuración del producto se abre en Catálogo. |
| Mantenimiento | Programación, proyección, demanda, MP ejecutados, intervenciones, campañas y planes preventivos | Un formulario por operación. El historial del bus enlaza al mismo trabajo o ejecución de campaña. |
| Catálogo | Componentes, códigos, variantes, sin clasificar, compatibilidad, frecuencias, control de salidas y catálogos técnicos | Una gestión por componente/sistema; sin un segundo editor de reglas en Flota o Datos. |
| Datos | Salidas ERP, Kilometraje, investigación de movimientos, importaciones y su historial | Lecturas operativas con filtros y paginación, no un administrador libre de PostgreSQL. |

Distinciones que deben mantenerse visibles:

- **Estado de piezas** responde qué ocurre en los buses; **Catálogo** define las
  reglas de los productos. La descripción destaca y el código queda debajo.
- La frecuencia del componente se configura en Catálogo. La secuencia, recorrido
  entre MPs e hitos extraordinarios se configuran en Mantenimiento → Planes.
- Mínimos y cupos se configuran en Catálogo → Control de salidas. Los umbrales de
  severidad pertenecen a Alertas → Criterios; no se muestran dos editores del mismo valor.
- Un tipo técnico y sus alias pertenecen al catálogo técnico. La corrección del
  motor, caja o chasis de un bus se realiza en su ficha y conserva su procedencia.
- La investigación completa de salidas repetidas queda en Datos. Sus casos severos
  aparecen en Alertas con acceso a la misma evidencia; no forman otra bandeja severa.
- Vida histórica por intervalos y consumo actual en los últimos 15.000 km son
  cálculos diferentes. No fusionar sus denominadores, referencias o históricos por
  compartir productos. Tampoco sustituir el detector histórico de líquidos por la
  comparación actual de Ficha ni reactivar compatibilidad prospectiva.

## 3. Destino de las vistas existentes

| Vista actual | Destino y tratamiento |
| --- | --- |
| Inicio como selector de módulos | Selector ilustrado de áreas aprobado; menú global siempre accesible. Resumen operativo opcional. |
| Alertas, configuración y atajo desde Preventivos | Conservar una bandeja en Alertas; mantener el filtro de MP del acceso antiguo. |
| Ficha → Vehículos y datos técnicos | Flota → Vehículos, conservando la ficha y la edición por atributo. |
| Ficha → Componentes y filtro Código | Flota → Estado de piezas, conservando código, descripción ERP y último uso por bus. |
| Ficha → Componentes críticos | Vista de críticos dentro de Estado de piezas; conservar comparación multicomponente por padrón. |
| Ficha → Consumo de líquidos | Flota → Consumo de líquidos, con su ranking e histórico bajo demanda. |
| Ficha → Intervenciones y campañas | Mantenimiento → Trabajos y Campañas; separar listados, reutilizar operaciones. |
| Preventivos → Vehículos, detalle y registro de MP | Mantenimiento → Programación; enlazar al mismo padrón de Flota y al formulario único de ejecución. |
| Proyección preventiva y demanda | Vista de previsión dentro de Programación, conservando páginas y publicación fija. |
| Componentes → Planes por familia | Mantenimiento → Planes preventivos. |
| Componentes controlados, Códigos ERP y mesa de variantes | Catálogo → Componentes y códigos; lista general de códigos como vista del mismo catálogo. |
| Pendientes de clasificación y sugerencias | Catálogo → Por clasificar; mostrar únicamente códigos sin clasificar. Otros problemas se explican en su configuración. |
| Historial de Componentes | Historial contextual del catálogo; mantener acceso al historial global auditado. |
| Análisis → Resumen y Salidas por componente | Datos → Salidas ERP: totales, costes referenciales, movimientos y filtros por componente/sistema. |
| Análisis → Vida histórica | Flota → Estado de piezas → Histórico. |
| Análisis → Salidas repetidas | Datos → Salidas ERP → Repeticiones. |
| Preventivos → Importaciones | Datos → Importaciones, con el mismo proceso de revisión y confirmación. |

Las nuevas URL usan como especificación `/app/flota`, `/app/mantenimiento`,
`/app/catalogo` y `/app/datos`, conservando `/app/alertas` e Inicio. La matriz exacta
está en el [inventario de etapa 1](app-reorganization-stage1.md), con parámetros,
regreso y continuidad de las consultas anteriores. Estas URL aún no están activadas.
Cambiar rutas de interfaz no exige renombrar los endpoints de negocio.

Cada adaptador preservará padrón, componente/sistema, código, periodo, publicación,
filtros, orden, página y detalle abierto cuando sean aplicables. Un enlace anterior
sin equivalente exacto conservará su consulta hasta disponer de reemplazo probado.

## 4. Etapas y condiciones para avanzar

### Etapa 0. Asegurar una versión recuperable

1. Revisar los cambios modificados y no seguidos. En la comprobación de esta fecha
   hay 292 archivos; el número es una referencia, no una lista autorizada para añadir.
2. Separar código/documentación de fuentes privadas, respaldos, secretos, logs y
   artefactos. Revisar cambios ajenos o de alcance incierto antes de consolidarlos.
3. Ejecutar las comprobaciones de línea base y registrar errores preexistentes.
4. Guardar el estado consolidado en commits revisables y etiquetar la referencia
   estable. No usar `git add .` indiscriminadamente ni descartar cambios locales.
5. Crear y verificar un respaldo de esta base: integridad y restauración en un
   destino aislado, sin sustituir la base operativa.
6. Crear la rama de reorganización. Anotar commit, revisión de esquema, publicación,
   fuentes y ubicación privada del respaldo. No configurar ni subir a un remoto
   como efecto secundario de esta tarea.

**Se avanza cuando:** el código actual y sus datos pueden recuperarse por separado,
el respaldo está verificado y la app actual tiene una línea base conocida.

### Etapa 1. Inventariar y cerrar los recorridos

1. Inventariar pantallas, formularios, diálogos, acciones, filtros y enlaces.
2. Asignar a cada uno: conservar, trasladar, unificar o sustituir; indicar destino,
   fuente de datos, permisos y editor responsable.
3. Completar la matriz de rutas antiguas/nuevas, parámetros y regreso.
4. Validar las etiquetas mediante tareas concretas: encontrar un bus, clasificar
   un código, cambiar una frecuencia, registrar una reparación, aplicar una campaña,
   investigar una alerta e importar Salidas.
5. Validar el mapa y un prototipo conectado. Identificar las etiquetas que requieran
   aclaración antes de extenderlas al código; no afirmar validación con usuarios
   nuevos si solo se ha revisado con el usuario actual.

**Se avanza cuando:** cada tarea tiene un destino inequívoco y ninguna función
existente carece de destino. Esta etapa decide la estructura, no cambia reglas.

### Etapa 2. Construir la navegación y los patrones compartidos

1. Introducir las seis entradas con barra lateral desplegada por defecto y botón
   pequeño para plegarla. Mantener navegación móvil y acceso por teclado.
2. Crear adaptadores de rutas que reutilicen inicialmente las vistas existentes.
   Evitar secciones vacías que aparenten estar disponibles.
3. Establecer encabezado compacto, filtros, listas, estados, formularios y acciones
   comunes con los colores/tokens actuales. Dar prioridad al contenido de trabajo.
4. Conservar la consulta de origen, abrir detalles y volver sin perder filtros ni
   borradores. No guardar formularios privados en la URL o almacenamiento de navegación.
5. Mantener carga por sección, publicación fija, cancelación y estado pequeño de
   actualizaciones. La navegación nueva no descargará todos los módulos al entrar.

**Se avanza cuando:** se puede recorrer la distribución nueva usando datos reales
de consulta y recuperar la distribución anterior sin tocar la base de datos.

### Etapa 3. Migrar Catálogo como primer recorrido completo

1. Unificar el acceso a Componentes y códigos; mostrar códigos ERP como otra
   vista del catálogo, con identidad de componente/sistema conservada.
2. Mantener Productos y uso, Frecuencias y Control de salidas como gestión única.
3. Integrar Por clasificar, sugerencias y asociación; conservar disponibilidad,
   variantes, patrones, descartes y códigos nuevos observados en Salidas.
4. Llevar los formularios extensos a páginas cuando facilite el recorrido; reservar
   diálogos para operaciones breves. Todos los accesos usarán el mismo editor.
5. Conservar frecuencias y mínimos efectivos y sus excepciones, auditoría, versiones
   y simulaciones. Renombrar una pestaña no adapta ni reemplaza datos operativos.

**Recorrido de aceptación:** localizar un código, clasificarlo, ubicarlo en variante,
consultar/editar uso o frecuencia, previsualizar y regresar a la misma consulta.
Las escrituras de prueba se verifican en datos aislados, no en movimientos ficticios
de la base de trabajo.

### Etapa 4. Reunir Mantenimiento

1. Integrar Preventivos y Proyección en Programación, separando estado actual y
   previsión mediante vistas reconocibles. Conservar demanda global y detalle paginado.
2. Reutilizar el formulario único de MP desde programación, vehículo y atajos.
3. Trasladar trabajos e intervenciones. Consultar su historial y registrar una
   reparación/reemplazo dentro del mismo espacio.
4. Dar a cada campaña una página con definición, participantes, ejecuciones e
   historial; desde un bus se abre esa misma campaña.
5. Trasladar Planes por familia a Planes preventivos, conservando sus operaciones.
6. Mantener cantidad, km automático/editable, vida asignada, observaciones,
   anulación auditada, concurrencia y actualización por worker.

**Recorrido de aceptación:** crear una campaña de ejemplo en datos aislados,
registrar una ejecución, consultar el trabajo y ver su efecto publicado en el bus.
No debe crear consumo ni salidas ERP ficticias.

### Etapa 5. Unificar Flota

1. Mantener una ficha canónica por padrón con estado, mantenimiento, historial y
   datos técnicos. Los accesos desde otras áreas abrirán la misma entidad.
2. Reunir consulta por componente/código y comparación de críticos en Estado de piezas.
3. Integrar Vida histórica como vista histórica, manteniendo separados los intervalos
   completos y el uso abierto actual. Conservar evidencia y publicaciones de origen.
4. Conectar Consumo de líquidos sin cambiar galones US, ventana de 15.000 km,
   referencias comparables, exclusión del propio bus y tratamiento de faltantes.
5. Usar enlaces a Catálogo y Mantenimiento con contexto y regreso, sin editores paralelos.

**Recorrido de aceptación:** buscar un código en toda la flota, abrir su último uso
en un bus, consultar histórico/evidencia y volver a los mismos filtros y página.

### Etapa 6. Reunir Datos e importaciones

1. Trasladar Salidas, sus resúmenes y las investigaciones por componente a la misma
   consulta de movimientos. Las diferencias de vista no crean cálculos independientes.
2. Integrar Salidas repetidas como investigación completa, diferenciada de la
   bandeja severa y conservando los criterios históricos publicados.
3. Ofrecer consulta paginada de Kilometraje y procedencia. Si falta una lectura
   adecuada, añadir un contrato preparado/indexado antes de conectar la pantalla.
4. Trasladar Importaciones sin duplicar carga, validación ni confirmación. Mantener
   todas las fuentes actualmente admitidas, historial, lotes, revisiones y recuperación ante fallos.
5. Mostrar problemas de cobertura/calidad junto a sus fuentes y enlaces de corrección.

**Recorrido de aceptación:** revisar un archivo de ejemplo en un entorno aislado,
confirmarlo una sola vez y encontrar sus registros y publicación. En la base real,
las pruebas de consulta no importan archivos ni inventan movimientos.

### Etapa 7. Integrar Alertas e Inicio

1. Conservar la bandeja severa, episodios, atención, evidencia, configuración y fechas
   de vigilancia. No inicializar de nuevo reglas o activación durante la mudanza.
2. Conectar cada aviso a la ficha, producto, trabajo o investigación canónicos,
   conservando filtro y regreso. El acceso antiguo de MP conserva su alcance.
3. Conservar el Inicio ilustrado aprobado por el usuario. Cada tarjeta abre su
   área canónica; no replica tablas, formularios ni bandejas. El resumen con
   indicadores del plan inicial queda como mejora opcional.
4. Reutilizar resúmenes publicados. Mostrar corte y actualización de cada origen;
   no inventar una publicación común para módulos con publicaciones diferentes.
5. Mantener problemas de datos/frecuencia fuera de los casos severos.

**Recorrido de aceptación:** abrir Alertas desde Inicio, consultar un caso, ir al origen,
volver y registrar atención en datos aislados; un recálculo conserva caso y estado.

### Etapa 8. Retirar la interfaz anterior y consolidar

1. Revisar el inventario: todos los reemplazos deben estar verificados antes de
   retirar sus pantallas anteriores de la navegación.
2. Hacer predeterminada la nueva distribución, retirar la selección temporal y
   eliminar componentes/CSS sin uso con búsquedas de referencias y build.
3. Conservar adaptadores de enlaces antiguos útiles, endpoints compatibles,
   resultados publicados y auditorías. Retirar una pantalla no elimina su historia.
4. Archivar prototipos previos como referencias; mantener una especificación vigente
   dentro de la documentación del proyecto. No depender en ejecución de archivos
   externos de `.codex` ni cargar ejemplos como configuración real.
5. Consolidar commits por entrega, actualizar documentación y etiquetar la versión
   nueva verificada. No actualizar la instalación de oficina dentro de este plan.

**Se cierra cuando:** todos los recorridos acordados funcionan, la versión anterior
del código sigue recuperable y la app tiene un único recorrido principal por tarea.

## 5. Verificación y reversión por entrega

Cada etapa produce una entrega pequeña con pantallas afectadas, comparación antes/
después, comprobaciones y modo de retorno. No fijar fechas hasta terminar el inventario;
la unidad de avance es un recorrido completo que funciona y puede revisarse.

Comprobaciones compartidas:

- Buscadores de texto con `*` según [DEC-075](../../decisions/075-text-search-wildcards.md),
  también en vistas nuevas; conservar búsqueda habitual, selecciones y paginación.
- Mismo lote, cálculo y filtros para comparar valores, totales, orden y unidades.
- Datos ausentes no se transforman en cero; código sin regla no se presenta compatible.
- URL directa, recarga, Atrás/Adelante, filtros, página y detalle abierto conservados.
- Borradores conservados tras errores; 409 y razones obligatorias siguen vigentes.
- Consulta sin permisos de escritura; backend sigue aplicando autorización.
- Teclado, foco, Escape y escritorio/móvil; nombres largos y estados vacíos, carga y error.
- Consultas paginadas y evidencia bajo demanda; sin recorridos de fuentes ni una
  consulta por bus dentro de HTTP. Los cálculos prolongados siguen en el worker.
- Medir cargas habituales antes/después y usar los presupuestos de rendimiento
  existentes; una reorganización no debe reinstalar sondeos pesados ni cargas completas.
- No crear registros operativos de prueba en la base real; evidencias privadas ignoradas.

Ejecutar según el alcance: Python y pruebas web pertinentes, Ruff, build y formato
web. En integración completar las suites del proyecto y `alembic check`, con
PostgreSQL de esta copia. Documentar fallos preexistentes y no atribuirlos al cambio
sin comparación. Una modificación exclusivamente documental no necesita arrancar
servicios ni recalcular datos.

Reversión: desactivar el reemplazo de la sección afectada o volver a un commit
compatible, conservando los datos escritos desde la línea base. No restaurar
automáticamente el respaldo para deshacer una distribución visual. Los cambios de
esquema excepcionales deben incluir compatibilidad de lectura y su plan específico.

Documentación al implementar: actualizar navegación, identidad y contratos de cada
área afectada; API/arquitectura solo si cambian realmente. Registrar decisiones
estables en ADR y conservar las reglas vigentes en los contratos del núcleo.

## 6. Seguimiento

- [x] 0. Línea base, respaldo verificado y rama.
- [x] 1. Inventario, destinos y recorridos: revisión técnica y autorización del usuario para implementar.
- [x] 2. Navegación, adaptadores y patrones comunes.
- [x] 3. Catálogo y clasificación, incluidos catálogos técnicos (cierre técnico 2026-11-11).
- [ ] 4. Mantenimiento, trabajos, campañas y planes.
- [ ] 5. Flota, piezas, históricos y líquidos.
- [ ] 6. Datos e importaciones.
- [ ] 7. Alertas e Inicio.
- [ ] 8. Retirada de pantallas anteriores y cierre.

### Entrega de navegación y primer recorrido de Catálogo: 2026-11-04

El usuario autorizó implementar la navegación y completar primero Componentes,
manteniendo el estilo de los diseños previos. No se atribuye validación con usuarios
nuevos. Informe y comprobaciones: [entrega](../../reviews/reorganization-stage2-2026-11-04.md).

- Seis áreas con adaptadores a las consultas existentes, carga por sección y retorno
  a la navegación anterior. No se activan destinos cuyo lector aún falta.
- Componentes y Código ERP como páginas; mismos editores, formularios puntuales y
  contratos de escritura. Secciones Productos y uso, Frecuencias y Control de salidas.
- Consulta, selección, filtros múltiples, orden, página, recarga, historial y regreso;
  protección de borradores en memoria, incluidos errores 409 y descarte explícito.
- Por clasificar separado de la revisión amplia. Grupos ambiguos o sistema discordante
  conservan revisión por código, sin habilitar edición compartida.
- Etapa 3 queda abierta: este es el primer corte; falta trasladar la administración
  del catálogo técnico y cerrar todos los recorridos del área. Etapas 4–8 pendientes.
- No cambia esquema, reglas ni contratos HTTP. Sin importaciones, recálculos o
  escrituras de prueba en la base operativa; sin intervención en oficina ni remotos.

### Entrega documental de la etapa 1: 2026-11-04

- [Inventario y matriz](app-reorganization-stage1.md),
  [datos estructurados](app-reorganization-stage1.json) y
  [prototipo conectado](app-reorganization-stage1.html).
- 76 superficies, con acciones, formularios, fuentes, permisos, editor responsable
  y decisión de conservar/trasladar/unificar/sustituir; 31 destinos, incluida cuenta
  como utilidad sin URL propia. Ninguna función actual inventariada queda sin destino.
- 26 casos de adaptación cubren Inicio, las 20 vistas actuales, los detalles de Ficha
  y las selecciones `edit_code`, `edit_component`, `frequencyCode` y `compatibilityCode`.
- 48 claves de `useViewState` inventariadas, más identidades y parámetros leídos
  explícitamente, separados de estado local; 31 formularios
  con contrato de apertura/cierre en 21 casos, además del regreso entre áreas.
- Siete recorridos: encontrar bus, clasificar código, frecuencia, reparación,
  campaña, alerta e importación de Salidas. Prototipo verificado con Playwright:
  siete recorridos, 30 destinos con URL, regreso, historial, recarga, teclado y móvil.
- Dependencias de lectores, identidad, publicación y parámetros explícitas por etapa;
  no se activan destinos vacíos ni se sustituyen consultas por aproximaciones.
- Inventario, asignación y matriz completados. Mapa y etiquetas revisados técnicamente;
  **pendiente** contraste de uso con el usuario sobre el prototipo, con dudas de
  etiquetas identificadas. El checkbox global de etapa 1 permanece abierto por ese
  contraste, sin atribuir pruebas con usuarios que no se realizaron.
- Cambios exclusivamente documentales. No se alteraron app, reglas, datos, esquema,
  servicios de oficina ni referencias de recuperación. No se inició la etapa 2.

### Cierre de la etapa 0: 2026-11-04

- Commit consolidado: `4ff7c8ea8b06ca96b9688c7c74e233dd452f1576`.
- Etiqueta anotada: `pre-reorganizacion-app-20261104`.
- Rama creada y activa: `codex/reorganizacion-app`; `codex/analisis-base` conserva
  el commit consolidado. No se sobrescribieron referencias ni se configuraron remotos.
- Esquema operativo comprobado: `0039_alert_query_indexes`; Alembic sin diferencias,
  tanto en el origen como en la restauración aislada. No se aplicaron migraciones.
- Línea base: 413 pruebas Python, Ruff, build y formato aprobados. Web: 88/89 en
  el primer intento por un timeout; prueba aislada y suite completa con dos procesos
  aprobadas (89/89). Dos vulnerabilidades npm de severidad alta siguen pendientes.
- Respaldo privado: `data/local/reorganization-stage0-20261104/postgresql/database.dump`,
  dentro de esta copia. Restaurado en una base temporal separada de la operativa:
  66 tablas, 20.808.751 filas y 10 secuencias coincidentes; SHA-256 por tabla y archivo.
  El destino temporal se eliminó después de verificarlo.
- Lote vigente: `import-9fc8ec92-63d3-4ad6-8a4a-0e8ca3ca29e3`. Publicación preventiva:
  `4ce757d1-9d94-4de5-8722-bc2ebd1dc3c3`; compatibilidad, Alertas, fuentes,
  ubicaciones absolutas, huellas y recuperación en el
  [informe de etapa 0](../../reviews/reorganization-stage0-2026-11-04.md).
- Datos operativos, fuentes originales y legacy conservados. API/worker permanecieron
  detenidos; PostgreSQL se devolvió al estado detenido inicial. No se inició la etapa 1.


### Ajuste de Catálogo: retiro de excepciones por familia, 2026-11-04

Por solicitud del usuario, [DEC-076](../../decisions/076-retire-family-frequency-exceptions.md)
retira las excepciones antiguas de frecuencia por familia/código, su editor y la
acción de escritura. Se conservan general, variantes, códigos, compatibilidad y
planes. El retiro local tiene respaldo privado, auditoría y recálculo por worker;
[alcance y comprobaciones](../../reviews/retire-family-frequencies-2026-11-04.md).
Las etapas restantes conservan su estado; este ajuste no inicia otra etapa.


### Ajuste de Catálogo: clasificación independiente de MP, 2026-11-04

Por solicitud del usuario, [DEC-077](../../decisions/077-catalog-classification-independent-of-mp.md)
retira la comparación de clasificación con actividades de MP y su aviso en todo el
catálogo. Se conservan los conflictos reales del maestro y las asignaciones
operativas; los MP dejan de condicionar esta revisión. [Comprobaciones](../../reviews/catalog-ignore-mp-2026-11-04.md).
No cambia el estado de las etapas restantes del plan.


### Ajuste de Catálogo: frecuencia opcional sin exigencia por MP, 2026-11-04

[DEC-078](../../decisions/078-catalog-frequency-optional.md) retira el pendiente de
frecuencia causado únicamente por pertenecer a un MP. La ausencia se presenta como
«Sin frecuencia definida» y las reglas operativas explícitas conservan su revisión.
[Comprobaciones](../../reviews/catalog-optional-frequency-2026-11-04.md).
No cambia el estado de las etapas restantes del plan ni el cálculo de MP.


### Primer recorrido de Estado de piezas, 2026-11-04

El usuario autorizó adelantar esta vista de la etapa 5 tras los ajustes de Catálogo.
`/app/flota/estado-piezas` y su detalle reúnen componentes y códigos, estados por bus,
último registro, km y recorrido porcentual publicados, evidencia y regreso desde la
ficha y Catálogo. Se fija publicación, consulta y página; los lectores nuevos son
ampliaciones de los existentes. [DEC-079](../../decisions/079-fleet-parts-published-view.md)
y [comprobaciones](../../reviews/fleet-parts-2026-11-04.md).

La etapa 5 sigue abierta: no se atribuye la reorganización completa de Flota,
comparación, históricos ni líquidos a este corte. Catálogos técnicos y las etapas
restantes conservan sus pendientes. No cambia el plan de migración XLSM.

### Ficha canónica del bus, 2026-11-05

El usuario autorizó Resumen, Historial y Datos técnicos. Se reutilizan las fichas
publicadas, la evidencia de componentes, el historial actual de intervenciones y
el editor técnico. La ficha ofrece publicación fija, descripciones, filtros, páginas,
historial paginado de salidas y retorno desde Catálogo/Mantenimiento, sin duplicar
formularios ni editar datos durante la comprobación real. Ver
[DEC-080](../../decisions/080-canonical-fleet-vehicle.md) y
[entrega de la ficha](../../reviews/fleet-vehicle-2026-11-05.md).
En ese corte, comparación de críticos, vida histórica y líquidos conservaban su
distribución anterior. La comparación se entrega a continuación; no se marca la
etapa 5 como completada.

### Comparar críticos, 2026-11-05

El usuario autorizó continuar con la comparación de Flota. Se reorganiza el ranking
existente en `/app/flota/estado-piezas/criticos`: selector de identidades paginado y
plegable, tabla de buses y desglose por componentes con descripción, publicación
fija, evidencia compartida, recarga y retorno desde ficha/Catálogo. La API amplía
su lector con publicación opcional y descripciones de la página; no cambia núcleo,
esquema ni datos operativos. [Comprobaciones y límites](../../reviews/fleet-critical-2026-11-05.md).
Vida histórica, líquidos y los demás recorridos abiertos siguen pendientes. Este
corte no completa toda Flota ni inicia las etapas posteriores.

### Histórico por intervalos, 2026-11-05

El usuario autorizó implementar esta vista siguiendo el estilo de Flota. En
`/app/flota/estado-piezas/historico` se reorganiza el lector histórico: selección
desplegable con búsqueda `*`, filtros exactos, comparación por condición y grupos
paginados. Las filas abren intervalos y luego las dos salidas con sus descripciones,
fechas, OT y km. Publicación, páginas y detalle persisten en URL; se ofrece acceso
desde Estado de piezas con regreso a la consulta original.

La API admite fijar publicación y sigue el origen del producto histórico reutilizado
en los intervalos, igual que en sus resúmenes. No cambia reglas, esquema, frecuencias
ni datos operativos. El acceso anterior conserva su distribución. Ver
[comprobaciones](../../reviews/fleet-historical-2026-11-05.md).
Consumo de líquidos, cierre de Flota y demás etapas abiertas siguen pendientes.

### Consumo de líquidos, 2026-11-05

Por autorización del usuario se reorganiza `/app/flota/consumo-liquidos` con el
estilo de Flota: filtros compactos, búsqueda por bus/familia con `*`, tarjetas por
padrón, Ranking/Por revisar e indicadores. Histórico mensual y evidencia ERP se
reutilizan, cargados bajo demanda y conservando su ventana por mes. Publicación,
página y detalle persisten al recargar; Actualizar datos adopta la publicación nueva.

La API amplía opciones con publicación opcional y ranking con búsqueda antes de
conteo/página. Los promedios y posiciones globales se conservan. No cambian cálculo,
galones US, ventana de 15.000 km, reglas, fuentes ni esquema. El acceso clásico sigue
disponible. Ver [comprobaciones](../../reviews/fleet-liquids-2026-11-05.md).
El cierre transversal de Flota y las demás etapas abiertas siguen pendientes.

### Programación y previsión de Mantenimiento, primer corte

Se añade `/app/mantenimiento/programacion` con la cola inicial **Por atender**,
filtros de Preventivos, orden de prioridad, paginación y apertura de la ficha
operativa existente. La consulta permite fijar una publicación con
`scheduleCalculation`; el panel, el paquete preventivo y el resumen de Proyección
aceptan ese cálculo. El formulario conserva el plan operativo vigente y las
transiciones existentes. Se agregan el contador global de buses por atender y el
acceso del icono de cobertura a la publicación fijada.

`/app/mantenimiento/programacion/prevision` conserva los lectores existentes de
Proyección y añade pestañas visuales para Próximos MP y Demanda. Este corte todavía
reutiliza la composición clásica de Proyección para sus tarjetas, filas y demanda;
no se declaran terminados el rediseño completo del detalle/historial ni la carga
bajo demanda de todas sus secciones. Trabajos, campañas, Planes preventivos y el
cierre integral de la etapa 4 siguen pendientes. Sin cambios de esquema ni reglas.
Ver [comprobaciones](../../reviews/maintenance-schedule-2026-11-09.md).

### Programación unificada y selección histórica compatible, 2026-11-09

Se implementa un corte adicional autorizado dentro de la reorganización de
Mantenimiento. `/app/mantenimiento/programacion` ahora contiene Buses y Demanda de
repuestos; el antiguo acceso de Previsión redirige a la pestaña equivalente y
conserva publicación y páginas. Buses agrega filtros de horizonte 30/60/90 y fecha
estimada. Demanda agrega productos, desglose con evidencia de origen y necesidades
por resolver. La selección de código queda en `preventive-projection-v2` y sigue
DEC-081; el detalle del bus la expone sin sustituir el paquete de trabajo operativo.

Comprobaciones de este corte: 128 pruebas API/core del conjunto pertinente; otras
5 pruebas de worker/invalidation; el conjunto backend ampliado quedó en 131 pruebas
aprobadas. La suite de navegador quedó en 94 aprobadas con 4 workers tras actualizar
expectativas afectadas. Ruff, build, formato y `alembic check` correctos. El recálculo
`723b06b7-0f68-49f7-82ae-d204d7b898ac` se publicó y sus lectores devolvieron una
publicación coherente en comprobaciones GET-only. Tras el cierre de ese corte, la copia
se reinició al solicitarlo el usuario, con API saludable y Programación en HTTP 200.
El ajuste posterior del corte de fuentes se documenta en el informe. No se declara
terminada la etapa 4 completa. No hubo migración, commit, rama o remoto. Ver
[informe de este corte](../../reviews/maintenance-schedule-2026-11-09.md)
y [DEC-081](../../decisions/081-projection-compatible-history.md).

### Trabajos de Mantenimiento, 2026-11-10

Se implementa `/app/mantenimiento/trabajos` con filtros, páginas de 25 y detalle
abrible en toda la fila. Reutiliza registro y anulación existentes, cantidad,
kilometraje, vida, observaciones, versión y auditoría. Consulta y detalle persisten
al recargar y regresar desde Flota; se protegen borradores y respuestas inciertas.
Campañas conserva su presentación actual con acceso separado y no se declara
completada su reorganización. La etapa 4 permanece abierta.

API/core 12 aprobadas, navegador 6 aprobadas, Ruff, build, formato y esquema correctos.
La prueba ampliada del worker falla porque su fixture no alcanza la cobertura mínima
del corte vigente; queda documentada sin cambiar reglas en este corte. Comprobación
real GET-only con lista vacía; ejemplos exclusivamente interceptados.
Ver [entrega y límites](../../reviews/maintenance-work-2026-11-10.md).

### Corte preventivo según cobertura de fuentes, 2026-11-10

La fecha del nuevo cálculo queda limitada a la última fecha común con al menos 20
registros diarios en Salidas y Kilometraje; `FECHA_CORTE` manual anterior prevalece.
El lote actual fijó 2026-10-28 (263 salidas y 309 lecturas asociadas a la flota).
`preventive-status-v3`, cálculo `d77374bc-683d-46cd-b6f9-b58a929b4cd5`, publicado;
12 pruebas de estado preventivo y Ruff aprobados. Sin cambios DDL ni operativos.
Ver [informe](../../reviews/maintenance-schedule-2026-11-09.md).

### Campañas de Mantenimiento, 2026-11-10

Se reorganiza `/app/mantenimiento/campanas` con lista de 25, detalle de Definición,
Buses e Historial, búsqueda `*`, páginas independientes, filas completas y retorno
desde Trabajos/Flota. Reutiliza crear/editar y ejecutar campañas, versión, idempotencia,
auditoría y protección de borrador existentes. Los nuevos lectores son aditivos.

La consulta de buses usa solo padrones con registros de esa campaña. Compara la
definición actual con presencia de registros vigentes por componente/sistema/condición;
no inventa asignaciones previas ni acredita cantidades completadas. Los anulados
permanecen accesibles en el historial. Sin cambios de esquema ni reglas de frecuencia.

API/core: 17 aprobadas; navegador: 12 recorridos aprobados; Ruff, build, formato y
`alembic check` correctos. Consulta real GET-only: no hay campañas guardadas en esta
copia; ejemplos y escrituras únicamente interceptados o en bases de prueba aisladas.
La etapa 4 continúa abierta: quedan Planes preventivos y el cierre transversal.
Ver [entrega y límites](../../reviews/maintenance-campaigns-2026-11-10.md).

### Planes preventivos de Mantenimiento, 2026-11-10

Se implementa la combinación aprobada de opción 1 y ciclo actual en
`/app/mantenimiento/planes`: familia con buscador, secuencia con intervalos editables,
retorno y extraordinarios, contenido por MP o Todos. Repuestos e inspecciones/otros
trabajos se separan y paginan de forma independiente. La fila completa abre
actividad, referencias por descripción/código secundario, cantidades y sustitutos
del plan. Conserva URL, enlaces de revisión y regreso desde Catálogo.

El ciclo y los editores se comparten con la interfaz clásica; sin cambios de reglas,
API, esquema, importaciones ni datos operativos. Borradores protegidos y respuesta
incierta bloqueada. La etapa 4 sigue abierta para su validación transversal.
Ver [entrega y comprobaciones](../../reviews/maintenance-plans-2026-11-10.md).

### Salidas ERP en Datos, primer corte de etapa 6, 2026-11-10

Se implementa la opción 1 elegida en `/app/datos/salidas?view=movimientos`: tabla
paginada de 25 salidas netas clasificadas, filtros DEC-075, período inclusivo y detalle
abrible en toda la fila. La publicación queda fijada con `outputsCalculation`; lista,
detalle y cobertura siguen el producto publicado de Análisis, también si se reutiliza.
Flota y Catálogo ofrecen regreso seguro a la consulta. El menú reúne Movimientos,
Resumen y Por componente sin eliminar lectores o rutas clásicas.

No cambia conciliación, clasificación, fuentes, operaciones ni esquema. Importaciones,
Kilometraje y la reorganización completa de Repeticiones no se declaran terminados.
La etapa 6 y los cierres transversales continúan abiertos. Ver
[entrega y comprobaciones](../../reviews/data-outputs-2026-11-10.md).

### Repeticiones en Datos, 2026-11-10

Se reorganiza `/app/datos/salidas/repeticiones` como investigación paginada por
severidad publicada, con búsqueda DEC-075, fechas y filtros múltiples. Detalle
cargado al abrir, evidencia cronológica con descripción, cantidades/km y referencias,
páginas internas y regreso a la consulta desde Flota/Catálogo. Publicación fijada
mediante `repeatedCalculation`, cambio explícito y cobertura de fuentes coherente.

Los lectores se amplían de forma aditiva; el clásico conserva orden, páginas y
evidencia. No cambia la detección, los umbrales, las identidades/acciones de Alertas,
las fuentes ni el esquema. Ver [entrega](../../reviews/repeated-outputs-2026-11-10.md).

### Kilometraje en Datos, 2026-11-10

Se incorpora la tabla y ventana de historial de la opción 1. Consulta paginada
por padrón con filtros de familia, fecha y observación. El historial mantiene
el acumulado, el recorrido diario y las filas importadas que explican cada día.
Se fija el lote de la publicación y se conserva el contexto al regresar desde
la ficha del bus. Los lectores aprovechan el índice de lote, padrón y fecha.
La etapa 6 continúa con Importaciones y su cierre transversal.

### Importaciones en Datos, 2026-11-11

Se incorpora una presentación propia de Actualizar desde Excel e Historial,
reutilizando carga, revisión, confirmación y recuperación. Los informes distinguen
fuentes reemplazadas/conservadas y mantienen contexto al abrir/cerrar sus ventanas.
Se conserva el alcance existente de 20 cargas y 50 lotes recientes, indicado en
pantalla. Se suprime la carga del panel preventivo en esta ruta y se mantiene el
acceso clásico. Sin cambios de API, esquema ni reglas. La etapa 6 requiere aún su
cierre transversal; ver [comprobaciones y pendiente de pruebas del worker](../../reviews/data-imports-2026-11-11.md).

### Bandeja y criterios de Alertas, 2026-11-11

La presentación propia incorpora lista compacta, detalle con evidencia y atención,
regreso contextual y criterios ordenados por ámbito/tipos/umbrales/previsualización.
Se conserva la detección, los episodios, la activación y los umbrales; no se ejecuta
una activación ni se registran atenciones reales. `alertsCalculation` fija la
publicación al recargar, con resumen opcional por cálculo y error explícito si no
existe. Abrir/cerrar conserva página; los borradores se protegen y los envíos
inciertos se bloquean. La etapa 7 sigue abierta: este corte no incorpora el resumen
operativo de Inicio ni cierra toda la reorganización. Ver
[comprobaciones](../../reviews/alerts-workspace-2026-11-11.md).


### Cierre de pendientes revisados: 2026-11-11

- Registro y transiciones de MP protegen cambios ante Cancelar, X, Escape, clic
  fuera y navegación, reutilizando el guard compartido; no persisten borradores.
- Programación recupera `scheduleDetailTab`, `schedulePackageTab` y `schedulePart`
  sin borrar la página. El detalle enlaza a la ficha canónica y vuelve con
  `scheduleReturn`; Actualizar datos limpia detalles/páginas de la versión anterior.
- C24 trasladado a `/app/catalogo/tecnicos`, con valores, alias, búsqueda `*`, filtro
  por atributo, páginas y editor compartido. Datos técnicos mantiene su corrección.
- El icono de cobertura en Alertas sigue el origen preventivo capturado, no la
  última publicación. Una referencia ausente o inválida no se sustituye.
- Inicio abre la distribución nueva por defecto; botones temporales y CSS retirados.
  La interfaz clásica requerida por compatibilidad permanece por acceso explícito;
  su Inicio se carga de forma diferida, fuera del paquete inicial habitual.
- Se actualizan los datos sintéticos de importaciones para cumplir el umbral real
  de veinte registros, manteniendo los casos de retroceso, fallo y recuperación.
- Informe de pruebas, límites y evidencias: [cierre técnico](../../reviews/reorganization-closure-2026-11-11.md).
  No se modifica el plan de migración XLSM ni se autoriza una actualización de oficina.

### Panel de análisis personalizable, 2026-11-11

- [x] Entrada principal de Datos y de Inicio en `/app/datos/panel`; Resumen clásico compatible.
- [x] Seis tarjetas sobre resultados publicados, filtros comunes e identidades exactas.
- [x] Rejilla con edición protegida, arrastre, tamaño, teclado y preferencias locales.
- [x] Publicación fija, lectores independientes, profundización y regreso contextual.
- [x] Pruebas aisladas, comparación real de lectura y revisión de cuatro anchos.

Ver [DEC-082](../../decisions/082-local-analysis-dashboard.md) e
[informe de entrega](../../reviews/analysis-dashboard-2026-11-11.md).
Esta entrega sustituye el resumen de Análisis en la navegación habitual; no cierra
por sí sola toda la reorganización ni las pruebas de uso con personas nuevas.

### Interfaz definitiva y optimización, 2026-11-11

El usuario confirma retirar toda la presentación anterior, conservando la nueva
en la aplicación completa. Esta decisión sustituye los requisitos de interfaz
clásica de las entregas anteriores; sus lectores y contratos se conservan.

- [x] Una sola navegación y presentaciones canónicas, sin `layout=classic`.
- [x] Adaptación de enlaces anteriores con filtros, identidad y páginas equivalentes.
- [x] Retirada de pantallas reemplazadas; formularios y evidencias compartidos intactos.
- [x] Lecturas de lista acotadas, pantallas diferidas y sondeo único de publicaciones.
- [x] Regresiones de navegador migradas a los recorridos nuevos y pruebas SQL sin cargas por fila.

Ver [DEC-083](../../decisions/083-definitive-interface-and-read-efficiency.md) e
[informe de comprobaciones](../../reviews/definitive-interface-performance-2026-11-11.md).
La aceptación visual del usuario y las pruebas de uso con personas nuevas siguen
siendo verificaciones distintas de este cierre técnico.

### Ampliación del catálogo de análisis, 2026-11-11

- [x] Catálogo compartido de 390 opciones, 16 categorías y tipos visuales plegables.
- [x] 331 opciones con lectores publicados, filtros locales, tablas paginadas y CSV de página.
- [x] Se conservan IDs, seis tarjetas iniciales, geometría y preferencias locales.
- [ ] Migrar los hechos que requieren las otras 35 opciones; se muestran identificadas,
  sin valores sustitutos. No se declara completada su equivalencia XLSM.

Ver [matriz y límites](../../reviews/dashboard-complete-catalog-2026-11-11.md).

### Demanda histórica: criterio confirmado, 2026-11-12

Implementado y documentado en [DEC-085](../../decisions/085-historical-additional-demand.md):
la estimación de necesidades del
componente utiliza eventos históricos válidos tanto de nuevos como de reparados.
Se conserva su condición para trazabilidad. Toda la cantidad prevista se cubre
con productos nuevos `.N`; no se aplica el porcentaje histórico de nuevos para
reducirla. Ejemplo ilustrativo: si se estiman diez unidades a partir de un historial
de 60 nuevos y 40 reparados, se proyectan diez unidades nuevas.

El código `.N` se selecciona mediante el historial nuevo, activo y compatible del
padrón y, en su defecto, de la flota, conforme al criterio ya acordado. No se deduce
el código cambiando el sufijo de uno reparado. Sin candidato elegible, la necesidad
queda por resolver. Se mantienen los cálculos preventivos y datos operativos.

- [x] Producto de demanda histórica, exposición coincidente, ventana 12/24 meses y respaldo.
- [x] Descuento del MP por bus/componente/sistema/unidad; decimal y redondeo final por producto.
- [x] 24 lectores y tarjetas con filtros, tipos y clasificación existentes; evidencia paginada.
- [x] Publicación fija y compatibilidad con versiones anteriores sin reinterpretarlas.

Ver [informe y comprobaciones](../../reviews/historical-demand-2026-11-12.md).

### Contenedores intercambiables, 2026-11-12

- [x] Cuatro tipos: Indicadores, Gráficos, Tablas y matrices, Cronologías y calendarios.
- [x] Cambio de contenido en cabecera y cambio de tipo explícito con vista previa.
- [x] Geometría v1, filtros compatibles, borrador protegido y respaldo de sesión.
- [x] Selector con búsqueda `*`, categorías, teclado y diseño adaptable.
- [x] Regresión, build, formato, esquema y revisión visual de lectura en cuatro anchos.

Ver [DEC-086](../../decisions/086-analysis-container-types.md) y
[entrega](../../reviews/analysis-containers-2026-11-12.md). Esta mejora de presentación
no completa los hechos pendientes del catálogo ni modifica sus reglas de negocio.

### Vistas sectoriales predeterminadas, 2026-11-12

- [x] Flota y componentes, Mantenimiento y Repuestos en un selector común.
- [x] Mi distribución se conserva; adaptar plantillas requiere guardado explícito.
- [x] Selección en URL, filtros/publicación conservados y borrador protegido.
- [x] Lectores existentes, regresiones, build, formato, esquema y revisión real de lectura.

Ver [entrega y tarjetas elegidas](../../reviews/analysis-sector-views-2026-11-12.md).
