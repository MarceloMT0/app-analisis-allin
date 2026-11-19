# Simplificación de Catálogo y clasificación de códigos

Ajuste solicitado por el usuario el 2026-11-04 sobre la reorganización local.

- Se retira Familia de los filtros y peticiones de Catálogo, en ambas distribuciones.
  Los parámetros heredados de URL o sesión se eliminan al abrir la vista; no siguen
  restringiendo resultados de forma invisible. Planes por familia conserva su selección
  operativa en Mantenimiento.
- Por clasificar conserva su alcance unclassified por la ruta, sin una insignia fija
  dentro de la fila de filtros ni un estado heredado que contradiga esa consulta.
- Código ERP concentra clasificación y equivalencias. Se retiran Datos de origen,
  Uso/Frecuencia y el resumen de reglas dentro del código. La gestión de uso y
  frecuencia permanece en Componentes, con sus editores existentes.
- Componente controlado usa un desplegable de la app con búsqueda independiente del
  valor elegido: palabras sin distinguir tildes/mayúsculas, comodín `*`, teclado,
  selección actual, conteo y resultados por bloques. Carga nombres y sistemas bajo
  demanda con el lector existente y `limit=1`, también desde un enlace directo.
  El error permite reintentar sin perder la búsqueda. Un nombre nuevo requiere una
  acción explícita y se asigna al guardar el código; el sistema no se infiere.

Se mantienen los contratos de clasificación, equivalencias, actividad, concurrencia
y auditoría. Los datos de procedencia e instantáneas siguen disponibles en las
respuestas de la API; retirarlos de la interfaz no elimina datos ni recalcula reglas.

Verificación: 107 pruebas web aprobadas y tres comprobaciones finales del selector
tras corregir el recorte del desplegable. Se incluyen página, diálogo, Escape y foco,
entrada directa, comodines/tildes, carga fallida/reintento, nombre nuevo y conflicto
409 sin reintentar la escritura ni perder la elección. Build, formato, Ruff y
Alembic aprobados; revisión `0039_alert_query_indexes`, sin cambio de esquema.

La revisión real en API/web 8002 comprobó campos retirados, limpieza de parámetros,
cinco opciones de componentes para una búsqueda representativa, independencia de
la búsqueda respecto del borrador, teclado y escritorio/móvil. Se comprobó con
`elementFromPoint` que las acciones del desplegable pueden pulsarse y no quedan
recortadas. Sin errores JavaScript ni intentos de escritura en esa verificación.
Hashes de 39 tablas operativas y secuencias iguales antes/después. Ninguna escritura
de prueba en PostgreSQL, modificación de fuentes/legacy, oficina, otra instalación
o remoto.

Evidencia privada ignorada: `data/local/catalog-refinement-20261104/`, con capturas,
pruebas, comparación de datos y arranque. Se conservaron los cambios previos y la
rama `codex/reorganizacion-app`. La app queda encendida mediante su supervisor normal.


## Ajuste posterior: detalle dedicado a clasificación

Por solicitud posterior del usuario se retira Códigos equivalentes y se limita el
editor a Componente controlado, Sistema y Guardar/Cancelar. También se retiran de
ese formulario las observaciones y la acción de disponibilidad; la casilla En uso
continúa en Productos y uso. El cambio se aplica a página y diálogo compartidos.
Guardar conserva las equivalencias leídas y `expected_version`; no cambia el
contrato de la API, las asociaciones almacenadas ni las reglas de negocio.

Verificación de este ajuste: build y formato aprobados; Alembic sin diferencias,
revisión `0039_alert_query_indexes`. La suite de Componentes aprobó 33 pruebas en
la primera ejecución; la nueva regresión del diálogo tenía un selector ambiguo
entre el filtro Sistema y el campo del editor. Se acotó al combobox y las dos
regresiones de preservación de equivalencias (página/diálogo) aprobaron al repetirlas.
La revisión real del editor en 8002 comprobó ambos campos, ausencia de secciones
retiradas, selector, teclado y ancho móvil; sin errores JavaScript ni escrituras.
Hashes de 39 tablas operativas y secuencias idénticos antes/después. La app integrada
sigue encendida y saludable. Evidencia privada ignorada:
`data/local/code-classification-only-20261104/`.


## Ajuste posterior: sistema según el componente elegido

Solicitud del usuario: completar automáticamente el sistema único, elegir entre
varios y permitir guardar sin sistema cuando el componente no tiene ninguno.
El lector añade `component_systems` completo antes de filtros/paginación y la regla
reutilizable de `allin_core` valida la clasificación. La API admite sistema vacío;
la corrección sin sistema se conserva como clasificada, incluidas sus equivalencias.
El editor compartido limpia el sistema al cambiar componente, muestra una elección
obligatoria solo si hay varios y bloquea el guardado durante carga/error de opciones.
Se conserva la creación explícita de nombres y la edición libre del sistema para
componentes sin sistemas conocidos. Por clasificar describe ahora la ausencia de
componente, dado que un sistema vacío puede ser válido.

Verificación: 466 pruebas Python y 41 pruebas web de Componentes aprobadas. Incluyen
persistencia y lectura sin sistema, elección ambigua rechazada sin escritura,
autocompletado, metadatos completos con consulta vacía, página/diálogo, conservación
de equivalencias, limpieza del sistema anterior y espera durante la carga. Build,
formato, Ruff y Alembic aprobados; esquema `0039_alert_query_indexes`, sin migración.
La revisión real de escritorio/móvil en 8002 comprobó los tres casos, incluido
`0112.0011.N`, con métodos de escritura bloqueados y sin errores JavaScript.
Se ajustó la alineación de los campos tras revisar las capturas. Hashes de 39 tablas
operativas y secuencias idénticos antes/después. API y worker reiniciados mediante
los scripts de esta copia; app saludable en 8002, PostgreSQL 5434/allin_analisis.
No se modificaron datos operativos, legacy, otra instalación, oficina ni remotos.
Evidencia privada ignorada: `data/local/component-system-selection-20261104/`.


## Ajuste posterior: elegir variante existente al clasificar

El detalle individual muestra Variante cuando el componente/sistema tiene variantes
activas. La asociación actual aparece elegida; se puede escoger otra o Sin variante.
Cambiar componente o sistema limpia la elección. Se conservan el selector de
componente y las reglas de sistema único/múltiple/opcional.
La lectura específica devuelve solo opciones y versiones. Guardar envía la elección
modificada dentro del POST de clasificación y comparte la transacción: conflictos
de clasificación, variante o política cancelan todo. Reutiliza `save_policy`, conserva
reglas propias y actividad, no crea variantes y no modifica otras equivalencias.
Sin una elección modificada se conserva la asociación anterior.

Verificación de esta entrega: 46 pruebas web de Componentes y 30 pruebas API de
compatibilidad aprobadas. Incluyen página/diálogo, un solo guardado, selección actual,
limpieza de destino, fallo/reintento, versiones obsoletas sin clasificación parcial,
variantes inactivas, persistencia, conservación de reglas propias y retirada explícita.
Build, formato, Ruff y Alembic aprobados; revisión `0039_alert_query_indexes` sin
cambio de esquema. Navegador real en 8002: dos variantes existentes de ACEITE MOTOR,
selección opcional, cambio de componente y escritorio/móvil, sin errores JavaScript
ni escrituras. Hashes de 39 tablas operativas y secuencias idénticos antes/después.
App integrada reiniciada con los scripts de esta copia y saludable en 8002; PG 5434,
allin_analisis. No se modificaron legacy, datos operativos, oficina, otra instalación
ni remotos. Evidencia privada ignorada: `data/local/code-variant-selection-20261104/`.


## Corrección: paginación visible en Por clasificar

La API ya servía bloques de 30 códigos, pero la vista de pendientes no dibujaba
controles de paginación y solo permitía acceder al primer bloque. Se incorpora un
contador de rango/total y Anterior/Siguiente. Por clasificar y revisión usan pasos
de 30; los catálogos generales conservan 50, mediante el mismo componente visual.
Se preservan offset en URL, búsqueda, filtros y bloqueo durante carga.

Verificación: cuatro pruebas de navegador recorren sin saltos 65 códigos simulados,
comprueban extremos, regreso, recarga, filtros, búsqueda que reinicia la página y
móvil en las rutas nueva/previa/revisión/códigos. Build, formato y Alembic aprobados;
revisión `0039_alert_query_indexes` sin cambios. Navegador real en 8002: contador
1–30 de 1,688, segundo bloque con 30 códigos distintos, regreso exacto al primero,
filtro unclassified y límite 30 conservados, paginación móvil visible. Cero errores
JavaScript o escrituras; API, esquema y datos operativos sin modificaciones.
Evidencia privada ignorada: `data/local/catalog-pagination-20261104/`.


## Auditoría del resto de Catálogo: resultados completos

Se revisaron Componentes controlados, Códigos ERP, Por clasificar, Revisión del catálogo,
Historial y las consultas internas del componente. Las cuatro listas principales tienen
paginación 50/50/30/30; la bandeja interna tiene bloques de 25. Variantes, códigos asociados,
frecuencias y reglas usan lecturas completas; el selector de componente ofrece Mostrar más.
Últimas salidas es una vista previa explícita de los 15 movimientos recientes.

Se encontró otro recorte: Historial general y su diálogo de componente pedían únicamente
los últimos 100 eventos y no ofrecían los anteriores. Se añade offset a la API conservando
su respuesta de lista, orden estable por fecha/id y límite predeterminado para clientes
anteriores. Ambos accesos web comparten lectura incremental de 50 y Mostrar más cambios,
sin techo de 100. La coincidencia por componente sigue sobre los eventos cargados y permite
cargar anteriores cuando aún no hay coincidencias. Acumular páginas mantiene protegidas
las revisiones antiguas frente a Deshacer y evita colisiones de caché entre página y diálogo.

Verificación: 55 pruebas web de Componentes y 31 de API de compatibilidad aprobadas.
Cubren grupos y códigos, revisión y navegación anterior, bandeja interna de tres páginas,
recarga/filtros, historial de 123 eventos con fechas iguales, revisiones repetidas, caché
compartida y cambios del componente posteriores al primer bloque de 100 eventos globales.
Build, formato, Ruff y Alembic aprobados; esquema `0039_alert_query_indexes` sin diferencias.
En navegador real 8002 se verificaron avance/regreso y páginas distintas de 925 componentes,
5,981 códigos, 1,688 sin clasificar y 1,767 pendientes de revisión. Historial se recorrió
hasta el final: 1,495 eventos en 30 bloques. La bandeja interna mostró páginas distintas
y controles móviles. Sin errores JavaScript ni escrituras; hashes de 39 tablas operativas
y secuencias idénticos antes/después. App integrada encendida mediante sus scripts propios,
PG 5434/allin_analisis, sin tocar legacy, oficina, otra instalación o remotos.
Evidencia privada ignorada: `data/local/catalog-pagination-audit-20261104/`.


## Con observaciones separada de Por clasificar y enlaces al problema

El usuario aprobó sustituir Revisión del catálogo por Con observaciones y excluir
sin clasificar. El lector filtra códigos con componente y advertencias vigentes antes
de paginar; conserva avisos que persisten tras una corrección. El contador no mezcla
la bandeja sin componente. La URL `codigos?view=revision` sigue funcionando; título,
breadcrumb y navegación priorizan esta variante sobre el rótulo genérico Códigos ERP.
Se eliminan filtros heredados incompatibles y se mantienen comodines y paginación.

El núcleo entrega observaciones tipadas y contexto: clasificación, advertencia del plan,
frecuencia vigente, familia/código, asociación o regla técnica, y padrones con datos
pendientes. La configuración actual conserva su precedencia y excluye avisos retirados
del respaldo importado; no se reintroducen advertencias ya resueltas. React convierte los
tipos a destinos sin interpretar mensajes. Cada enlace abre el editor del código, la
familia/actividad del plan, Frecuencias, la regla de compatibilidad del código o Datos
técnicos del vehículo afectado. La ausencia de una excepción de frecuencia por familia
abre directamente Editar excepción con esa familia y código, en vez del valor general.
El contexto muestra el motivo y permite volver a la búsqueda/filtros/página originales,
incluso tras recargar; no se guarda como filtro transitorio al volver desde el menú.

Verificación: suite general Python de 475 casos aprobada; tras afinar el destino por
familia, 74 casos específicos de catálogo/configuración/API aprobados. Se verificaron
63 casos web de Componentes (62 en suite y la regresión final de excepción por familia
repetida tras corregir el método del mock). La regresión comprueba que el guardado usa
family_frequency para la familia/código afectados, con su versión, sin editar la general.
Build, formato, Ruff y Alembic aprobados; esquema `0039_alert_query_indexes`, sin migración.

La comprobación real en 8002 encontró 79 códigos observados, ninguno sin clasificar;
47 observaciones de actividad y 50 de frecuencia antes del desglose de excepciones.
Se comprobó el contador y los 30 resultados por página, clasificación exacta, excepción
real de frecuencia por familia/código, retorno tras recarga y vista móvil. Los demás
tipos de destino se cubren en pruebas automatizadas; esta copia no presentaba casos
reales de esos tipos. Sin errores JavaScript ni escrituras. Hashes de 39 tablas operativas
y secuencias idénticos antes/después. Los servicios locales estaban apagados: se iniciaron
solo API/web 8002 y PG 5434/allin_analisis con sus scripts; la comprobación de esquema se
repitió al quedar disponible PostgreSQL. No hubo cambios en legacy, oficina, otra copia
ni remotos. La app queda encendida. Evidencia privada ignorada:
`data/local/catalog-observations-20261104/`.
