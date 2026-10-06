# Importacion de Excel desde la app

## Uso cotidiano

1. Actualizar, recalcular y guardar las bases XLSX en Excel. Cerrar los libros.
2. En Allin, abrir **Preventivos > Importaciones**.
3. Elegir solo los Excel actualizados y pulsar **Cargar y revisar**.
4. Revisar filas, fechas validas, errores y advertencias. Confirmar que son bases completas.
5. Pulsar **Aplicar actualizacion** y mantener Allin encendido hasta finalizar.

No hacen falta comandos ni ingreso fila por fila. No existe sincronizacion automatica al guardar un Excel: la app cambia al aplicar una importacion. No se escribe de regreso a las bases ni al XLSM.

## Contrato y limites

- Se aceptan exclusivamente los siete nombres de `PILOT_SOURCE_FILENAMES`, con las tablas y encabezados de `PREVENTIVOS_SOURCE_SPECS`. Solo XLSX, sin macros ni cifrado, hasta 64 MiB por libro; limite de contenido ZIP descomprimido de 1 GiB.
- Se pueden elegir uno o varios archivos. Los no elegidos se copian del ultimo lote publicado y se verifican con su SHA-256. Sin lote inicial se requieren los siete.
- Cada archivo contiene la **base completa** de esa fuente, no solo las filas nuevas del dia. No se hace append ni se inventa una clave de deduplicacion de filas.
- Las nuevas filas deben pertenecer a la tabla estructurada de Excel. El lector usa los resultados guardados de las formulas; no ejecuta Excel ni recalcula formulas.
- Se revisan estructura, tablas vacias, fechas de kilometraje/salidas/historico, padrones y recorrido numerico finito. Se bloquean filas invalidas en esas validaciones; no se aplican silenciosamente solo las filas buenas. Flota tampoco admite padrones duplicados. Esto no constituye equivalencia funcional de los modulos pendientes.
- La revision muestra fecha maxima y fecha maxima valida por separado. Advierte disminucion de filas y retroceso de las fechas de km/salidas. El usuario debe revisar estas advertencias y confirmar; la app no puede probar que un Excel contiene toda la historia solo por su cantidad de filas.
- Si todas las huellas son iguales a las del lote vigente, termina `unchanged`: sin duplicar lote ni recalculo. Un libro guardado otra vez puede tener bytes distintos aunque los valores sean iguales; no se promete deduplicacion semantica.
- Una carga activa a la vez en el piloto. Se conserva su estado al recargar la pagina. Se pueden descartar cargas antes de aplicar; no se cancela a mitad de importacion/calculo.
- Los archivos descartados o fallidos se conservan privados para diagnostico; no hay limpieza automatica ni politica de retencion definida. Vigilar el espacio disponible. No versionarlos en Git.

## Flujo tecnico

`receiving -> queued -> validating -> ready -> approved -> importing -> completed`

Salidas alternativas: `unchanged`, `failed`, `cancelled`. Solo `ready` permite confirmar. Si cambia el lote base mientras se revisaba, es necesario iniciar otra carga.

- API: recibe bytes limitados por archivo y crea `excel_import_jobs`. No analiza libros ni ejecuta calculos dentro de HTTP.
- Worker: verifica huellas, hereda fuentes no seleccionadas, revisa las tablas, importa y calcula.
- Directorios privados: `ALLIN_SOURCE_BATCH_ROOT/import-<UUID>/`, sin rutas elegidas por el navegador. El manifiesto fija las huellas verificadas en la revision; se vuelven a verificar antes de importar.
- Alembic `0003_importacion_excel` agrega los trabajos y el estado `staged` sin borrar registros existentes.
- Importacion y calculo son transacciones distintas, pero lote y resultado se hacen visibles juntos al publicar el calculo. Si falla antes, sigue vigente el ultimo lote publicado.
- El worker comparte el bloqueo PostgreSQL `856710321` con los recalculos. Recupera trabajos interrumpidos; si la publicacion ya ocurrio, completa el trabajo sin volver a importar. Los recalculos de MP pendientes se redirigen al lote publicado vigente para incluir registros hechos durante una importacion.
- Auditoria: actor local, archivos elegidos, huellas, lote base, revision, confirmacion y resultado. Las operaciones MP y acciones de alerta no se reemplazan ni se borran al importar.
- Los comandos CLI originales se conservan para diagnostico y compatibilidad; no ejecutarlos simultaneamente con una carga web. El flujo recomendado al usuario es exclusivamente el panel.

## API

Prefijo: `/preventivos/importaciones/excel`.

| Metodo y ruta | Funcion |
|---|---|
| GET / | Catalogo de nombres permitidos, limite y ultimos 20 trabajos |
| POST / | Crear carga con `selected_files` |
| PUT /{id}/archivos/{nombre} | Cargar bytes del archivo seleccionado |
| POST /{id}/validar | Encolar revision, sin publicar |
| GET /{id} | Consultar progreso e informe |
| POST /{id}/confirmar | Confirmar `complete_sources` y `accept_warnings`, encolar aplicacion |
| POST /{id}/descartar | Descartar antes de procesar/publicar |

No se exponen credenciales ni rutas del equipo en estas respuestas. El piloto sigue limitado a localhost, un usuario y sin login; no desplegarlo en red o Internet sin cambiar ese contrato de seguridad.

## Verificacion y equivalencia

- `tests/worker/test_excel_uploads.py`: fuentes sinteticas, copia parcial de archivos, fechas, rechazo de km vacios/no finitos, no-op, confirmacion, huellas, limites, fallos y recuperacion tras publicar. Prueba que las operaciones se conservan y que el lote anterior permanece activo hasta terminar el calculo.
- `apps/web/tests/excel-import.spec.ts`: API completamente simulada; carga, advertencias, confirmacion, rechazo y ancho movil. No escribe en los datos reales.
- El calculo reutiliza las reglas existentes de `allin_core`; no se agregan reglas preventivas en React ni SQL.
- El lote real `20260903-144348` sustituyo la copia anterior despues de que el usuario corrigiera `RECORRIDO`. Contiene 647029 filas de kilometraje validas, con fecha maxima 2026-09-02; salidas tambien hasta 2026-09-02. Se recalcularon 309 vehiculos.
- La comparacion previa de 309 vehiculos contra el XLSM correspondia al lote anterior. No declarar paridad de los nuevos resultados contra un XLSM que todavia use fuentes antiguas; comparar ambos con las mismas fuentes.
- Validacion integrada: 33 pruebas Python y 8 pruebas de navegador; compilacion limpia despues de `npm ci`, esquema Alembic sincronizado y smoke real de consulta en escritorio/movil. Se declaro `@types/node` como dependencia de desarrollo para compilar tambien las pruebas sin depender de instalaciones residuales.
- La revision de las siete bases reales con el nuevo validador termino sin errores ni advertencias. La carga real del Excel de kilometraje ya actualizado termino `unchanged`, sin crear otro lote ni recalcular de nuevo.

En esta implementacion, `$allin-excel-ui` se uso solo como referencia visual y no se uso la skill de edicion Excel para desarrollar la web.
