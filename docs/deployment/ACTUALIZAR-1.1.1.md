# Actualizar appAllin a 1.1.1 — corrección del retorno de oficina

Fecha: 2026-11-03. Incluye todas las novedades de 1.1.0 y corrige los bloqueos
descritos por el agente de GP-MANTTO-57. No contiene ni restaura la BD de desarrollo.
Es un candidato que requiere probar la actualización real en oficina.

## Correcciones

- Reconoce `ALLIN_ALLOW_OFFICE_HTTP=true` ya configurado en la instalación existente,
  manteniendo su origen HTTP, autenticación y cookie no Secure. No cambia Caddy,
  puertos, firewall, certificados, cuentas ni tareas. Las nuevas instalaciones
  conservan HTTPS y la excepción HTTP está desactivada por defecto.
- Valida la configuración candidata antes de crear mantenimiento o detener servicios.
- Escapa `%` para ConfigParser en Alembic, conservando la URL real para SQLAlchemy.
- Concede y comprueba entradas RX de LocalService en la carpeta de versión nueva,
  incluidos Python y dependencias. No amplía permisos de shared ni de secretos.

HTTP no cifra el transporte; esta entrega conserva el acceso existente descrito
en el retorno. No activar esta excepción en otra instalación para resolver un
problema distinto. Las restricciones de autenticación, origen, CSRF y roles siguen
vigentes. Un cambio a HTTPS se prepara y autoriza por separado con sus clientes.

## Procedimiento

Usa la instalación existente en `C:\AppAllin`. Si falta active.json, detente: no
es una actualización posible. Nunca restaures el paquete inicial sobre esa BD.
Conserva el candidato 1.1.0 recibido, su manifiesto y los informes anteriores.

1. Verifica SHA-256 del ZIP contra su `.sha256` recibido por el canal autorizado.
2. Extráelo a una carpeta nueva y ejecuta su actualizador desde PowerShell elevado,
   con la ventana y custodia de clave ya confirmadas por el usuario. Solo pide
   intervención si Windows requiere consentimiento o credenciales adicionales.
3. Recalcula espacio y capacidad: el retorno mostró 26,68 GiB libres con margen
   limitado. No elimines respaldos, fuentes, datos ni publicaciones para continuar.
4. Comprueba la configuración existente localmente, sin imprimir valores privados.
   Deben corresponder server.env y network.json. Si la excepción HTTP existente
   no está presente o hay otra diferencia, informa; no fuerces un cambio de modalidad.
5. Revisa el respaldo y genera el preupdate mediante el actualizador. Una copia en
   la carpeta local OneDrive no acredita su sincronización remota.

```powershell
$zip='C:\Users\gmonje\Documents\AppAllin\appAllin-Oficina-1.1.1-win-x64.zip'
$expected=(Get-Content -LiteralPath "$zip.sha256" -Raw).Trim()
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
    throw 'SHA-256 diferente. No continuar.'
}
Unblock-File -LiteralPath $zip
$candidate='C:\Users\gmonje\Documents\AppAllin\candidato-1.1.1'
if (Test-Path -LiteralPath $candidate) { throw 'Extraer en una carpeta nueva.' }
Expand-Archive -LiteralPath $zip -DestinationPath $candidate
& "$candidate\tools\Actualizar.ps1" -Root 'C:\AppAllin' -Package $candidate
& "$candidate\tools\Verificar.ps1" -Root 'C:\AppAllin'
```

Ajusta únicamente las rutas de transferencia si no coinciden. La preparación valida
las huellas, el esquema y la configuración, espera trabajos, crea respaldo cifrado,
prepara entorno offline y ACL, migra a `0036_intervention_quantity`, adapta las
frecuencias verificando equivalencia y encola una publicación. El cambio de versión
solo ocurre después de esas comprobaciones. No se copian configuraciones locales
de otra PC ni se reinician las automatizaciones corporativas.

## Verificaciones posteriores

- Versión 1.1.1, esquema 0036, Alembic check y los cuatro servicios Running/Automatic.
  `AppAllin-HTTPS` conserva ese nombre aunque sirva la configuración HTTP existente.
- Misma URL vigente (`http://GP-MANTTO-57/app` según retorno), sesión administradora
  y de consulta, rechazos HTTP de escrituras con consulta, recursos y cinco módulos.
- Consumo de líquidos, campañas e intervenciones disponibles. No introducir registros
  ficticios en producción. Donde no había registros, verificar que siguen sin crearse;
  usar correcciones/cuentas existentes para comprobar conservación cuando corresponda.
- Informe `shared\logs\release-1.1.1-preparation.json`, trabajo `office_release`,
  publicación nueva completa y frecuencias equivalentes. El último cálculo válido
  se mantiene hasta que el worker complete el nuevo. Comprobar capacidad otra vez.
- Recargar navegadores y probar desde una segunda PC; acceder al nombre LAN desde
  el servidor no sustituye esa prueba. Reinicio de servicios/Windows solo en la
  ventana confirmada, conservando el trabajo y comprobando el arranque.
- Fuentes diarias, sesión bloqueada, sincronización y recuperación de la copia
  externa: registrar pruebas hechas y pendientes sin adjudicar al nuevo paquete
  resultados de 1.0.0. No ejecutar Oracle, Excel, Chrome ni correos para comprobarlo.

Si falla la configuración antes del mantenimiento, los servicios siguen activos.
Una carpeta nueva parcialmente preparada se conserva para diagnosticar; no la borres
ni la reutilices sin revisar su estado. Si falla después de migrar, conserva
maintenance.json y sigue RECUPERACION.md. 1.0.0 no declara compatibilidad con 0036:
no volver a su código ni restaurar automáticamente una BD antigua.

## Prompt para el agente de oficina

> Continúa la actualización de appAllin con el paquete corregido 1.1.1. Lee
> LEEME-ACTUALIZACION.md, release.json y el INFORME-RETORNO-1.1.0.md anterior.
> Verifica ZIP, manifiesto, instalación existente, elevación, capacidad y respaldo.
> Conserva la modalidad HTTP y la excepción ALLIN_ALLOW_OFFICE_HTTP ya configuradas;
> no cambies URL, Caddy, firewall, certificados, cuentas ni tareas originales.
> Usa Actualizar.ps1 de este paquete, que valida configuración antes de mantenimiento
> y prepara permisos LocalService. Si la configuración no corresponde, informa sin
> cambiarla silenciosamente. No restaures datos iniciales ni imprimas secretos.
> Verifica esquema 0036, adaptación, publicación office_release, servicios, roles,
> cinco módulos, nuevas consultas y acceso desde otra PC. No crees registros ficticios
> ni ejecutes extractores o correos. Usa la ventana y custodia ya confirmadas;
> solicita intervención únicamente si Windows necesita consentimiento o credenciales.
> Devuelve INFORME-RETORNO-1.1.1.md distinguiendo comprobaciones nuevas, resultados
> anteriores y pendientes. Si falla, conserva mantenimiento/evidencias y no restaures
> una BD anterior automáticamente.
