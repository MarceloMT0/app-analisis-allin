# appAllin: candidato Windows para oficina

Para instalar la versión 1.3.2 con la copia compactada y la reserva operativa
de 16 GiB, sigue [INSTALAR-1.3.2.md](INSTALAR-1.3.2.md).

Para instalar la versión 1.3.0 desde cero con los datos trasladados desde otra PC,
sigue [INSTALAR-1.3.0.md](INSTALAR-1.3.0.md).

Entrega 1.2.0 con BD elegida por el usuario: seguir
[ACTUALIZAR-1.2.0.md](ACTUALIZAR-1.2.0.md). Usa una BD nueva y conserva la anterior;
la política automática se limita a salidas y kilometraje.

Este paquete instala una copia independiente en `C:\AppAllin`. La BD de desarrollo
no se conecta a los usuarios de oficina. El estado definitivo de pruebas figura en
`release.json`; la aceptacion de oficina se registra con INFORME-RETORNO.md.

## Archivos que debes recibir

1. ZIP del programa, su `.sha256` y este manual. Incluye Python 3.12.14,
   PostgreSQL 17.11, Caddy 2.11.7, WinSW 2.12.0, wheels y web compilada.
2. ZIP privado de datos iniciales y su `.sha256`, transferidos separadamente.
3. Ubicacion restringida de OneDrive corporativo y una ubicacion privada distinta
   para entregar la clave de recuperacion al administrador.

El programa no incluye datos de la flota, credenciales, Oracle, perfiles de Chrome
ni automatizaciones corporativas originales. No requiere Docker, Node, Git,
Office ni Python global para servir la pagina. Las extracciones existentes si
dependen de la sesion corporativa de Windows, Excel, Chrome y OneDrive.

## 1. Diagnostico sin cambios

Descomprime el programa en una carpeta temporal propia. Desde esa carpeta:

Si Windows bloquea scripts recibidos por transferencia, verifica primero el
SHA-256 del ZIP y ejecuta `Unblock-File -LiteralPath 'RUTA_DEL_ZIP_VERIFICADO'`
antes de extraerlo otra vez. No cambies la politica global de PowerShell.

```powershell
.\tools\Diagnosticar.ps1 | Out-File .\diagnostico-oficina.json -Encoding utf8
```

Comprueba Windows x64, permisos de administrador, al menos 40 GB libres (aumentar
segun volumen real), puertos 8002, 5434 y 8443 libres, red privada/corporativa,
nombre del equipo resoluble desde otro cliente y que no haya otra instalacion
appAllin en la ruta elegida. No cierres procesos ajenos para liberar puertos.
Revisa que la carpeta de OneDrive este restringida al administrador y que la
clave de recuperacion vaya fuera de esa carpeta y de `C:\AppAllin`.

Inspecciona las automatizaciones actuales sin ejecutarlas: ultimos recibos de KM,
ultima ejecucion Chrome, estados y cobertura de `cargas.sqlite3`, rutas de las
bases completas y stock. No copies tokens de los recibos al informe.

## 2. Instalacion local

Verifica la huella del ZIP contra su archivo `.sha256`, recibido por el mismo
canal de entrega autorizado. Abre **Windows PowerShell como administrador**.
No ejecutes un instalador recibido de un origen diferente.

```powershell
.\tools\Instalar.ps1 -InitialData 'D:\Transferencia\appAllin-Datos-Iniciales-2026-10-28.zip' `
  -RecoveryKeyFile 'D:\CustodiaAdministrador\appAllin-recovery.key' `
  -OneDriveBackupFolder 'C:\Users\OPERADOR\OneDrive - EMPRESA\RespaldoRestringido'
```

Sustituye las rutas por las verificadas. No uses una carpeta publica de OneDrive.
El instalador crea una raiz nueva y se detiene ante puertos ocupados. Nunca debe
reutilizar una instalacion incompleta como si fuera nueva. Conserva sus archivos
para diagnosticar el fallo antes de decidir una limpieza o recuperacion explicita.

Se solicita por consola oculta la contrasena inicial de `administrador` (12 o mas
caracteres). No la escribas en el prompt del agente ni en el informe de retorno.
La clave de recuperacion se entrega al administrador; conservarla es indispensable
para recuperar copias cifradas en otra PC. El servidor conserva solo su proteccion
DPAPI con ACL local restringida.

```powershell
C:\AppAllin\tools\Verificar.ps1
C:\AppAllin\tools\Usuarios.ps1 -Command create -Username usuario.consulta -Role viewer
```

Comprueba que PostgreSQL, API, worker y HTTPS esten iniciados. Comprueba autenticacion
y los cinco apartados antes de abrir el firewall. No hay registro publico de cuentas.
El modo desarrollo sin autenticacion se conserva solo para uso local de desarrollo;
el instalador de oficina siempre activa cuentas, cookies seguras y origen HTTPS.

El acceso usa el botón «Iniciar sesión», muestra «Iniciando sesión…» mientras
espera la respuesta e impide reenviar el mismo intento. Un rechazo de credenciales
se muestra expresamente y conserva los campos para corregirlos; no se presenta
como si fuera el estado inicial de la página.

## 3. Capturas y respaldo diario

Copia `tools\bridge.example.json` a una ubicacion privada de configuracion y completa
las rutas reales. `shared_root` debe ser `C:\AppAllin\shared\bridge`.
`period_identity` debe corresponder en SQLite a los destinos corporativos reales;
no selecciones cualquier identidad solo porque tiene fechas recientes.

```powershell
C:\AppAllin\tools\Configurar-Automatizacion.ps1 -BridgeConfig 'D:\Transferencia\bridge-oficina.json' `
  -Operator 'DOMINIO\operador'
```

La tarea de captura corre cada cinco minutos y al iniciar sesion, bajo el operador
que ya usa las automatizaciones. El respaldo corre a las 20:00, con el huso horario
Windows `SA Pacific Standard Time` (Lima); el script verifica este requisito sin
cambiar el reloj. Los servicios no dependen de esa sesion.

El puente solo lee resultados. No vuelve a lanzar el flujo de las 06:47, Oracle,
Excel, Chrome, ni el envio de correo. Un intento posterior fallido invalida evidencia
previa. Salidas requiere cobertura SQLite continua hasta ayer. Stock conserva el
archivo exportado completo, hora del recibo de guardado, repeticiones y cantidades
negativas; esa hora acredita guardado/verificacion, no una hora de consulta del ERP
que el sistema original no haya registrado.

Los archivos se publican mediante carpeta atomica en `shared\bridge\inbox`.
Kilometraje y salidas se revisan juntos para el mismo dia, heredando las otras cinco
fuentes. Las advertencias requieren revision en Preventivos > Importaciones.
Stock se almacena por separado y no afecta calculos ni agrega un sexto apartado.

Haz una captura controlada **de resultados ya existentes** bajo el operador:

```powershell
$version=(Get-Content C:\AppAllin\active.json -Raw | ConvertFrom-Json).version
& "C:\AppAllin\releases\$version\venv\Scripts\python.exe" -m allin_worker.capture_bridge C:\AppAllin\shared\bridge\config.json
```

Verifica individualmente captura, carga y publicacion en `/system/ingestions` con
cuenta administradora y en el estado visible. No interpretes falta de captura como
una autorizacion para reejecutar correos o extracciones antiguas.

```powershell
C:\AppAllin\tools\Respaldar.ps1
```

La copia local se verifica despues de cifrar. OneDrive recibe solo `.aibenc`.
El estado `copied_sync_unconfirmed` significa copia local a la carpeta sincronizada,
no confirmacion de subida remota. Comprueba sincronizacion real y restaura una copia
descargada del almacenamiento corporativo siguiendo RECUPERACION.md.

## 4. Acceso de clientes

```powershell
C:\AppAllin\tools\Generar-Clientes.ps1 -Destination 'D:\Transferencia\appAllin-Clientes'
C:\AppAllin\tools\Abrir-LAN.ps1 -AuthorizedSubnet 'LocalSubnet'
```

La regla se limita a perfiles Domain/Private. Si la red autorizada tiene un CIDR
mas preciso, utilizalo. No abras el router ni publiques PostgreSQL. El paquete de
clientes contiene solo el certificado publico y el acceso directo. En cada cliente:

```powershell
.\Configurar-Cliente.ps1
```

Abre `https://NOMBRE-PC:8443/app`. Prueba una cuenta de consulta, enlaces directos,
los cinco apartados y el rechazo de escrituras HTTP. Conserva el certificado del
servidor entre actualizaciones. Nunca distribuyas `shared\pki` a clientes.

## 5. Versiones futuras

Construye en desarrollo con `uv run python scripts/office/build_release.py --version 1.2.0 --validation-report data/local/office-install/validation-1.2.0.json`
despues de fijar las pruebas específicas de la versión en ese informe y revisar
`scripts/office/release-policy.json`. El constructor incluye los archivos guardados
reales, aunque todavia no esten en un commit. Cada dependencia externa tiene version
y huella; Caddy se contrasta ademas con las sumas publicadas por el proveedor.

En oficina descomprime el nuevo paquete y ejecuta **su** actualizador:

```powershell
.\tools\Actualizar.ps1 -Root C:\AppAllin -Package 'D:\Transferencia\appAllin-nueva-version'
```

Se bloquean escrituras, se espera al worker, se verifica el respaldo y se prepara
otro entorno Python antes de cambiar la version activa. El esquema debe estar en
la lista compatible del paquete. Ante fallo, solo se recupera codigo compatible
con el esquema real. Nunca se restaura automaticamente una BD anterior.

Para la entrega 1.1.0, sigue [ACTUALIZAR-1.1.0.md](ACTUALIZAR-1.1.0.md).
Incluye migraciones hasta 0036 y adaptación transaccional de frecuencias con
equivalencia antes de guardar, auditoría y recálculo en el worker.

La corrección vigente es [ACTUALIZAR-1.1.1.md](ACTUALIZAR-1.1.1.md): conserva la
excepción HTTP de instalaciones existentes y corrige Alembic/ACL. La instalación
nueva sigue usando HTTPS. No aplicar 1.1.0 a una configuración HTTP existente.

## Aceptacion de oficina

No declarar el servidor operativo solo porque el ZIP existe. Completar
INFORME-RETORNO.md: instalacion limpia, reinicio real, acceso desde otra PC, diez
sesiones independientes, primera ejecucion diaria real, sesion bloqueada, respaldo
externo recuperado y ensayo de actualizacion con un registro operativo intermedio.
Los ensayos locales sin elevacion no acreditan servicios Windows ni LAN de oficina.

Referencias: [PostgreSQL Windows](https://www.postgresql.org/download/windows/),
[Caddy HTTPS local](https://caddyserver.com/docs/automatic-https),
[Caddy como servicio](https://caddyserver.com/docs/running),
[WinSW 2.12](https://github.com/winsw/winsw/releases/tag/v2.12.0).
