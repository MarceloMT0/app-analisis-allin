# Plan de reorganización gradual de Allin

Fecha: 2026-11-04. Estado: etapa 0 completada; etapas 1–8 pendientes.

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
| Inicio | Indicadores de flota, mantenimiento, consumo y alertas | Resume y enlaza; no mantiene tablas ni editores propios. |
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
| Inicio como selector de módulos | Sustituir por resumen operativo; menú global siempre accesible. |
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

Las nuevas URL pueden usar `/app/flota`, `/app/mantenimiento`, `/app/catalogo`
y `/app/datos`, conservando `/app/alertas` e Inicio. La matriz exacta se cerrará en
la etapa 1. Cambiar rutas de interfaz no exige renombrar los endpoints de negocio.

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
3. Sustituir Inicio como selector por un resumen compacto. Cada indicador conduce
   al detalle filtrado; no replica tablas, formularios ni bandejas completas.
4. Reutilizar resúmenes publicados. Mostrar corte y actualización de cada origen;
   no inventar una publicación común para módulos con publicaciones diferentes.
5. Mantener problemas de datos/frecuencia fuera de los casos severos.

**Recorrido de aceptación:** abrir un indicador, consultar una alerta, ir al origen,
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
- [ ] 1. Inventario, destinos y recorridos validados.
- [ ] 2. Navegación, adaptadores y patrones comunes.
- [ ] 3. Catálogo y clasificación.
- [ ] 4. Mantenimiento, trabajos, campañas y planes.
- [ ] 5. Flota, piezas, históricos y líquidos.
- [ ] 6. Datos e importaciones.
- [ ] 7. Alertas e Inicio.
- [ ] 8. Retirada de pantallas anteriores y cierre.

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
