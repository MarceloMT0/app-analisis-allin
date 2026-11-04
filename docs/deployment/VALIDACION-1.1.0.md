# Validación local de 1.1.0

Fecha: 2026-11-03. Candidato Windows x64; las pruebas hechas y pendientes se
registran en `release.json`. Ver ACTUALIZAR-1.1.0.md antes de ejecutar.

- Web: 84 pruebas aprobadas, build TypeScript/Vite y formato aprobados.
- Python: suite y pruebas de preparación de versión registradas con su runtime
  real en el manifiesto; Ruff aprobado.
- Los 11 scripts PowerShell se analizaron sin errores de sintaxis.
- Una copia aislada de PostgreSQL 17 se migró desde 0033 hasta 0036;
  `alembic check` aprobó. No se migró ni reemplazó la BD de desarrollo.
- La adaptación conservó 458.289 frecuencias efectivas y adaptó 963 componentes.
  Repetirla no duplicó auditorías de versión ni trabajos.
- Se compararon filas completas de 22 tablas operativas y de oficina entre origen
  y copia. Se conservaron cuentas, registros operativos, capturas y 2.120 filas de
  stock. La adaptación añadió sujetos de compatibilidad, conservando los anteriores,
  y cambió workspace/revisiones/auditoría de forma esperada.
- Instalación de 40 dependencias en un entorno nuevo con Python 3.12.14, sin índice
  de paquetes ni caché. Los 106 archivos Python instalados de los seis paquetes
  internos coinciden con el código guardado del proyecto.

La prueba aislada encoló el cálculo nuevo; su publicación completa debe verificarse
en oficina. No acredita instalación o reinicio de servicios Windows, LAN HTTPS,
fuentes corporativas reales ni sincronización/restauración remota de OneDrive.
No atribuir a 1.1.0 los ensayos históricos de 1.0.0 sin repetir la aceptación pertinente.

El ZIP del programa no contiene la BD, fuentes privadas, perfiles, claves ni datos
iniciales de desarrollo. Las referencias legacy se conservan de solo lectura.
