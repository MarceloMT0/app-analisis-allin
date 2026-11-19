# DEC-072: servidor Windows de oficina y candidatos de instalacion

Aclaración del 2026-11-12: la sustitución 1.2.0 debe terminar con una sola instalación
y BD de negocio activas. Después de comprobar la nueva se retiran BD/código/datos
exclusivos de la anterior y los archivos temporales de entrega. La retención local
de versiones anteriores no se aplica al cierre de esta sustitución. Los componentes
compartidos usados por la nueva permanecen. Ver SUSTITUCION-COMPLETA-1.2.0.md.

Actualización 2026-11-11: el usuario solicita transportar la BD actual de desarrollo
como nueva base de oficina. La restauración se prepara al lado de la BD anterior,
con reubicación de fuentes y conservación de cuentas y configuración de oficina.
Las actualizaciones automáticas se limitan a KM/salidas mediante una política común
de puente/worker; stock se pausa. Ver ACTUALIZAR-1.2.0.md. Esta opción explícita es
distinta de las actualizaciones ordinarias de solo código.

Fecha: 2026-10-28. Decision aprobada por el usuario; implementacion en validacion.

Desarrollo conserva su BD y Docker. Oficina aloja la unica app modular en Windows
x64 nativo: PostgreSQL 17 local, Python 3.12, API y worker mediante WinSW, entrada
HTTPS Caddy por 8443 y acceso LAN restringido. Se conservan 8002/5434 en loopback.
No hay alojamiento externo. Los paquetes contienen codigo guardado real, web y
dependencias offline, separados de los datos privados iniciales.

Versiones y entornos Python se separan de shared; active.json selecciona version.
Una actualizacion conserva cuentas, operaciones, fuentes, certificados y auditoria.
Solo se revierte codigo compatible con el esquema real. La recuperacion de datos
es explicita y requiere BD vacia, verificacion y tratamiento de operaciones posteriores.

Autenticacion local Argon2, sesiones opacas persistidas por huella y cookies Secure,
HttpOnly, SameSite Strict, con origen y CSRF en escrituras. Roles admin y viewer;
el backend rechaza toda escritura de consulta. Las herramientas locales administran
cuentas; no hay registro publico. El actor historico no se cambia.

0031 agrega cuentas/sesiones; 0032 capturas y seguimiento; 0033 stock historico sin
pantalla ni uso en calculos. Un puente interactivo lee recibos existentes sin
repetir extracciones ni correo. El worker publica kilometraje y salidas completos
para el mismo dia mediante la revision y bloqueo actuales, heredando cinco fuentes.
Advertencias detienen aprobacion automatica. Stock conserva ocurrencias, signo,
archivo original y hora acreditada por el recibo, sin inferir una hora ERP ausente.

La pagina y BD no dependen de sesion Windows; Excel/Chrome/OneDrive si dependen del
operador corporativo. Respaldos locales y cifrados antes de copia OneDrive, con
clave de recuperacion separada. Copia a carpeta local no acredita sincronizacion.

Un candidato no acredita instalacion operativa: servicios con elevacion, reinicio,
LAN, fuentes reales y recuperacion externa se aceptan en oficina por separado.
Ver [manual](../deployment/LEEME-OFICINA.md) y formato de informe de retorno.

## Compatibilidad de oficina existente (2026-11-03)

El informe de retorno de oficina acredita una instalación 1.0.0 adaptada localmente
a HTTP con `ALLIN_ALLOW_OFFICE_HTTP=true`, autenticación activa y cookie no Secure.
1.1.1 reconoce esa excepción explícita para actualizar conservando la configuración;
no la activa ni modifica Caddy, el firewall, la URL o la confianza de los clientes.
HTTP carece de cifrado de transporte. Se mantienen sesiones HttpOnly/SameSite,
comprobaciones de origen, CSRF y roles. El valor predeterminado es false y las
instalaciones nuevas siguen usando HTTPS/cookie Secure. Cambiar la modalidad
de una instalación requiere una configuración y preparación de clientes explícitas.

El actualizador valida la configuración candidata antes de iniciar mantenimiento.
El entorno de Alembic escapa porcentajes para ConfigParser sin alterar la URL que
recibe SQLAlchemy. Al preparar una versión se concede lectura/ejecución a LocalService
sobre sus archivos de programa, sin ampliar ACL de shared ni publicar secretos.
