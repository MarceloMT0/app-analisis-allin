# Actualización real de Salidas y Kilometraje con Sede

El usuario autorizó actualizar `BD_SalidasERP.xlsx` y
`BD_Kilometraje_Allin.xlsx`. Se usó el flujo auditado de carga, revisión y
confirmación en 8002/5434, `allin_analisis`, conservando las otras cinco fuentes
por sus huellas. La revisión no presentó errores ni advertencias. El corte
disponible de ambas fuentes es 2026-11-13.

Sede forma parte de la tabla estructurada de Salidas. La publicación nueva ofrece
BERLIN, CAMIONETA, CANTA, COGORNO, MANCHAY y Sin sede. Los vacíos permanecen sin
asignar; no se completan desde Stock ni desde una supuesta ubicación actual.
Los originales se conservaron sin cambios, comprobando sus SHA-256. Informes,
identificadores, conteos, capturas y trazabilidad privada están exclusivamente en
`data/local/source-update-20261114/`.

## Correcciones necesarias durante la aplicación

El perfilado del worker identificó una demora en `revise_operations`: los
accesos a `Session.new` dentro del recorrido reconstruían repetidamente el
conjunto completo de pendientes. Ahora se capturan new/dirty/deleted una vez y se
descartan las tablas ajenas a revisiones antes de inspeccionar sus cambios.
Conserva el incremento por dominio y la atomicidad de altas, ediciones,
eliminaciones y rollback. La reanudación reutilizó el lote ya importado.

La comprobación final detectó que `prepare_publication` eliminaba `sites-ready`
y `site-evidence`, preparados antes por `prepare_sites`. Se conservaron ambos
productos en la limpieza general. La corrección se publicó con una ejecución nueva
sobre el mismo lote y mediante la cola existente, sin editar resultados históricos
ni volver a cargar fuentes. Las fases válidas reutilizables se mantuvieron.

## Verificación

- Cinco pruebas de núcleo/lector de Sede y 17 de API/importación iniciales.
- 59 pruebas ampliadas de revisiones, rendimiento, compatibilidad, Sede e importación.
- 16 pruebas focalizadas tras corregir la conservación de lectores, incluyendo
  un presupuesto estructural para 2.000 resultados pendientes, operaciones y rollback,
  e idempotencia de la preparación sin borrar las evidencias de Sede.
- Ruff completo, formato de Python afectado y `alembic check` correctos. No cambia
  el esquema ni la presentación, por lo que no se recompila la web para estas correcciones.
- Lectores reales por publicación y por cada Sede, fechas de Salidas/Kilometraje,
  preservación de la publicación anterior y originales verificados.
- Las atribuciones de Sede concilian con los movimientos globales: sin diferencias
  en cantidades, conteos atribuibles ni costos conocidos.
- Navegador real limitado a GET/HEAD: las seis opciones aparecen, el comodín
  `COG*` permite seleccionar COGORNO y el detalle conserva su Sede; sin errores JS.

Las pestañas abiertas con una publicación anterior requieren Actualizar datos o
abrir el enlace fijado a la versión nueva. Stock mantiene su captura y prepara
por separado las nuevas parejas de captura/demanda mediante su cola habitual.
No se modificaron MP, clasificaciones, frecuencias, planes, reglas de conciliación,
oficina ni fuentes originales; no se crearon commits, ramas, etiquetas o remotos.
