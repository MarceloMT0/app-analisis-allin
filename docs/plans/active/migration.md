# Plan de migracion

Estado: activo. Objetivo: trasladar gradualmente los cuatro perfiles XLSM a appAllin, manteniendo Excel en paralelo hasta aprobar equivalencia, operacion y transferencia de autoridad. Las fases describen resultados esperados; una funcion implementada no equivale por si sola a cerrar su fase.

## Estado actual

- Fase 0 completada: entorno local, exclusiones, fuentes privadas y pruebas base.
- Fase 1 completada: primera migracion aplicada y primer lote importado de forma trazable.
- Fase 2 en curso: el calculo base de estado preventivo por padron ya fue extraido a `allin_core`, publicado por el worker y reconciliado sin diferencias contra la hoja tecnica `Preventivo`.
- La primera interfaz web ya permite busqueda, filtros, detalle, registro auditado de MP y atencion de alertas. El arranque integrado mantiene un worker para recalculos automaticos.
- La clasificacion operativa de componentes, codigos equivalentes y frecuencias familiares
  ya tiene un primer corte como seccion principal transversal, separado de Preventivos en
  la navegacion y separado de las importaciones en persistencia, con auditoria.
- Ficha tiene un primer corte navegable de solo lectura por vehiculo y por componente,
  basado en el mismo snapshot publicado por el worker con componentes del plan familiar o
  con movimientos registrados. Todavia no equivale al perfil legacy completo.
- DEC-062 agrega datos tecnicos editables por padron y compatibilidades explicitas por
  codigo, con publicacion independiente y carga inicial de aceites de motor. La siguiente
  entrega podra incorporar advertencias en MP, salidas ERP y proyeccion; no pertenecen
  al primer corte de compatibilidad. Ver [contrato](../../modules/technical-compatibility.md).
- Analisis ya ofrece General, Por componente, Vida historica y Salidas Repetidas. Vida historica
  publica estadisticas e intervalos ERP por condicion, familia y codigo; su contrato incluye
  diferencias de calidad documentadas frente al legacy y no implica paridad del panel completo.
  Componentes administra
  politicas de kilometraje y analisis; la Ficha incluye controles independientes configurados.
- Proyeccion tiene un primer corte de solo lectura: siguiente MP y demanda preventiva a 90 dias desde el snapshot del worker. La demanda historica externa y la paridad con el XLSM siguen pendientes.
- Fases 2 y 3 siguen abiertas hasta completar cumplimiento, engrase, verificacion por componentes y validar el piloto con el usuario. La interfaz inicial no implica paridad del tablero completo.

## Siguientes verificaciones documentadas

- Preparar la extraccion diaria de kilometraje, salidas y stock: desarrollo y
  pruebas en esta PC, traslado posterior a oficina. La inspeccion de paquetes,
  accesos pendientes y alcance estan en [el plan de extraccion diaria](daily-data-extraction.md).

- La interfaz simplificada de Componentes ya organiza productos/uso, frecuencias y consumo.
  Las variantes con nombre, herencia y excepciones tecnicas por codigo ya tienen persistencia
  y editor. DEC-067 incorpora la jerarquia de frecuencia codigo > variante > componente
  tambien dentro del plan; los valores anteriores por familia siguen como respaldo
  cuando no se ha definido la nueva configuracion.

- Completar y reconciliar cumplimiento, engrase y verificacion por componentes de Preventivos.
- Extraer y validar las reglas historicas faltantes de Ficha y Analisis antes de declarar paridad total.
- Extender Proyeccion con demanda historica y comparar el corte preventivo con las mismas fuentes Excel antes de declarar paridad.
- Validar con el usuario los cortes operativos y los cupos provisionales por familia.

La validacion de cada etapa exige pruebas del dominio, API e interfaz segun corresponda, comparacion con Excel bajo el mismo lote y corte, y aprobacion de cualquier diferencia funcional. [Equivalencia con Excel](../../reference/excel-equivalence.md) conserva las lineas base historicas. No registrar conteos de un lote como requisitos permanentes.

## Cambios pendientes de interfaz

Desde el 2026-10-21, por indicacion del usuario, registrar aqui sus nuevas
indicaciones de cambio como pendientes; aplicarlas cuando lo solicite expresamente.

Entrega de maqueta del 2026-10-21: el usuario solicito aplicar todos estos cambios
**solo al HTML por ahora**. Estan implementados en `componentes-prototipo-v5.html`,
incluida la jerarquia de frecuencias. En esa entrega las casillas quedaron abiertas para
su futura implementacion en la app; el traslado autorizado del 2026-10-22 se registra abajo.
La entrega posterior `componentes-prototipo-v6.html` aplica tambien la visibilidad
de codigos fuera de uso, la eliminacion de familias en frecuencias y su interfaz
simplificada. Segun la aclaracion del usuario, estos cambios son solo del HTML
local; no autorizaban entonces cambios en la app. Las funcionalidades del HTML v5 se conservan.
La version `componentes-prototipo-v7.html` agrega el bloque sencillo de Salidas
repetidas en Consumo, conservando los cambios anteriores del HTML.

- [x] Componentes > detalle > Productos y uso: reubicar o retirar de la zona central
  los controles «Ver inactivos» y «Actualizado / Detalle de actualización», segun la
  captura del usuario del 2026-10-20. Integrarlos en una ubicacion secundaria si se
  conservan, sin interrumpir la lista de variantes y codigos. Aplicado en la maqueta
  HTML v5; implementado tambien en la app el 2026-10-22.

- [x] Componentes > codigos: cambiar la etiqueta «Uso propio» por
  «Compatibilidad específica» cuando un codigo tenga una excepcion de compatibilidad
  respecto de su variante o componente. Acordado el 2026-10-21; aplicado en la maqueta
  HTML v5, implementado tambien en la app el 2026-10-22.

- [x] Componentes > compatibilidad > Motores permitidos: incluir «Eléctrico» como
  opcion seleccionable junto con FPT, Cummins, Weichai y MWM convertido, con la misma
  logica de compatibilidad que los demas motores. Quitar la casilla separada
  «No aplica a vehículos eléctricos» y su exclusion automatica en este flujo.
  Acordado el 2026-10-21; aplicado en la maqueta HTML v5, implementado tambien en la app el 2026-10-22. Al
  implementarse en la app, se ajustaron la regla inicial de electricos y sus pruebas;
  el contrato inicial conservaba «No aplica» hasta entonces.

- [x] Componentes > variantes: agregar «Eliminar variante» en el menu de opciones,
  tambien cuando contenga codigos. Al eliminarla, todos sus codigos, activos e
  inactivos, pasaran directamente al mismo componente, sin variante; conservaran
  su clasificacion en el componente, su estado y sus excepciones propias. No se
  eliminaran los codigos ni se enviaran a «Sin clasificar». Acordado el 2026-10-21;
  aplicado en la maqueta HTML v5, implementado tambien en la app el 2026-10-22.

- [x] Componentes > codigos: usar la casilla del codigo para indicar y cambiar su
  estado operativo: marcada = «En uso», desmarcada = «Fuera de uso» (nombres
  propuestos para activo/inactivo). Actualmente la casilla selecciona el codigo y
  muestra una barra que el usuario percibe como duplicada respecto del menu «⋯».
  El usuario aclaro que se puede prescindir de la seleccion multiple: eliminar esa
  funcion y su barra de acciones de grupo, sin introducir un control alternativo de
  seleccion multiple. La casilla se usara solo para el estado. Las acciones
  individuales del codigo seguiran en su menu «⋯»; conservar el arrastre individual
  y la clasificacion rapida por sugerencia.
  Cambiar el estado conservara su componente, variante, compatibilidad e historial.
  Acordado el 2026-10-21; aplicado en la maqueta HTML v5, implementado tambien en la app el 2026-10-22.

- [x] HTML local > codigos: al marcar un codigo «Fuera de uso», mantenerlo
  visible en su ubicacion actual, identificado claramente con esa etiqueta y su
  casilla desmarcada. No ocultarlo automaticamente ni exigir «Ver inactivos» para
  encontrarlo. Permitir reactivarlo desde la misma tarjeta y conservar su
  componente, variante, compatibilidad, frecuencias e historial. Esta indicacion
  actualiza el comportamiento de visibilidad anterior; aplicado en el HTML v6.

- [x] Componentes > Frecuencias: frecuencia general del componente con excepciones
  opcionales por variante y por codigo. Prioridad: codigo > variante > componente;
  los codigos sin variante heredan del componente. Indicar el origen del valor
  efectivo y permitir restaurar la herencia.
  Cambiar un padre actualiza los valores heredados y conserva las excepciones
  explicitas. Al eliminar una variante, conservar las frecuencias propias de los
  codigos y recalcular su herencia desde el componente. Acordado el 2026-10-21;
  aplicado en la maqueta HTML v5, implementado tambien en la app el 2026-10-22.

- [x] HTML local > Frecuencias: quitar el selector de familias, la opcion de
  agregar familias y las frecuencias/excepciones por familia. La frecuencia se
  configura por variante; las variantes se asignan a familias segun sus
  caracteristicas. No pedir una segunda frecuencia para cada familia. Esta
  indicacion sustituye el contexto por familia del HTML v5; las opciones de
  frecuencia general del componente y excepciones por codigo no fueron retiradas
  por esta solicitud. Aplicado en el HTML v6, sin cambios en la app.

- [x] HTML local > Frecuencias: interfaz por tarjetas, equivalente a Productos y
  uso. Frecuencia general compacta, tarjetas por variante, codigos desplegables
  dentro de su variante y edicion puntual en la misma tarjeta. Mostrar el origen
  del valor y ofrecer «Usar general» o «Usar variante» solo si existe una excepcion.
  Para componentes sin variantes, mostrar directamente sus codigos. Referencias:
  edicion de variantes de Shopify y divulgacion progresiva de Carbon. Aplicado en
  el HTML v6; verificado en Chromium con herencia, excepciones, persistencia,
  reactivacion, eliminacion de variantes y vista movil a 320/390 px.

- [x] HTML local > Consumo: representar el control de Salidas repetidas que ya
  existe en la app; el HTML v6 solo muestra ultimas salidas y no configura este
  control. Propuesta a partir de la consulta del usuario: seccion «Salidas
  repetidas», con tratamiento por piezas, unidades instaladas o liquidos y solo
  los campos pertinentes. Para unidades instaladas, mostrar capacidad fisica y
  ventana; para liquidos, unidad, ventana y margen sobre consumo de referencia.
  Mostrar los criterios vigentes de piezas ordinarias (20 dias o menos, o menos
  del 75 % de la frecuencia), sin presentarlos como parametros ya editables en
  la app. Mantener visible la diferencia entre frecuencia de cambio y criterio
  de alerta. La referencia de liquidos se calcula; no inventar un limite fijo
  en litros. Aplicado en el HTML v7, sin cambios en la app: resumen del criterio
  y boton Editar, tres tipos seleccionables y campos condicionales; ajustes
  secundarios en «Mas opciones». Ejemplos de aceite, filtro y baterias. Guardar,
  Cancelar, Deshacer y persistencia local; verificados en Chromium y movil
  320/390 px. Editar el control no altera frecuencias ni cantidades/unidades de
  las salidas del ejemplo.

## Traslado del HTML a la app (2026-10-22)

El usuario autorizo posteriormente implementar el HTML en la pagina local de Allin,
con sus colores y la distribucion, menus y formas de edicion del prototipo v7.
Esta autorizacion sustituye el alcance solo HTML de los apartados historicos anteriores.

- [x] Mesa con Sin clasificar a la izquierda, contenedores de variantes y codigos
  directos; sugerencias unificadas, asociar, descartar/restaurar, arrastrar y mover.
- [x] Casilla En uso, fuera de uso siempre visible, sin seleccion multiple. Menus
  contextuales con cierre exterior/Escape, cambios puntuales y publicacion discreta.
- [x] Compatibilidad general, por variante y especifica por codigo; Electrico como
  opcion normal. Normalizacion de la exclusion inicial aplicada con informe privado
  e idempotencia comprobada; sin modificar descripciones o fuentes Excel.
- [x] Crear, renombrar y eliminar variante conservando sus codigos, estados y reglas
  propias en el componente. Desasociar conserva el contenedor aunque quede vacio.
- [x] Frecuencias generales, por variante y por codigo con edicion en la tarjeta,
  herencia y restauracion. Sin selector de familia; diferencias anteriores consultables.
- [x] Consumo con resumen, tres tipos de control, campos condicionales y ajustes
  secundarios; ultimas salidas reales. Se conservan reglas anteriores hasta guardar
  explicitamente la configuracion general.
- [x] Migracion 0023, contratos, auditoria y control de concurrencia; worker con
  frecuencias actuales y control general aplicable a nuevas familias. Pruebas de
  dominio/API/worker e interfaz; revision local con datos reales y pantalla movil.

Ver DEC-067 y contratos de Componentes, compatibilidad, API y navegacion. El HTML
permanece como referencia; los cambios operativos de la app se guardan en PostgreSQL,
no en localStorage ni en archivos privados del prototipo.

## Cuestiones tecnicas observadas

- Auditoria de rendimiento local del 2026-10-22 completada, con mediciones HTTP,
  navegador, perfiles Python y planes SELECT de PostgreSQL. Consultar el
  [informe y prioridades](../../reviews/performance-audit-2026-10-22.md).
  Las optimizaciones siguen propuestas: empezar por lecturas repetidas de Componentes
  y carga progresiva de Proyeccion; conservar los contratos y comparar antes/despues.

- `packages/allin_imports/src/allin_imports/upload.py` importa `allin_core`, pero
  `packages/allin_imports/pyproject.toml` no declara esa dependencia directa. Revisar el
  manifiesto cuando se trabaje en empaquetado; este ordenamiento documental no cambia dependencias.
- `apps/web/vite.config.ts` proxifica `/preventivos` y `/health`, mientras Ficha y Analisis
  consultan `/ficha` y `/analisis`. La app integrada sirve todo desde el mismo origen, pero
  el modo de desarrollo Vite requiere revisar esas rutas antes de probar esos modulos.

## Fase 0: preparacion

- Inicializar Git y revisar exclusiones.
- Registrar el piloto confirmado de Preventivos y sus escrituras iniciales.
- Instalar `uv` e iniciar Docker Desktop.
- Crear `pyproject.toml`, lockfiles y Compose de PostgreSQL cuando comience la implementacion.
- Definir muestras anonimizadas y linea base de equivalencia.

Resultado: proyecto reproducible sin cambiar el sistema XLSM.

## Fase 1: contratos e importacion

- Inventariar las fuentes requeridas por el primer perfil.
- Definir lotes de importacion, checksums y errores estructurados.
- Crear modelos iniciales y migraciones.
- Importar en modo de solo lectura.

Resultado: PostgreSQL contiene un snapshot trazable de las fuentes seleccionadas.

## Fase 2: primer corte vertical

- Extraer solo las funciones necesarias del primer perfil a `allin_core`.
- Mantener adaptadores temporales para comparar con Excel.
- Exponer una API de lectura.
- Construir un dashboard funcional, no solo un mockup.
- Reconciliar resultados contra el XLSM.

Resultado: una vista local equivalente y navegable.

## Fase 3: escritura operativa

- Implementar los campos editables y el usuario local confirmados para el piloto.
- Crear tablas operativas separadas de importaciones y calculos.
- Implementar auditoria, version de concurrencia y validaciones de backend.
- Probar conflictos y recuperacion.
- Validar con casos reales las correcciones de componentes antes de transferir autoridad
  desde los maestros Excel.

Resultado: escritura segura sin modificar fuentes Excel.

## Fase 4: resto de modulos

Migrar perfil por perfil. Reutilizar el nucleo comun de eventos, componentes visuales y contratos; no copiar soluciones entre rutas.

Cada perfil requiere:

- Pruebas del dominio.
- API.
- Interfaz.
- Paridad.
- Aprobacion antes de avanzar.

## Fase 5: entorno online

- Containerizar API y worker cuando el nucleo sea portable y exista paridad suficiente.
- Crear staging con datos anonimizados.
- Separar frontend estatico, API y worker; configurar PostgreSQL administrado, almacenamiento de objetos, HTTPS e identidad OIDC.
- Ejecutar migraciones y pruebas de restauracion.
- Realizar un piloto con usuarios limitados.

Proveedor de identidad y hosting: **Por confirmar**. La configuracion local sin login no se publica en red.

## Fase 6: transferencia de autoridad

Transferir la fuente de verdad explicitamente por tabla o proceso. Mantener Excel disponible hasta que la operacion, equivalencia, permisos, respaldos y soporte hayan sido aprobados.

## Criterio para el primer piloto

El piloto confirmado es Preventivos por padron. Debe probar lectura, calculo, filtros, tabla, estados, registro de MP y gestion de alertas. Su contrato y la distincion entre objetivo y cobertura actual se detallan en [el piloto](../../modules/preventivos/pilot.md).
