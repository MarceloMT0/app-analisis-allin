# Validación de la corrección 1.1.1

Fecha: 2026-11-03. Ver resultados definitivos en release.json y procedimiento en
ACTUALIZAR-1.1.1.md. Pruebas locales sin instalar servicios ni modificar la oficina.

- Configuración: HTTPS predeterminado, HTTP solo con excepción explícita,
  autenticación obligatoria y correspondencia de origen/cookie.
- Sesiones HTTP: login/logout, cookie HttpOnly, origen/CSRF y rechazo de escrituras
  con consulta. Los endpoints nuevos siguen sujetos al control central de roles.
- Preflight de configuración: acepta la excepción existente, rechaza discrepancias
  y no muestra secretos ni trazas con los valores de configuración.
- Alembic: una URL con contraseña codificada conserva `%25` y `%40` al pasar por
  ConfigParser. Prueba real con PostgreSQL nativo y un propietario sin superusuario:
  creación hasta 0033, registro operativo sintético, migración a 0036 y Alembic check;
  el registro se conserva y no se altera ninguna BD de desarrollo o producción.
- Permisos Windows: concesión RX a LocalService comprobada sobre archivos de una
  versión sintética; sintaxis de los 11 scripts PowerShell validada. La lectura
  efectiva bajo el servicio y su reinicio se comprobarán en oficina.
- Python y dependencias offline: ejecución con 3.12.14 y código empaquetado comparado
  con los archivos guardados. Conteos y evidencia de la suite figuran en el manifiesto.
- La web y sus recursos son idénticos a 1.1.0; se conserva la evidencia de 84 pruebas,
  build y formato de esa entrega. No se atribuye una repetición de esas pruebas.

La adaptación de frecuencias y conservación de 22 tablas se verificó con las mismas
reglas de 1.1.0 sobre una copia aislada. 1.1.1 no cambia reglas ni migraciones de
negocio; corrige configuración y ejecución del despliegue. La publicación completa,
servicios reales, LAN, fuentes y recuperación remota siguen requiriendo aceptación.
