# Navegación nueva y primer recorrido de Componentes

Entrega local del 2026-11-04 en `codex/reorganizacion-app`, sobre la base recuperable
`36164fb5d0eaaf13f56232c979013d03e8e263d6`. Se conservan los cambios documentales de
etapa 1 y las referencias de recuperación de etapa 0. Esta entrega no crea otro
producto ni publica un remoto.

## Resultado revisable

- Nueva distribución optativa: Inicio, Alertas, Flota, Mantenimiento, Catálogo y Datos.
  Las entradas reutilizan las consultas actuales, sin destinos vacíos.
- Catálogo → Componentes mantiene consulta paginada y detalle de página con Productos
  y uso, Frecuencias y Control de salidas. Código ERP también tiene página propia;
  su apertura contextual desde el componente conserva el mismo editor en diálogo.
- Se conservan editores de variantes, asociación, reglas, simulación, frecuencia,
  mínimos, disponibilidad y auditoría. No se duplican fórmulas ni operaciones.
- Encabezado compacto, barra lateral plegable, menú móvil, colores y controles
  consistentes con los diseños existentes. La revisión visual incluye escritorio
  1440×1000 y móvil 390×844.
- Regreso con filtros repetidos, orden, página y foco; URL directa, recarga e
  historial. Los borradores se mantienen en memoria tras errores y se descartan
  únicamente tras una decisión explícita; no se serializan en navegación.
- Por clasificar usa exclusivamente unclassified. La revisión amplia conserva
  pending/conflict/unclassified. Grupos con varios sistemas o un sistema discordante
  muestran revisión de identidad y acceso por código, sin edición compartida.

## Verificación

| Comprobación | Resultado |
| --- | --- |
| Python `uv run pytest -q` | 413 aprobadas. |
| Ruff | Sin incidencias. |
| Build TypeScript/Vite y formato web | Aprobados. Se mantienen los módulos diferidos. |
| Suite web completa, dos procesos | 100 aprobadas; 11 regresiones específicas aprobadas tras ampliar la protección a diálogos. |
| Adaptadores | 25 casos con vistas anteriores, identidades, filtros repetidos y alcance MP; sin destinos inválidos. |
| Flujo de Catálogo aislado | Clasificación, variantes, simulación y guardado; frecuencia, 409 sin reintento, borrador, descarte, perfil de consulta sin escrituras, historial, recarga y foco. |
| Consulta real en API 8002 | Seis entradas recorridas; cinco lectores operativos respondieron 200. Inicio ofrece accesos sin inventar un resumen. |
| Comparación real de Catálogo | Filas, orden y valores idénticos con la misma consulta en ambas distribuciones; tres secciones, recarga y regreso. |
| Escritorio y móvil | Capturas revisadas a 1440×1000 y 390×844, menú móvil cerrado/desplegado, sin desborde. |
| Alembic | Sin operaciones nuevas; revisión `0039_alert_query_indexes`. |
| Comparación con etapa 0 después del smoke | 66 conteos de tablas, hashes de 39 tablas operativas y 10 secuencias conservados. |

Evidencia privada: `data/local/reorganization-stage2-20261104/`: logs de pruebas,
capturas sintéticas y reales, `live-verification.json`, métricas HTTP y
`database-check.json`. No se incorporan a Git. Las consultas y capturas reales usan
solo esta copia; la API temporal impone transacciones de lectura y el navegador
bloquea métodos de escritura. No hubo intentos de escritura, errores JavaScript ni
fallos HTTP en el recorrido verificado. API temporal y PostgreSQL se devuelven al
estado detenido inicial; no se ejecuta el worker ni la preparación de consultas.

La consulta agrupada reutiliza el mismo endpoint y caché: en esta sesión, carga fría
de 3,14 s y respuestas filtradas calientes de aproximadamente 10–17 ms. La navegación
de Catálogo no carga consultas de flota, proyección o análisis. Estos tiempos describen
esta sesión local, no una prueba de carga ni una mejora del lector existente.

El primer pase de la suite tuvo un timeout de Ficha; pasó aislado y en la suite
completa posterior, sin relajar la expectativa. Las incidencias de fixture durante
la creación de pruebas quedaron corregidas. Siguen pendientes las dos vulnerabilidades
npm conocidas de etapa 0 y el 404 de favicon observado al abrir la web; no impiden
el recorrido ni se modificaron dependencias en esta entrega.

Las escrituras de navegador usan respuestas aisladas de Playwright. La comprobación
real consulta exclusivamente esta copia: API/web 8002 y PostgreSQL 5434,
`allin_analisis`. El esquema permanece en `0039_alert_query_indexes`.

## Activación y retorno

Con la app integrada iniciada mediante `scripts/start_app.ps1`, abrir
`http://127.0.0.1:8002/app/catalogo/componentes`, o pulsar **Nueva navegación** en la
barra anterior. **Navegación anterior** adapta la URL y cambia la preferencia local;
no restaura el respaldo ni altera datos. Se conserva la navegación antigua durante
la transición. Los enlaces heredados siguen funcionando.

La etapa 3 completa sigue abierta: falta mover la administración del catálogo
técnico y cerrar todos los recorridos del área. El resumen de Inicio, los lectores
pendientes y las reorganizaciones completas de otras áreas corresponden a etapas
posteriores. Los diseños y recorridos se revisaron técnicamente y con la autorización
del usuario actual; no se realizaron pruebas de uso con usuarios nuevos.
