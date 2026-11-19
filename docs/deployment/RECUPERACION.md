# Recuperacion sin perder operaciones posteriores

Para la transferencia con BD de 1.2.0, seguir ACTUALIZAR-1.2.0.md: antes de abrir
escrituras se puede seleccionar de nuevo la BD anterior, que permanece intacta.
No restaurar una copia encima de ella. Los volcados que contienen extensiones como
pg_stat_statements necesitan al propietario del clúster al restaurar; switch_data.py
ya lo gestiona y devuelve tablas/secuencias a la cuenta normal de la aplicación.

Una actualizacion de codigo fallida puede volver al codigo anterior solo si su
manifiesto acepta el esquema real. El actualizador comprueba esa revision; no hace
downgrade Alembic ni restaura datos automaticamente. Si queda maintenance.json,
mantenerlo hasta diagnosticar el fallo. Conservar carpeta de version y logs privados.

No ejecutar la restauracion inicial sobre una BD con tablas: la herramienta lo
rechaza. Para recuperar un respaldo, primero conservar la BD y archivos actuales,
e identificar con el administrador las operaciones posteriores a la copia elegida.

1. Obtener del administrador la clave de recuperacion custodiada separadamente.
2. Descargar la copia `.aibenc` desde OneDrive a una ubicacion privada y comparar
   SHA-256 con el informe de respaldo. La existencia en carpeta local no acredita
   que haya estado sincronizada remotamente.
3. Con el Python de una version instalada, descifrar:

```powershell
$version=(Get-Content C:\AppAllin\active.json -Raw | ConvertFrom-Json).version
& "C:\AppAllin\releases\$version\venv\Scripts\python.exe" C:\AppAllin\tools\office_data.py decrypt `
  --file D:\Privado\copia.aibenc --recovery-file D:\Custodia\appAllin-recovery.key `
  --pg-bin C:\AppAllin\runtime\pgsql\bin
```

4. Restaurar el ZIP recuperado con `office_data.py restore` usando un archivo
   ALLIN_CONFIG_FILE independiente que apunte a una BD **nueva y vacia** y a una
   carpeta de fuentes nueva. `--root` debe ser tambien una raiz de recuperacion
   preparada, con subcarpeta shared. No cambiar server.env de produccion para esto.
5. Verificar todos los conteos, fuentes y Alembic antes de migrar la copia.
6. La herramienta recupera los certificados y la bandeja privada en la raiz nueva,
   adapta las rutas de capturas y conserva la configuracion anterior en
   `shared/recovery-config`. Revisar nombre, rutas, ACL y conexion antes de usarla.
   Las credenciales actuales no se sobreescriben. Para una instalacion totalmente
   nueva desde el ZIP descifrado, `Instalar.ps1 -Recovery` conserva las cuentas
   restauradas e importa la clave custodiada; se mantienen las demas restricciones
   de instalacion nueva, puertos libres y datos verificados.
7. Probar cuentas, cinco apartados, auditoria y consultas. Si se recupera en otra
   PC, volver a proteger la clave con DPAPI de esa PC; una clave DPAPI antigua no
   es portable. Conservar la clave de recuperacion original.
8. Solo despues de aceptar la copia, planificar el cambio explicito de servicio.
   Registrar y resolver las operaciones posteriores; no descartarlas en silencio.

Los respaldos se verifican por cifrado autenticado en bloques y una marca final;
una clave equivocada, alteracion o truncamiento impide la recuperacion. Los ZIP
descifrados contienen datos y configuracion privados: mantener ACL restringidas
y retirarlos del area de transferencia cuando termine la recuperacion aprobada.
