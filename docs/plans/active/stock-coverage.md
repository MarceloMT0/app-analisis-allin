# Stock y cobertura: seguimiento de implementación

Fecha: 2026-11-12. Alcance autorizado: copia web/API 8002, PostgreSQL 5434,
`allin_analisis`. Sin cambios de oficina, reglas preventivas ni operaciones de almacén.

- [x] Decisión de consolidación y alternativas: DEC-087.
- [x] Reglas del núcleo y demanda conjunta sin doble conteo.
- [x] Captura manual independiente, revisión, confirmación y auditoría.
- [x] Worker con parejas fijas, recuperación y publicación atómica.
- [x] Lectores preparados, filtros y páginas antes de presentar resultados.
- [x] Pantalla, detalles, alternativas, fechas y regreso contextual.
- [x] Pruebas aisladas, navegador interceptado, build, formato y esquema.
- [x] Comprobación real de navegación en 8002 exclusivamente con GET/HEAD.
- [ ] Primera carga real explícita y contraste con su reporte ERP.

La última comprobación encontró cero instantáneas de stock. No se importó el
archivo de referencia automáticamente ni se fabricaron datos para llenar la vista.
El último punto requiere que el usuario seleccione una captura y declare fecha y
alcance; no bloquea el recorrido implementado ni autoriza reservar o ajustar stock.

Ver [contrato](../../modules/stock.md) e [informe](../../reviews/stock-coverage-2026-11-12.md).
