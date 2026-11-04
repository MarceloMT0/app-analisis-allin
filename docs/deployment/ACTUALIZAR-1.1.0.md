# Actualizar appAllin a 1.1.0 — candidato de oficina

Entrega reemplazada por 1.1.1 para corregir incompatibilidad con HTTP existente,
porcentajes en Alembic y permisos de programa. Seguir ACTUALIZAR-1.1.1.md. El ZIP
histórico y sus huellas no se modifican.

Esta entrega contiene el estado guardado de desarrollo al 2026-11-03: consumo de
líquidos, intervenciones y campañas, cantidades por intervención, frecuencias
integradas y optimizaciones de lectura, navegación y cálculo. Conserva los cinco
apartados principales. No incorpora todavía un portal de proyectos ni carga de HTML.

## Qué se conserva

No contiene ni restaura la BD de desarrollo. Conserva la BD de oficina, cuentas,
operaciones, auditoría, fuentes, capturas, certificados y configuración. Mantiene
los procesos corporativos originales; no vuelve a extraer datos ni enviar correos.
No copies los archivos del programa sobre una versión instalada.

## Antes de ejecutar

1. Confirma que existe `C:\AppAllin\active.json` y que la instalación está saludable.
   Si todavía no se instaló, detente: este procedimiento requiere una instalación
   existente. Informa el resultado y utiliza LEEME-OFICINA.md para preparar la primera
   instalación con el paquete privado inicial por separado. No uses Actualizar.ps1
   para crearla ni restaures el paquete inicial sobre una BD existente.
2. Ejecuta desde PowerShell **como administrador**, con una ventana de mantenimiento
   acordada. Verifica espacio real; la comprobación de capacidad del actualizador
   contempla respaldos y se detendrá si no alcanza.
3. Comprueba que el respaldo cifrado y su copia a la carpeta OneDrive configurada
   funcionan y que el administrador conserva la clave fuera del servidor y OneDrive.
   Una copia en la carpeta sincronizada no demuestra que ya se subió a la nube.
4. Conserva el ZIP anterior, su manifiesto y el informe del estado de oficina.

## Verificación y ejecución

Recibe el ZIP `appAllin-Oficina-1.1.0-win-x64.zip` y su `.sha256` por el canal de
transferencia autorizado. Compara la huella antes de desbloquear o extraer:

```powershell
$zip='C:\Users\gmonje\Documents\AppAllin\appAllin-Oficina-1.1.0-win-x64.zip'
$expected=(Get-Content -LiteralPath "$zip.sha256" -Raw).Trim()
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
    throw 'SHA-256 diferente. No continuar.'
}
Unblock-File -LiteralPath $zip
$candidate='C:\Users\gmonje\Documents\AppAllin\candidato-1.1.0'
if (Test-Path -LiteralPath $candidate) { throw 'Utiliza una carpeta nueva para extraer.' }
Expand-Archive -LiteralPath $zip -DestinationPath $candidate
& "$candidate\tools\Actualizar.ps1" -Root 'C:\AppAllin' -Package $candidate
& "$candidate\tools\Verificar.ps1" -Root 'C:\AppAllin'
```

Ajusta únicamente la ubicación recibida si no coincide con la PC. El actualizador
verifica todos los archivos, revisa el esquema, bloquea escrituras e ingestas, espera
los trabajos y crea un respaldo cifrado antes de migrar. Prepara una carpeta de
versión independiente, aplica Alembic hasta `0036_intervention_quantity`, verifica
equivalencia de frecuencias, registra la adaptación y encola una publicación.

La adaptación es transaccional e idempotente. Una diferencia de frecuencia cancela
sus cambios y deja mantenimiento para revisión. El informe privado se guarda en
`C:\AppAllin\shared\logs\release-1.1.0-preparation.json`. No lo adjuntes públicamente.
La última publicación válida continúa hasta que el worker publique el nuevo cálculo.
La actualización no está plenamente validada hasta verificar esa publicación.

## Comprobaciones del agente

- Versión activa 1.1.0, esquema 0036 y cuatro servicios en ejecución.
- Misma URL HTTPS y certificado; acceso desde una segunda PC de la LAN.
- Recargar la página en los navegadores clientes después de la actualización.
- Sesión administradora y de consulta: rechazar escrituras con la segunda,
  incluidos los endpoints de campañas e intervenciones.
- Las cinco secciones, enlaces directos, consumo de líquidos y formularios nuevos.
  No crear intervenciones o campañas ficticias en producción para probarlos.
- Mantener un registro operativo anterior identificable y comprobarlo después.
- Confirmar el trabajo `office_release`, su publicación y ausencia de errores.
- Revisar capturas y tareas diarias sin modificar ni repetir el flujo corporativo.
- Comprobar respaldo, reinicio y URL desde cliente; registrar pendientes reales.

## Si falla

No borres `shared`, cuentas, fuentes ni la carpeta instalada. No repitas el
instalador inicial. Conserva el error y el marcador de mantenimiento.
La versión 1.0.0 declara compatibilidad únicamente con 0033: después de migrar a
0036 **no se vuelve automáticamente a ese código**. Revisa RECUPERACION.md para
reparar hacia adelante o planificar una restauración explícita del respaldo previo.
Restaurar una BD puede perder operaciones posteriores; nunca se hace automáticamente.
Si falla antes de cambiar el esquema y el código anterior sigue siendo compatible,
el actualizador puede recuperarlo sin restaurar datos.

## Prompt para el agente de oficina

> Actualiza la instalación existente de appAllin a 1.1.0 con este paquete. Primero
> lee ACTUALIZAR-1.1.0.md y release.json, verifica SHA-256 y los archivos incluidos,
> y comprueba instalación, permisos elevados, servicios, esquema, capacidad,
> configuración de respaldo y custodia de clave. Si no existe una instalación,
> informa y no intentes actualizar ni restaurar sobre otra BD. Usa el actualizador
> de este paquete, conserva datos/cuentas/configuración/certificados y verifica
> la publicación nueva, los cinco módulos y el acceso desde otra PC. No ejecutes
> Oracle, Excel, Chrome ni correos; no actives tareas originales deshabilitadas.
> No escribas secretos en el chat. Si Windows necesita consentimiento o credenciales
> de administrador, solicita la intervención correspondiente sin eludir controles.
> Devuelve un INFORME-RETORNO-1.1.0.md con versión previa/final, esquema, respaldo,
> adaptación y publicación, servicios, pruebas LAN/permisos/reinicio/fuentes,
> incidencias y pendientes. Distingue las pruebas hechas de las pendientes.

El manifiesto registra las pruebas locales. Los servicios Windows, el acceso LAN,
los respaldos remotos y las fuentes reales requieren aceptación en oficina.
