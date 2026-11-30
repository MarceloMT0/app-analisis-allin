# Instalar Allin 1.3.1 con los datos compactados

La versión 1.3.1 usa el índice existente en la pantalla «Por revisar». El
paquete de datos compactados reúne la misma información de Stock histórica
en el formato compartido que usa la aplicación para las publicaciones nuevas.

## 1. Trasladar y verificar los archivos

- `appAllin-Oficina-1.3.1-win-x64.zip` y su archivo `.sha256`.
- `appAllin-Datos-Compactos-2026-11-30.zip` y su archivo `.sha256`.

El programa ocupa 0,39 GiB y los datos ocupan 3,47 GiB. Copia la carpeta
de entrega con sus subcarpetas `programa` y `datos` usando un medio privado.
Desde PowerShell como administrador, ajusta la ruta del ejemplo y comprueba
ambas huellas.

```powershell
$transferencia = 'E:\TrasladoAllin'
$programa = Join-Path $transferencia 'programa\appAllin-Oficina-1.3.1-win-x64.zip'
$datos = Join-Path $transferencia 'datos\appAllin-Datos-Compactos-2026-11-30.zip'
foreach ($archivo in @($programa, $datos)) {
    $esperada = (Get-Content -LiteralPath "$archivo.sha256" -Raw).Trim()
    if ((Get-FileHash -LiteralPath $archivo -Algorithm SHA256).Hash -ne $esperada) {
        throw "La huella no coincide: $archivo"
    }
}
```

## 2. Comprobar la capacidad antes de instalar

La base restaurada en Windows ocupa 33,01 GiB, con índices incluidos. Antes de
instalar, deja el siguiente espacio libre en la unidad de Allin, según cómo
usarás la laptop.

| Uso | Espacio libre recomendado antes de instalar |
| --- | ---: |
| Alojar la página y consultar los datos publicados | 50 GiB |
| Alojar la página, importar datos y ejecutar recálculos | 115 GiB |
| Abrir la página desde otra laptop | Basta el navegador |

El instalador comprueba un mínimo de 40 GiB. El clúster de prueba alcanzó
33,47 GiB durante la reconstrucción de índices. La recomendación de 50 GiB
incluye margen para la configuración de PostgreSQL en oficina, el volcado
temporal, las fuentes y el programa. Puedes conservar los ZIP en otra unidad
durante la instalación.

En modo oficina, el worker comprueba por separado el espacio libre antes de
procesar importaciones y recálculos. Con esta base, necesita unos 74,03 GiB
libres después de instalar. La reserva es el doble del tamaño de PostgreSQL
más 8 GiB, con un mínimo de 16 GiB libres. El informe `shared\capacity.json`
la calcula con la base de esa laptop. El servidor web puede servir los datos
publicados mientras el worker espera espacio.

## 3. Instalar en la laptop servidora

Para sustituir una instalación anterior, comprueba las huellas y calcula
cuánto espacio quedará libre al retirarla. Detén y retira los servicios, tareas
y archivos identificados como exclusivos de Allin. La carpeta de instalación
debe ser nueva y los puertos 8002, 5434 y 8443 deben estar libres.

```powershell
$instalador = Join-Path $transferencia 'Instalador'
Unblock-File -LiteralPath $programa
Expand-Archive -LiteralPath $programa -DestinationPath $instalador
```

Continúa en PowerShell como administrador. Ajusta la raíz de Allin y las rutas
privadas para la clave y los respaldos. Prepara esas carpetas antes de ejecutar
el instalador.

```powershell
$raiz = 'C:\AppAllin'
& (Join-Path $instalador 'tools\Instalar.ps1') -Root $raiz -InitialData $datos `
  -PreserveData -RecoveryKeyFile 'D:\CustodiaAllin\appAllin-recovery.key' `
  -OneDriveBackupFolder 'D:\RespaldoAllinRestringido'
& (Join-Path $raiz 'tools\Verificar.ps1') -Root $raiz
```

El instalador pedirá una contraseña nueva para `administrador`. Guárdala junto
con la clave de recuperación en custodia privada. `-PreserveData` mantiene los
resultados publicados y conserva la importación manual de Stock. La importación
automática queda limitada a Kilometraje y Salidas.

## 4. Comprobar la página y abrirla desde otros equipos

- En la laptop servidora, ejecuta `Generar-Clientes.ps1` con `-Root $raiz` y
  `-Destination` apuntando a una carpeta nueva. Ejecuta `Configurar-Cliente.ps1`
  desde esa carpeta para confiar en el certificado y abrir la URL de Allin.
- Inicia sesión y comprueba los módulos que usas. En Stock, compara una
  publicación reciente y otra histórica con filtros y paginación.
- Para abrir la página desde otra laptop en la misma red, ejecuta `Abrir-LAN.ps1`
  en la servidora con `-Root $raiz`, entrega el paquete de cliente y ejecuta
  `Configurar-Cliente.ps1` en la otra laptop. Comprueba el acceso y que se
  conserve tras reiniciar la servidora.
- Después de verificar la instalación, puedes retirar los ZIP de traslado y la
  carpeta temporal del instalador de la laptop servidora.

Para una actualización posterior, trae el código de `main` en GitHub, prepara
el nuevo paquete y usa `Actualizar.ps1` sobre la instalación existente. La
base de datos se mantiene en la laptop servidora.
