# Validacion del candidato 1.0.0

Informe histórico. Para la entrega actual consulta [VALIDACION-1.1.0.md](VALIDACION-1.1.0.md)
y la evidencia específica de su `release.json`.

Fecha: 2026-10-28. Entorno local Windows x64; Python incluido 3.12.14,
PostgreSQL nativo 17.11 y dependencias fijadas en el paquete.

Pruebas verificadas:

- 297 pruebas Python aprobadas; Ruff sin incidencias.
- 74 pruebas web aprobadas; build TypeScript/Vite y formato aprobados.
- Sintaxis de los scripts PowerShell comprobada.
- Instalacion de dependencias con uv offline y exclusivamente desde wheelhouse;
  importacion de API/worker desde el entorno aislado del paquete.
- Restauracion del paquete inicial: conteos de las 52 tablas y huellas de fuentes
  coincidentes; rutas reubicadas conservando identificadores y manifiestos.
- Migraciones 0031 a 0033 y Alembic check sin diferencias en la copia nativa.
- HTTPS local con Caddy, acceso, recursos compilados y enlaces directos.
- Rechazo de toda escritura HTTP de consulta, CSRF, revocacion de sesiones y
  actor administrador verificados por pruebas automatizadas.
- Flujo automatico kilometraje/salidas sobre fuentes sinteticas, reinicio del worker,
  advertencias sin publicacion, conservacion de operaciones e idempotencia.
- Stock real de prueba: conteo integro, repeticiones y cantidades negativas.
- Captura corrupta aislada sin impedir otra instantanea valida; recibo posterior
  fallido y ejecucion exclusiva de stock tratados por fuente.
- Cifrado autenticado por bloques, DPAPI y rechazo de truncamiento/alteracion.
- Reserva de disco comprobada antes de capturar y antes de ejecutar cualquier
  carga o recalculo de oficina, conservando el servicio de consulta.

El ensayo portable entre dos carpetas de version conservo un registro operativo;
un arranque fallido y la vuelta al codigo anterior tambien lo conservaron. El
respaldo completo cifrado se descifro y restauro en otra BD vacia, con conteos y
capturas verificados. Las copias de prueba fueron locales.

Los ensayos se registran por separado en release.json. No equivalen a probar
servicios Windows ni el actualizador
con privilegios. Las diez consultas HTTPS simultaneas de la prueba nativa usaron
una sesion; el ensayo portable adicional verifica diez sesiones distintas sobre
loopback, suministrando la cookie segura explicitamente solo en ese ensayo.

Pendiente de aceptacion del otro agente: instalacion limpia con elevacion y
servicios Windows, reinicio real, actualizador y recuperacion de servicios,
cliente LAN, ejecucion diaria real de las tres fuentes con sesion bloqueada,
sincronizacion OneDrive y restauracion descargada desde la copia corporativa.
La sesion de desarrollo no tiene token de administrador elevado; no se instalaron
servicios ni reglas de firewall para simular dichas pruebas.

La BD de desarrollo permanece en 0030. Las pruebas nativas usan copias privadas;
los XLSM y referencias legacy se conservaron sin modificaciones.
