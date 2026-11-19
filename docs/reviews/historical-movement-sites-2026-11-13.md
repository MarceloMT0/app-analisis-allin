# Entrega de Sede histórica y Stock — 2026-11-13

## Resultado

Implementado según [DEC-088](../decisions/088-historical-movement-sites.md):

- Columna opcional Sede en Salidas, con original conservado y revisión de nombres,
  ausencias y correspondencias desconocidas durante la importación.
- Registro compartido de nombres, alias explícitos, depósitos y capacidades de
  filtrado. Su firma participa en la reutilización de productos.
- Atribución neta separada del evento operativo; anulaciones antes de selección,
  cantidades/costos por sede y detalle de filas de origen.
- Selección de observaciones completas en Repeticiones, Histórico y Líquidos,
  conservando límites, validez, referencias, kilómetros y otras sedes participantes.
- Filtros en Panel, Salidas, Por componente e historiales contextuales; publicación,
  selección, páginas y regreso conservados. Las tarjetas globales mantienen su lugar.
- Stock por los cinco depósitos declarados o por depósitos sin sede asignada,
  siempre frente a demanda global. Posiciones y alternativas permanecen explicables.
- Migración aditiva 0040 aplicada únicamente en PostgreSQL 5434, `allin_analisis`.

No se asignó sede vigente a buses, no se cambiaron MPs, proyección, demanda histórica,
frecuencias, compatibilidades ni operaciones. No se cargó el archivo privado de Stock,
no se modificó legacy/oficina y no se crearon commits, ramas, etiquetas o remotos.

## Verificación

Las cifras siguientes corresponden a selecciones ejecutadas; no son acumulables
porque comparten algunos archivos de pruebas.

| Comprobación | Resultado |
|---|---|
| Línea base de reglas/API de Análisis, repeticiones y Stock | 32 pasaron |
| Selección ampliada Python: Preventivos, Panel, históricos, líquidos, Stock e importación | 130 pasaron |
| Rendimiento, caché, capturas, reglas y nuevos lectores | 73 pasaron; 2 restricciones de espacio |
| Lectores específicos de Sede y XLSX opcional, después del cierre | 7 pasaron |
| Dos casos de captura repetidos con capacidad simulada, solo en fixtures | 2 pasaron |
| Navegador: Panel, Salidas, Por componente, importaciones, ficha, históricos, líquidos, repeticiones y Stock | 78 pasaron |
| Ruff, build, Prettier y Alembic check | Correctos |
| Migración local y metadatos | Revisión 0040; sin operaciones de actualización pendientes |

Las pruebas nuevas verifican conciliación con anulaciones de otra sede o sin sede,
atribución de importes, selección múltiple sin duplicar el padre, consulta exacta
por componente, productos reutilizados y publicación anterior. También comprueban
intervalos y casos con ambas sedes visibles, comparativos de líquidos sin cambios,
Stock local con demanda global y preservación de los bytes del XLSX de entrada.

La selección final de navegador se ejecutó con:

```powershell
npm test -- tests/sites.spec.ts tests/analysis-dashboard.spec.ts tests/data-outputs.spec.ts tests/repeated-outputs.spec.ts tests/stock.spec.ts tests/historical-life.spec.ts tests/liquid-consumption.spec.ts tests/ficha.spec.ts tests/analysis.spec.ts tests/excel-import.spec.ts --workers=2
```

Se revisaron capturas a 1440, 1024, 390 y 320 px: sin desbordamiento horizontal de
la página y conservando la presentación existente. Capturas y comprobaciones reales
quedaron exclusivamente en `data/local/site-attribution`, ignorado por Git.

La aplicación real quedó encendida en `http://127.0.0.1:8002`. Se abrieron Panel y
Stock bloqueando métodos distintos de GET/HEAD: cero escrituras y cero errores de
JavaScript. El lector de opciones respondió 200; la publicación vigente anterior
devolvió `sites_available=false`, sin inventar asignaciones ni adoptar otra versión.

## Límites y comprobaciones externas

Comprobación real completada el 2026-11-14 con los Excel de Salidas y Kilometraje
aportados y autorizados por el usuario. Se validaron Sede, las fechas publicadas,
los filtros y el detalle en navegador, conservando las publicaciones anteriores.
La prueba detectó y corrigió una limpieza de lectores que eliminaba el marcador
y las evidencias de Sede, además del recorrido cuadrático de revisiones al guardar
muchos resultados. Ver [actualización y pruebas](source-update-sites-2026-11-14.md).
Las consultas abiertas siguen adoptando nuevas publicaciones explícitamente.

Los dos fallos de captura corresponden a
`test_office_pair_reuses_review_and_publication_after_restart`, en sus dos variantes:
el entorno no cumple los 16 GiB libres exigidos por `stage_capture`. No se redujo ni
se modificó esa protección. La misma prueba pasó con 20 GiB simulados únicamente
dentro del proceso de pytest y con bases/archivos temporales aislados. Esto no
acredita que la capacidad física del equipo ya se haya resuelto.
