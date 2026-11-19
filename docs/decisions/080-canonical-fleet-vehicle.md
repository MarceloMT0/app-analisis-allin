# DEC-080: Ficha canónica del bus en Flota

Fecha: 2026-11-05. Estado: aprobada al autorizar la implementación de la ficha del bus.

`/app/flota/vehiculos/{padron}` organiza la ficha en Resumen, Historial y Datos
técnicos. Resumen prioriza componentes vencidos, próximos y por revisar, con acceso
a todos, filtros, descripciones y evidencia compartida con Estado de piezas.
El mantenimiento se consulta mediante un acceso al lector existente. No se crean
cálculos, reglas o formularios alternativos.

La ficha y sus salidas usan una publicación preventiva fijada en `vehicleCalculation`.
El lector existente de vehículo acepta `calculation_id` opcional y agrega un mapa
de descripciones preparado en una consulta conjunta. El historial paginado de salidas
reutiliza el producto `analysis` de ese origen, filtra antes de contar/paginar y
admite DEC-075. Buscar no recorre fuentes ERP ni consulta cada componente por separado.
No se trata una salida como confirmación de instalación o cambio.

Las reparaciones/reemplazos y los datos técnicos son operaciones actuales, con su
procedencia y vigencia propias; no se presentan como parte congelada de aquella
publicación. Se reutilizan el lector de intervenciones y `VehicleTechnicalPanel`.
La gestión del trabajo se abre en su espacio existente. El editor técnico conserva
motivo, versión, conflictos, restauración y creación contextual existentes, sin
mostrar la administración global de catálogos dentro de la nueva ficha.

Filtros, páginas y evidencias abiertas se conservan en URL. Las dos fuentes de
historial mantienen páginas independientes. `vehicleReturn` acepta solo una ruta
interna de ficha canónica y no se guarda como filtro del menú. Conserva contexto al
volver desde Catálogo, trabajos o mantenimiento; `partsReturn` conserva el acceso
desde Estado de piezas. Cambiar de sección mantiene montado un editor técnico
visitado, incluso ante errores de actualización, y salir del bus protege el borrador.
El selector de padrón es navegación, no un borrador operativo.

La ficha anterior mantiene sus rutas y operaciones. No cambian tablas, fuentes,
frecuencias, publicaciones, MP ni datos operativos. Esta entrega avanza la etapa 5;
no termina críticos, vida histórica, líquidos ni los otros recorridos del plan.

Ver [entrega y comprobaciones](../reviews/fleet-vehicle-2026-11-05.md).
