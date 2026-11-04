# Prompt para el agente de la PC de oficina

Instala y valida el candidato Windows de appAllin que acompana este documento.
Primero lee LEEME-OFICINA.md, RECUPERACION.md y release.json. Las instrucciones
del usuario autorizan la instalacion independiente en C:\AppAllin y las tareas
propias del paquete. No modifican las automatizaciones corporativas existentes.

Empieza con Diagnosticar.ps1, sin cambios. Inspecciona Windows, permisos, disco,
puertos, nombre/LAN, rutas de fuentes, recibos mas recientes y carpeta restringida
de OneDrive. Si hay conflictos, informa el dato concreto; no cierres procesos ajenos,
no elijas otros puertos silenciosamente y no solicites VPN para esta instalacion local.

Verifica las huellas del programa y del paquete privado separado. Ejecuta el
instalador con las rutas reales. Que el administrador introduzca las contrasenas
por consola oculta; no deben pasar por mensajes, logs o archivos de informe.
Conserva los cinco apartados y comprueba la copia inicial, esquema, servicios,
autenticacion y permisos antes de abrir la LAN.

Configura el puente con las bases completas y la identidad SQLite correcta.
Usa resultados existentes para una primera carga; no vuelvas a ejecutar la
secuencia de las 06:47 ni correos para probar appAllin. No copies tokens del
control Chrome ni contrasenas Oracle a la configuracion de la pagina.

Genera el paquete publico de clientes y comprueba desde otra PC la confianza
HTTPS, consultas y rechazo de cambios con cuenta de consulta. Prueba reinicio
real de servicios, captura con sesion bloqueada y una ejecucion diaria real.
Realiza respaldo, confirma por separado la sincronizacion corporativa y restaura
una copia externa en una BD nueva de prueba. No sobreescribas una BD operativa.

Ensaya dos paquetes de prueba y recuperacion por fallo conservando un registro
operativo creado entre versiones. Si el esquema no es compatible, conserva el
mantenimiento y sigue recuperacion explicita; nunca borres operaciones posteriores.

Devuelve INFORME-RETORNO.md con evidencias, version, URL, fuentes por separado y
pendientes concretos. Distingue probado, fallido y pendiente; no declares operativo
lo que no se haya probado en esta PC y desde un cliente LAN.
