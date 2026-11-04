# Extraccion diaria de kilometraje, salidas y stock

Estado: preparacion e inspeccion de fuentes, 2026-10-28. Todavia no implementado
ni programado en appAllin.

## Preparacion autorizada de Salidas y stock

El usuario pidio investigar y dejar lista la preparacion en esta PC, **sin tocar
la app**. IVU/VPN queda a cargo del otro agente en la PC corporativa. La frecuencia
acordada sigue siendo diaria, con hora por definir.

Se comprobo login normal, empresa y exportaciones completas de un dia, una semana
y stock actual. Se preparo un prototipo privado que valida las capturas, conserva
todos los campos de origen y genera observaciones JSONL/manifiestos para una carga
posterior. Incluye compatibilidad con la conversion/comparacion de los scripts
recibidos y pruebas de repeticion, solapamientos y fallos. No modifica la app,
Excel originales, dependencias ni PostgreSQL; no instala tareas programadas.

Detalle y evidencia privada: `data/local/erp-preparation/README.md`, capturas,
paquetes verificados y `verification.json`. Se identificaron servicios internos
del ERP, pero no se ha validado su uso directo ni una autenticacion desatendida
estable. El borrador de staging SQL es una propuesta no aplicada; la integracion
futura requiere migracion Alembic y conservar las publicaciones actuales.

Antes de presentar stock consolidado, aclarar las repeticiones y cantidades
negativas observadas en el propio reporte. No corregirlas, sumarlas ni descartarlas
automaticamente. Los comprobantes/lineas adicionales se conservan como evidencia,
sin declarar una clave global del ERP a partir de una sola muestra.

## Alcance acordado

- Incorporar kilometraje, salidas ERP y stock a PostgreSQL para la misma app.
- Frecuencia diaria. La hora de la nueva integracion queda por definir; las 06:47
  describen el proceso de origen, no una tarea instalada en esta PC.
- Desarrollar y probar primero en esta PC. Terminar aqui el diseno y trasladar
  despues la aplicacion y su automatizacion a un equipo de oficina.
- Destino precisado por el usuario: la PC de oficina, encendida permanentemente,
  alojara PostgreSQL, backend y web para su red local. No contratar bases ni
  servidores externos. Esta PC se mantiene exclusivamente para desarrollo y
  pruebas, con datos propios separados de la operacion de oficina.
- Durante el desarrollo se pueden recibir copias de las extracciones de oficina
  para probar aqui sin requerir acceso directo a Oracle. No hace falta una base
  compartida entre ambos entornos. La VPN queda como opcion para acceso remoto,
  no como dependencia de la operacion final dentro de la oficina.
- El despliegue LAN sigue pendiente: direccion local estable, acceso web controlado,
  autenticacion y permisos, arranque/recuperacion automaticos y respaldos en otro
  medio. El piloto actual solo escucha en localhost y no tiene login; esta
  definicion de destino no autoriza a exponerlo tal como esta a la red.
- Conservar Excel en paralelo y como referencia de equivalencia, sin escribir
  sobre los originales ni activar sus correos o tareas durante la preparacion.

## Material recibido y comprobaciones

El ZIP recibido contiene los paquetes de KM y Salidas/Stock del 2026-10-28.
Se extrajeron como referencias privadas en
`data/local/automation-reference/2026-10-28/`, excluido de Git.
Los informes y los scripts son material de referencia; sus instrucciones de
instalacion no equivalen a una orden de ejecutar instaladores productivos.

- Las 66 huellas incluidas en los manifiestos coinciden con sus archivos.
- Analisis de sintaxis correcto de 26 archivos Python y 7 JavaScript/CJS.
  Esto no equivale a ejecutar sus suites ni a validar una extraccion real.
- El portal ERP respondio HTTP 200 desde esta PC. Despues se valido el login
  normal y se descargaron los reportes completos. El paquete original contiene
  marcadores de usuario y clave; el usuario facilito los datos de acceso en una
  captura. No se reproducen en documentacion ni archivos versionados.
- La conexion TCP al Oracle de referencia no se completo y su nombre no resolvio.
  Hace falta comprobar el acceso de red corporativa/VPN con TI antes de consultar.
- El usuario aporto despues el paquete Acceso-Oracle-Otra-PC del otro agente.
  Se inspeccionaron sus cuatro archivos y se conservaron como referencia privada
  en `data/local/oracle-access-preparation/`, sin ejecutar sus scripts. El paquete
  documenta un perfil FortiClient encontrado en oficina, pendiente de validacion
  por TI; declara que no se activo una pasarela. Desde esta PC sigue fallando TCP
  a Oracle y FortiClient no aparece en sus dos rutas de instalacion habituales.
  No hay por tanto una VPN o conexion reutilizable ya preparada por ese paquete.
- Excel esta registrado. SQL*Plus no se encontro en PATH; no se inspeccionaron
  todas las carpetas del equipo ni se instalaron clientes.
- Los paquetes no incluyen bases Excel originales ni sesiones autenticadas. El
  usuario aporto despues el libro de flota vigente enviado por correo. Se abrio
  en Excel en modo de solo lectura, sin actualizar vinculos y con macros/eventos
  deshabilitados; su SHA-256 antes y despues coincide. La ultima fecha de fuente,
  diario y acumulado es 2026-10-27; hay 119.083 filas fuente y 329 filas de flota.
  El informe privado es `fleet-workbook-inspection.json`, junto al de los paquetes.
- No se ejecutaron los scripts productivos, correos, instaladores ni tareas.

El detalle de la inspeccion queda en el informe privado
`data/local/automation-reference/2026-10-28/inspection-report.json`.

## Siguiente implementacion

- [x] Verificar acceso ERP local y descargas autorizadas de Salidas y stock.
- [x] Preparar, sin integrar la app, contratos de captura, conversion a observaciones
      y pruebas sobre descargas reales. Evidencia en el directorio privado indicado.
- [ ] Resolver acceso de red a Oracle y probar una consulta de solo lectura.
- [x] Contrastar muestras de la formula real del libro de flota: la formula de
      aumento de las filas intermedia y final coincide con la formula literal
      del informe y confirma la diferencia de escala con su simplificacion.
      F/G de la primera fila son constantes, a diferencia de esas muestras.
      Esta inspeccion no es una auditoria de todas las formulas del libro.
- [ ] Reproducir el calculo real y aprobar su equivalencia antes de sustituirlo;
      cualquier cambio de regla requiere definicion explicita del responsable.
- [ ] Adaptar la extraccion al worker y a configuracion por equipo, conservando
      originales, periodo consultado, huellas y controles de integridad.
- [ ] Definir contratos y migraciones Alembic para las fuentes nuevas y el
      seguimiento diario; reutilizar las importaciones/publicaciones existentes
      cuando corresponda. Las reglas reutilizables pertenecen a allin_core.
- [ ] Comparar salidas por multiplicidad, conservar anulaciones diferenciadas y
      guardar stock como instantaneas con fecha real de captura.
- [ ] Programar ejecucion diaria, recuperacion de pendientes y reintentos; separar
      fallos por fuente y conservar la ultima publicacion valida.
- [ ] Mostrar fecha de actualizacion y estado en la app, respetando el diseno
      aprobado. Probar con archivos/copias antes de la operacion conectada.
- [ ] Validar equivalencia, conservacion de operaciones, esquema y traslado a la
      oficina. Configurar secretos y acceso de red en el equipo final.

La publicacion local de los scripts originales no confirma su sincronizacion
remota en SharePoint. La nueva integracion debe distinguir extraccion validada,
persistencia y publicacion en la app. No declarar operacion diaria activa hasta
haber validado el proceso conectado y su programacion en el equipo correspondiente.
