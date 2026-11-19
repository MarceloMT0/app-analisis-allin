# appAllin 1.2.0: versión nueva con la BD de desarrollo

Aclaración del 2026-11-12: la BD/instalación anterior se conserva solo durante la
comprobación del cambio. Después se retira para que solo quede la nueva ocupando
espacio. Seguir [SUSTITUCION-COMPLETA-1.2.0.md](SUSTITUCION-COMPLETA-1.2.0.md)
y su prompt actualizado para completar la entrega.

Entrega solicitada el 2026-11-11: llevar a oficina el programa actual y la BD actual
de este equipo. Desde ese punto, actualizar automáticamente solo salidas y
kilometraje. La copia transferida es la base de datos operativa elegida por el usuario.

## Qué hace

- Incluye la interfaz definitiva (Flota, Mantenimiento, Catálogo, Datos y Alertas),
  los apartados y optimizaciones actuales y el esquema 0039.
- Restaura la BD entregada en una BD nueva del PostgreSQL existente. Conserva sus
  configuraciones, frecuencias, clasificaciones, operaciones, auditorías, fuentes y
  publicaciones. No readapta las frecuencias ni recrea excepciones por familia.
- Conserva las cuentas y contraseñas de oficina, su URL, HTTP configurado, servicios,
  certificados, respaldos y tareas. Las sesiones se inician nuevamente al cambiar BD.
- Mantiene la BD anterior de oficina disponible para recuperación. Los datos
  operativos exclusivos de esa BD anterior permanecen allí; no se mezclan con la
  copia elegida de este equipo.
- La política `shared\automatic-sources.json` habilita solo kilometraje y salidas.
  El puente y el worker obedecen la misma política. Stock queda pausado; los demás
  cinco archivos del lote se heredan de la base transferida al importar KM/salidas.

## Archivos de la entrega única privada

- `programa/appAllin-Oficina-1.2.0-win-x64.zip` y su SHA-256.
- `datos/appAllin-Datos-1.2.0-2026-11-11.zip` y su SHA-256.
- Instrucciones y prompt para el agente.

La copia de datos contiene información interna. Su manifiesto registra fecha de
creación, esquema, conteos de tablas y huellas de fuentes. El ZIP de programa sigue
separado de la información privada, dentro de la misma entrega de transferencia.

## Aplicación en oficina

Usar la instalación existente `C:\AppAllin`. Extraer el ZIP interior del programa
en una carpeta nueva `candidato-1.2.0`. El ZIP de datos se pasa cerrado al actualizador.
No ejecutar Instalar.ps1 sobre la instalación existente ni restaurar sobre su BD.

La entrega externa usa ZIP64 por su tamaño. Para extraerla se puede usar el Python
ya instalado de appAllin, sin depender de los límites del compresor de PowerShell:

```powershell
& 'C:\AppAllin\runtime\python\python.exe' -m zipfile -e 'RUTA\appAllin-Actualizar-1.2.0-CON-DATOS.zip' 'RUTA\entrega-1.2.0'
```

Desde PowerShell elevado, con la ventana de actualización ya autorizada:

```powershell
$candidate='C:\Users\gmonje\Documents\AppAllin\candidato-1.2.0'
$data='C:\Users\gmonje\Documents\AppAllin\entrega-1.2.0\datos\appAllin-Datos-1.2.0-2026-11-11.zip'
& "$candidate\tools\Actualizar.ps1" -Root 'C:\AppAllin' -Package $candidate -DataPackage $data
& "$candidate\tools\Verificar.ps1" -Root 'C:\AppAllin'
```

Ajustar las rutas de transferencia, conservando ZIPs y `.sha256` juntos. El agente
verifica sus huellas y los archivos del programa. No es necesario cambiar las
preferencias de acceso de oficina ni repetir autorizaciones ya concedidas.

El actualizador comprueba configuración y espacio antes de parar servicios. La
reserva contempla conservar la BD anterior, restaurar la nueva y seguir calculando
y respaldando. El informe de falta de espacio indica GiB requeridos/disponibles;
no borra respaldos, datos o publicaciones para hacer lugar.

Después espera trabajos, crea respaldo previo, prepara el código y restaura la BD
al lado de la anterior. La restauración usa al propietario del clúster para las
extensiones de PostgreSQL, y asigna las tablas/secuencias de la aplicación al usuario
normal existente. No concede superusuario a la cuenta usada por la página.

Los fuentes se guardan en `shared\data-versions\1.2.0\sources` y sus rutas se
reubican conservando identificadores y huellas. Se comprueban conteos, esquema y
cuentas antes de activar la configuración nueva. La preparación preserva la
configuración de negocio y solo encola el cálculo de la versión.

## Comprobar después

1. Versión 1.2.0, esquema 0039, servicios activos y misma URL de acceso.
2. Login con las cuentas habituales; nueva navegación y datos/configuración de la
   copia entregada. Comprobar también desde una segunda PC y recargar navegadores.
3. Revisar `shared\logs\release-1.2.0-preparation.json`, el trabajo `office_release`
   y su publicación. Si no hay espacio para calcular, se conserva la última consulta
   válida y se informa el motivo.
4. Verificar que la política habilita exactamente `kilometraje` y `salidas`.
   Reutilizar los resultados y recibos existentes de oficina; no ejecutar otra vez
   Oracle, Chrome, Excel o correos. No cambiar las tareas corporativas originales.
5. Confirmar que la carga diaria hereda las otras cinco fuentes del lote transferido
   y conserva los cambios operativos. Stock no debe generar capturas nuevas.
6. Conservar los respaldos y registrar qué se probó y qué falta. No atribuir a la
   instalación pruebas que solo se hicieron en desarrollo.

## Recuperación

Antes de reabrir escrituras, un fallo permite volver al código y BD anteriores:
esa BD no se migró ni se sobrescribió. La copia nueva se conserva para diagnóstico.
El estado está en `shared\config\data-switch-1.2.0.json`; los archivos de conexión
anteriores/nuevos permanecen privados en la misma carpeta.

Después de reabrir el acceso, no volver automáticamente a la BD anterior: primero
respaldar los cambios posteriores de la nueva y definir cómo conservarlos. Las dos
BD siguen disponibles. No eliminar una preparación parcial ni repetir la restauración
sin revisar su estado.

## Prompt para el agente de oficina

> Actualiza appAllin a 1.2.0 llevando la BD incluida de este equipo como nueva base.
> Lee LEEME-ACTUALIZACION.md y release.json. Extrae el programa en una carpeta nueva
> y usa Actualizar.ps1 con -DataPackage apuntando al ZIP privado entregado.
> Conserva URL/HTTP, cuentas/contraseñas, servicios y automatizaciones actuales.
> El usuario ya eligió reemplazar la base activa por esta copia: no mezcles las
> operaciones exclusivas de oficina ni restaures encima de su BD. Conserva la BD
> anterior como hace el procedimiento. No readaptes frecuencias ni vuelvas a crear
> excepciones por familia; conserva las configuraciones y datos transferidos.
> Revisa capacidad real, aplica y comprueba esquema 0039, datos, cuentas, publicación,
> interfaz definitiva y acceso desde otra PC. La actualización automática debe
> habilitar únicamente salidas y kilometraje; stock debe quedar pausado.
> Usa resultados existentes de las automatizaciones, sin repetir extracciones ni
> correos. Continúa con las autorizaciones existentes y pide intervención solo si
> Windows necesita elevación real. Devuelve INFORME-RETORNO-1.2.0.md con resultado,
> BD nueva/anterior, verificaciones, fuentes automáticas y pendientes concretos.
