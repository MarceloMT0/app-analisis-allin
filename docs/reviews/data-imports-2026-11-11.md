# Importaciones en Datos — 2026-11-11

La ruta `/app/datos/importaciones` separa Actualizar desde Excel e Historial con
el estilo de Flota y Datos. Reutiliza `ExcelImport`, sus endpoints y acciones:
no existe un segundo cargador. La interfaz clásica sigue disponible.

La carga identifica fuentes con nombres legibles y conserva los nombres XLSX.
La revisión distingue filas anteriores/nuevas, fechas máximas/válidas, errores y
advertencias. Aplicar requiere confirmación explícita; no hay reintento automático
de escrituras. La lectura de estado se repite cada dos segundos únicamente mientras
el proceso está en espera/revisión/importación. La recuperación de una carga
interrumpida conserva su identidad y archivos esperados.

Historial muestra hasta 20 cargas y 50 lotes recientes, indicando los límites del
contrato actual. Toda la fila abre el informe compartido, con detalle en URL,
Escape/clic fuera y foco restaurado. Las consultas de lotes y detalle se cargan
bajo demanda. No se consulta el panel preventivo para presentar Importaciones.
El perfil de consulta no recibe controles de escritura. No se implementa descarga.

## Comprobaciones

- Línea base de navegador: las tres pruebas existentes de Excel pasaban antes
  de editar. Tras el cambio pasan siete: carga/revisión/confirmación única,
  archivos inválidos/desconocidos, fuentes reemplazadas/conservadas, historial y
  recarga del informe, foco, recuperación sin duplicar trabajo, descarte,
  seguimiento automático y perfil de consulta. Todas las escrituras se interceptan.
- `tests/imports/test_manifest.py`: 3 aprobadas.
- Build TypeScript/Vite, Prettier y Ruff aprobados. `alembic check`: sin cambios.
- Navegación real solo GET/HEAD a 1440, 1024, 390 y 320 px: un título principal,
  sin desbordamiento horizontal de la página. Historial e informe reales abiertos
  y cerrados sin importar archivos. Capturas en `data/local/reports/imports-2026-11-11`.

## Fallo preexistente y corrección posterior de la suite del worker

`uv run pytest -q tests/worker/test_excel_uploads.py` termina con 12 errores de
preparación. Su fixture `_sources` genera una sola fila por tabla y llama a
`calculate_preventivos`; la regla vigente exige una fecha común con al menos 20
registros de Salidas y Kilometraje. Falla antes de ejecutar los casos de importación.
La entrega no modifica esos tests, el worker ni la regla de corte. Hace falta
actualizar sus datos sintéticos antes de acreditar nuevamente esa suite completa.

En el cierre posterior del 2026-11-11 se actualizaron esos datos sintéticos sin
alterar el worker ni el umbral: las **12 pruebas pasan**. La revisión global detectó
otros tres consumidores de un generador antiguo; corregidos y aprobados también.
Ver [cierre y alcance exacto de las comprobaciones](reorganization-closure-2026-11-11.md).

No se modifican datos operativos, fuentes, referencias legacy ni la otra instalación.
Sin migraciones, commits, ramas, etiquetas o remotos. El cierre integral de la etapa 6
no se da por completado.
