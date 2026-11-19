# Validación local de 1.2.0 con datos

Fecha local: 2026-11-11. Entrega candidata; resultados detallados en release.json.

- Web: 210 pruebas aprobadas, compilación TypeScript/Vite y formato aprobados.
- Python: 539 pruebas aprobadas en la pasada final; otras seis se detuvieron por
  la reserva de disco mientras la copia temporal estaba ocupando espacio. Las seis
  aprobaron al finalizar la restauración y liberar sus BD temporales. Runtime 3.12.14.
- Ruff y sintaxis de los 11 scripts PowerShell aprobados.
- Paquete privado de datos: volcado consistente, esquema 0039, 66 tablas, tres lotes,
  fuentes verificadas y manifiesto. No incluye configuración privada de desarrollo.
- Restauración completa en PostgreSQL 17 aislado con extensiones: conteos de las
  66 tablas comprobados, rutas reubicadas y Alembic check aprobado.
- Dos cuentas sintéticas de oficina conservaron contraseña/rol. La configuración
  y las 23 tablas operativas restauradas conservaron sus huellas al activar y
  deshacer el cambio de conexión. La BD anterior de prueba conservó su registro.
- La política final habilitó solo salidas/kilometraje. Pruebas verificaron que stock
  pausado conserva su historial y no consume ni elimina paquetes pendientes.
- Dependencias offline: 40 paquetes con Python 3.12.14, entorno nuevo sin índice ni
  caché; 124 archivos Python instalados coinciden con los guardados del proyecto.

La primera prueba detectó que pg_stat_statements necesita al propietario del clúster
al restaurar. La transferencia lo contempla y asigna después los objetos de aplicación
a la cuenta normal. La repetición completa aprobó. Una ejecución interrumpida por la
pausa de la sesión no se contó como prueba aprobada.

Las BD desechables se retiraron tras comprobar sus nombres y ausencia de clientes.
PostgreSQL temporal quedó detenido. No se instalaron servicios ni se actualizó la
oficina desde desarrollo. La instalación real, acceso desde otra PC y actualización
diaria con las fuentes de oficina corresponden al informe de retorno.
