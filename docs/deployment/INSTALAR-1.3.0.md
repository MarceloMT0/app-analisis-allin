# Llevar Allin 1.3.0 a otra laptop con Windows

El ZIP del programa trae todo lo necesario para alojar la página en Windows x64.
El ZIP privado lleva la base de PostgreSQL y los archivos que respaldan las
importaciones. Usa ambos ZIP y sus respectivos archivos `.sha256`.

## 1. Comprobar la otra laptop

- Pide al agente de la otra laptop que identifique la instalación antigua de
  Allin, sus servicios, tareas, puertos y ubicación de la base. Revisa cuánto
  espacio quedará libre después de retirarla.
- La base de origen ocupa alrededor de 85 GiB. Planifica entre 100 y 110 GiB
  libres para la instalación y la restauración. Es una estimación. Conserva los
  dos ZIP en otra unidad durante la instalación si el espacio es justo. Puedes
  elegir una unidad con más espacio para alojar Allin mediante `-Root`.
- Ten una carpeta privada para la clave de recuperación y otra carpeta
  restringida para configurar el destino de los respaldos. Puedes usar carpetas
  locales de acceso restringido. Esta instalación por sí sola no programa
  respaldos ni tareas de captura en Windows.

## 2. Llevar los archivos y retirar la versión antigua

Copia ambos ZIP y sus `.sha256` mediante un dispositivo cifrado o un canal
privado. Los datos incluyen archivos y registros reales. Conserva los ZIP
intactos hasta completar la instalación.

Desde PowerShell **como administrador** cambia la ruta a la carpeta que contiene los archivos. Este
bloque comprueba ambas huellas antes de descomprimir el programa.

```powershell
$transferencia = 'E:\TrasladoAllin'
$programa = Join-Path $transferencia 'appAllin-Oficina-1.3.0-win-x64.zip'
$datos = Join-Path $transferencia 'appAllin-Datos-2026-11-30.zip'
foreach ($archivo in @($programa, $datos)) {
    $esperada = (Get-Content -LiteralPath "$archivo.sha256" -Raw).Trim()
    if ((Get-FileHash -LiteralPath $archivo -Algorithm SHA256).Hash -ne $esperada) {
        throw "La huella no coincide: $archivo"
    }
}
$instalador = Join-Path $transferencia 'Instalador'
Unblock-File -LiteralPath $programa
Expand-Archive -LiteralPath $programa -DestinationPath $instalador
```

Verificadas las huellas y el espacio disponible, detén y retira únicamente la
instalación antigua de Allin. Incluye sus servicios, tareas antiguas de Allin y
la base local cuando estén identificados como exclusivos de esa instalación.
La ruta nueva debe quedar disponible. Comprueba que los puertos 8002, 5434 y 8443
estén libres. Si la versión anterior también usaba una regla de red de Allin,
revisa esa regla antes de habilitar el acceso de nuevo.

## 3. Instalar

Continúa en PowerShell **como administrador**. Ajusta las rutas del ejemplo.
La carpeta para los respaldos y la carpeta para la clave deben existir.
Para alojar la app en otra unidad cambia `$raiz`, por ejemplo a `D:\AppAllin`.

```powershell
$raiz = 'C:\AppAllin'
& (Join-Path $instalador 'tools\Instalar.ps1') -Root $raiz -InitialData $datos `
  -PreserveData -RecoveryKeyFile 'D:\CustodiaAllin\appAllin-recovery.key' `
  -OneDriveBackupFolder 'D:\RespaldoAllinRestringido'
& (Join-Path $raiz 'tools\Verificar.ps1') -Root $raiz
```

El instalador pedirá una contraseña nueva para `administrador`. Guárdala junto
con la clave de recuperación en custodia privada. La restauración verifica los
conteos de las tablas y conserva las importaciones, los resultados publicados y
la configuración actual de la base. La importación manual de Stock sigue
disponible. La política automática queda limitada a Kilometraje y Salidas y sus
tareas se pueden configurar después.

## 4. Comprobar la página y habilitar el acceso

- Prepara el certificado de Allin para el equipo servidor con
  `Generar-Clientes.ps1 -Root $raiz -Destination 'D:\Allin-Cliente'`, habilita la
  confianza en el certificado ejecutando `Configurar-Cliente.ps1` desde esa
  carpeta y abre la URL que imprime `Verificar.ps1`. Inicia sesión y compara un
  registro conocido de Ficha, Análisis, Preventivos, Proyección y Componentes
  con la PC de origen.
- Si la página se usará en red, habilita el acceso de red privada con
  `Abrir-LAN.ps1 -Root $raiz` y configura el certificado también en los equipos
  que abrirán la página. Comprueba el acceso desde otro equipo de la red y
  después de reiniciar la laptop servidora.
- Tras esas comprobaciones, puedes borrar los ZIP de transferencia y la carpeta
  temporal del instalador en la laptop para recuperar espacio.

Los cambios de código se publican en `main` de GitHub. Para renovar una laptop
instalada como servicio, el agente puede traer el código de `main`, compilar un
nuevo paquete validado y usar `Actualizar.ps1`. La base que ya usa esa laptop se
queda allí. GitHub conserva el código y los pasos de despliegue.
