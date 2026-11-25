# Retención y limpieza en la copia local

Esta política corresponde al proyecto `appallin-analisis` en los puertos 8002 y 5434.
La operación de oficina y sus respaldos siguen su procedimiento de despliegue.

## Qué conservar

- Conservar los lotes XLSX y sus manifiestos, capturas y operaciones de negocio,
  auditoría, código y cambios pendientes. Mantener los respaldos únicos y sus hashes.
  Antes de retirar una copia, verificar que existe otro ejemplar recuperable. Comparar
  SHA-256 y conservar también manifiestos e informes que sean únicos.
- Conservar el paquete vigente y la versión necesaria para la reversión acordada.
  Guardar el programa y el respaldo de datos por separado. Una entrega que solo empaqueta
  ambas copias puede retirarse al verificar sus contenidos y guardar su documentación.
- Tratar las publicaciones en `public` como historial operativo. Para reducir su retención
  hace falta acordar qué consultas anteriores deben seguir disponibles y resolver las
  referencias entre publicaciones, Stock, sus fuentes y los registros de ejecución.

## Pruebas y paquetes

- Ejecutar Python con `.\scripts\test_local.ps1`. Los temporales de pytest quedan
  en `data/local/test-tmp`, con los fallos de la última sesión para diagnóstico. Los
  reportes y trazas de Playwright se regeneran con la siguiente corrida. Guardar los
  informes o capturas seleccionados antes de repetir una prueba que los sobrescriba.
- Para una prueba pesada, identificar la carpeta, los puertos, el proceso y el esquema
  de prueba antes de crear la copia. Presupuestar el pico completo, incluida la restauración,
  WAL, archivos de trabajo y una segunda copia si el escenario la necesita. Los probes de
  oficina comprueban 32 GiB libres en el volumen de trabajo antes de arrancar. El probe
  de recuperación elimina sus tres archivos temporales al salir de la comprobación.
- Al terminar, cerrar los procesos de la prueba. Conservar un informe de resultados,
  hashes y el diagnóstico necesario. Retirar el clúster o esquema de prueba después de
  comprobar que los datos originales siguen disponibles y que ninguna conexión o
  dependencia vigente lo usa. Si se conserva para repetir una comparación, anotar
  su propósito y retirarlo al cerrar esa comparación.
- Revisar semanalmente las carpetas de pruebas, paquetes expandidos y entregas repetidas.
  Revisar también después de una reinstalación, benchmark grande o entrega. Mantener
  el diagnóstico de una prueba fallida hasta reproducirla o registrar su causa.
- Revisar el tamaño de los logs de `data/local/runtime` antes de una nueva sesión
  larga. Rotar los logs ya cerrados con los servicios detenidos y conservar el tramo
  necesario para explicar incidentes abiertos. La auditoría de PostgreSQL tiene su
  propia procedencia y se conserva con los datos operativos.

## PostgreSQL y espacio en C:

- Registrar el espacio libre real de C: y por separado el tamaño de la base, de cada
  esquema, de las tablas grandes, de los índices y de `pg_wal`. El tamaño dentro del
  volumen Docker y el espacio disponible en Windows son mediciones distintas.
- Si empieza a dominar una tabla publicada, medir bytes por publicación y categoría.
  Contabilizar los índices, la carga útil, las referencias compartidas y la evidencia
  que mantiene la trazabilidad antes de decidir retención o deduplicación.
- Mantener autovacuum y estudiar un VACUUM ordinario solo con evidencia de tuplas
  muertas o estadísticas atrasadas. El espacio reutilizable dentro de PostgreSQL puede
  seguir asignado en Windows. Planificar una compactación de almacenamiento con una
  ventana de mantenimiento, espacio suficiente y respaldo previamente verificado.

Ver el [fundamento de las decisiones de rendimiento](decisions/068-performance-publications.md#fundamento-de-las-decisiones).
