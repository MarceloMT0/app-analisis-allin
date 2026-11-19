# Trabajos de Mantenimiento, 2026-11-10

Ruta nueva: `/app/mantenimiento/trabajos`.

## Entrega

- Lista de reparaciones y reemplazos actuales, ordenados por fecha descendente;
  componente controlado destacado, padrón, fecha, tipo y estado. Las cantidades,
  vida asignada, kilometraje, código opcional y observaciones quedan en el detalle.
- Filtros por búsqueda DEC-075, componente/sistema exactos, tipo, estado y fechas.
  El servidor filtra y cuenta antes de paginar de 25 en 25. La lista incluye anulados
  inicialmente y conserva los enlaces clásicos con `padron` exacto o con comodines.
- Fila completa abrible y botón accesible por teclado. Detalle bajo demanda mediante
  `GET /ficha/intervenciones/registros/{uuid}`. Cierre por X, Escape y fuera; restaura
  página y foco. Consulta, página y trabajo abierto persisten en URL y al recargar.
- Reutiliza `InterventionForm` y `InterventionAnnul`, compartidos con las operaciones
  anteriores. Conserva cantidad, fecha, km automático/editable, vida, observaciones,
  idempotencia y control de versión. Borradores protegidos y envío bloqueado tras
  resultado incierto; no hay reintentos automáticos de escrituras.
- `workReturn` permite volver desde Flota a la misma consulta y detalle. Solo acepta
  `/app/mantenimiento/trabajos` con consulta, sin origen externo ni barras invertidas.
  El detalle de trabajos del historial del bus ofrece el acceso canónico.
- El menú distingue Trabajos y Campañas. Campañas conserva su presentación y operaciones
  existentes en `/app/mantenimiento/campanas`; aún no es la página completa propuesta
  de campaña/participantes/ejecuciones. La navegación anterior conserva su pantalla conjunta.

## Comprobaciones

- Línea base: 6 pruebas API de intervenciones y 3 de navegador aprobadas.
- Después del cambio: 12 pruebas API/core aprobadas; 6 de navegador y una de
  equivalencia de búsqueda DEC-075 aprobadas (7 en el conjunto web).
  Incluyen más de 25 registros, filtros antes de paginar, sistema vacío exacto,
  búsqueda con comodines, errores 422/404, consulta sin escrituras, segunda página,
  recarga con detalle, foco, teclado, cierre exterior, borrador, guardado interceptado,
  error incierto y conflicto 409 sin perder motivo.
  Verifica también el regreso desde Flota y que solo Trabajos figure seleccionado
  en la navegación local.
- Ruff global, build TypeScript/Vite, formato y `alembic check` aprobados;
  no se requieren operaciones DDL.
- Prueba ampliada del worker: 1 fallo porque sus fuentes sintéticas no cumplen el
  mínimo de 20 filas de Salidas/Kilometraje en una fecha común requerido por la regla
  de corte vigente. El fallo ocurre antes de publicar intervenciones, en
  `calculate_preventivos.py:693`. No se cambiaron esa regla ni su fixture en este corte.
- Comprobación real GET-only en `analisis-base`, 8002 y PostgreSQL 5434. El lector
  devolvió 0 trabajos registrados. No se generaron ejemplos ni operaciones reales.
  Capturas de lista/detalle con datos interceptados en
  `data/local/reports/maintenance-work-2026-11-10/` y revisión 1440/1024/390/320 sin
  desbordamiento de página. Las tablas se desplazan dentro de su contenedor.
- Consola real: 404 de favicon preexistente; sin errores JavaScript de la vista.

No se añaden OT, stock ni consumo ERP al contrato de trabajos. No hubo migraciones,
commits, ramas, etiquetas ni remotos. La etapa 4 continúa abierta.

## Formulario según mockup: trabajo y campaña

- Se mantiene un único editor para registrar trabajo, crear/editar campaña y registrar
  ejecuciones. Bus/fecha/km o nombre/padrón de referencia ocupan la columna izquierda;
  componente/cantidad, tipo, vida/frecuencia y campos opcionales ocupan la derecha.
  En móvil se apilan; Cancelar/Guardar siguen accesibles en el pie.
- Padrón, componente y producto tienen búsqueda con comodines, escritura desde el
  control, flechas y Enter. Escape cierra primero el selector y restaura su foco.
  Coincidencias exactas de padrón/nombre se priorizan; texto sin seleccionar no se
  guarda como identidad. La selección de componente conserva el sistema exacto.
- Productos usan descripción y código secundario desde la nueva lista aditiva
  `products` de opciones. `codes` solo ofrece activos; el servidor rechaza retirados
  antes de escribir. Las plantillas antiguas conservan el código retirado visible
  como pendiente de corrección, sin selección silenciosa de otro producto.
- La vida usa el lector actual. Reparación/Reemplazo son radios; km automático se
  puede editar y restaurar. Cantidades, versiones, idempotencia, borrador y bloqueo
  de reenvío incierto se conservan.
- 8 pruebas API aprobadas, incluyendo descripciones, exclusión y rechazo de retirados
  sin crear operaciones/auditorías/trabajos de recálculo adicionales. 9 pruebas web
  aprobadas: teclado, comodines, Escape local, producto por descripción, plantilla
  retirada, cantidades/vidas distintas, guardado de campaña y ejecución multibus,
  borradores, errores y tamaños 1440/1024/390/320. Ruff, build, formato y esquema
  aprobados. El lector real devuelve 4,293 productos activos con 4,293 descripciones.
- Capturas privadas GET-only: `data/local/reports/intervention-forms-2026-11-10/`.
  Sin escrituras operativas reales ni cambios de esquema.

## Registro contextual desde Flota → Vehículos

La evidencia del componente de la ficha del bus añade «Registrar trabajo» como
acción primaria. Reutiliza `InterventionForm` en una capa superior con padrón,
componente y sistema exactos; no presupone producto instalado ni copia la frecuencia
de la publicación al registro. Cancelar restaura el foco al botón de la evidencia
y conserva la consulta. Cinco pruebas del recorrido de Flota aprobadas, incluida
precarga de otro padrón y componente sin sistema, lectura actual de km/frecuencia,
cierre del formulario sin cerrar la evidencia y ausencia de escrituras.
Build y formato aprobados. Sin modificaciones de API, esquema ni datos operativos.
