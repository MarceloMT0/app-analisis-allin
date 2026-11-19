# Cierre de pendientes de reorganización: 2026-11-11

Aplicación autorizada de los seis pendientes concretos de la revisión. Solo copia
8002 / PostgreSQL 5434 / `allin_analisis` / Compose `appallin-analisis`.
Se conservaron los cambios locales anteriores. Sin commits, etiquetas, ramas,
remotos, cambios de esquema, reglas de negocio ni operaciones de demostración.

## Cambios entregados

1. Registro y transiciones de MP: guard compartido de borrador en Cancelar, X,
   Escape, clic fuera y navegación. El envío en curso bloquea el cierre y la
   respuesta incierta mantiene el envío bloqueado. No se persisten campos privados.
2. Detalle de Programación: pestañas y repuesto en URL, cambios atómicos que
   conservan páginas, enlace a Flota con publicación y regreso seguro. Cerrar
   repuesto mantiene el bus; Actualizar datos limpia los detalles anteriores.
3. Catálogos técnicos en `/app/catalogo/tecnicos`: valores y alias, búsqueda `*`,
   atributo, páginas de 50 y editor existente. Acceso/regreso desde la ficha,
   protección del editor y listado sin edición para el perfil de consulta.
4. Cobertura de Alertas: el icono ⓘ usa `alertsCalculation`. El lector sigue
   `preventive_run_id` de su instantánea publicada; no consulta el último cálculo
   como sustituto. Orígenes ausentes, inválidos o de otro lote devuelven 404.
5. Importaciones: datos sintéticos con suficientes registros para el corte real;
   preservados los escenarios de retroceso de fuente, fallo, recuperación y
   publicación atómica. No se rebaja el umbral de veinte registros.
6. Inicio nuevo por defecto y retiro de botones/CSS temporales de cambio de
   distribución. Compatibilidad clásica explícita mediante rutas previas y
   `layout=classic`, con Inicio clásico cargado de forma diferida. La barra de
   sesión reserva su altura para que la barra lateral no tape sus controles.

## Comprobaciones y fallos encontrados

- Línea base: la suite de importaciones fallaba al preparar una sola fila por
  fuente. Tras ajustar sus libros sintéticos: **12/12 aprobadas**.
- Suite Python global: **530 aprobadas y 3 fallos** por el mismo corte en el
  generador compartido de otros tres casos del worker. Se ajustó ese generador
  sin cambiar el kilometraje ni la evidencia del padrón de prueba; repetición de
  importación atómica, intervenciones y mínimos: **3/3 aprobadas**. Estos son todos
  sus consumidores. No se atribuye una segunda ejecución completa posterior.
- API de cobertura/Preventivos y reglas de ejecución/filtros: **47 aprobadas**,
  incluida cobertura A después de publicar B y rechazo de Alertas sin origen.
- Web: la ejecución completa obtuvo **213/214 aprobadas**. Detectó que la barra
  lateral nueva tapaba la sesión; se corrigió reservando su altura real. Repetición
  final de sesión y compatibilidad, con el caso añadido de paginación/alias/perfil
  de consulta y anchos 1440/1024/390/320: **21/21 aprobadas**. El resto de recorridos
  de la ejecución completa pasó, incluidos los dos casos nuevos de Programación.
- Build TypeScript/Vite, Prettier, Ruff y `git diff --check` aprobados.
- `alembic check`: sin operaciones de actualización nuevas; esquema conservado.

Las pruebas de escritura usaron SQLite aislado o API interceptada. La comprobación
real bloquea todo método distinto de GET/HEAD, conserva datos operativos y guarda
capturas/resultados privados en `data/local/reports/reorganization-closure-20261111`.
Se reinició únicamente esta API/worker para servir el código actualizado.

Comprobación real: Inicio, Catálogos técnicos y Programación a 1440, 1024, 390 y
320 px (12 capturas), un título visible y sin desbordamiento horizontal. Recarga
de Historial, borrador cancelado con confirmación y regreso Flota → Programación
con URL idéntica; cobertura de Alertas HTTP 200. Cero solicitudes de escritura y
cero errores de JavaScript. El editor del catálogo queda plegado sobre el listado,
accesible sin recorrer todas las filas; sus dos pruebas específicas pasan también
tras ese ajuste visual final.

## Seguimiento y límites

El Catálogo principal y la compatibilidad ya estaban implementados; esta entrega
completa su destino compartido de valores/alias. No se reconstruyeron sus reglas.
Inicio conserva el selector ilustrado aprobado: añadir indicadores es opcional.
Descargar Excel con el estado actual tampoco forma parte de estos seis pendientes.

No se marca como completada la retirada definitiva de todas las interfaces
clásicas ni una entrega versionada: se mantiene su acceso explícito por los
contratos de compatibilidad. La validación con usuarios nuevos y la aceptación en
oficina no se deducen de pruebas locales. Referencias legacy y fuentes originales
permanecen sin cambios.
