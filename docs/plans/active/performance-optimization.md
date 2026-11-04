# Optimización de rendimiento — ejecución

Plan aprobado el 2026-10-22. Referencia: `docs/reviews/performance-audit-2026-10-22.md`.
Conservar reglas, apariencia, publicaciones anteriores y auditoría. Proyección paginada.

## Seguimiento

- [x] 0. Instrumentación, procedimiento reproducible y PostgreSQL.
- [x] 1. Resumen ERP, revisiones, catálogo compartido y lecturas separadas.
- [x] 2. Ficha indexada, Proyección progresiva y formateadores.
- [x] 3. Recursos, carga por módulo, refrescos, cancelación y CSS.
- [x] 4. Entradas consistentes, fases reutilizables y cola agrupada.
- [x] 5. Compatibilidad sin duplicación y arranque incremental.
- [x] Equivalencia, pruebas completas, smoke, mediciones e informe final.

## Condiciones

Servicios exclusivos de esta copia: API 8002, PostgreSQL 5434, Compose appallin-analisis.
Las migraciones son aditivas desde 0023. La preparación se realiza fuera de HTTP.
Los datos/evidencias/respaldos privados permanecen en `data/local`, excluido de Git.
El árbol ya contenía cambios locales al comenzar; se conservan.


## Estado final (2026-10-23)

Etapas implementadas y migraciones 0024–0027 aplicadas a esta copia. Resumen ERP v3
y representaciones de la publicación vigente preparados por el worker; publicaciones
anteriores intactas. pg_stat_statements habilitado solo en PostgreSQL 5434.

Catálogo compartido, revisiones por dominio, consultas separadas, Ficha preparada,
Proyección paginada, carga por módulo, WebP con transparencia, sondeo pequeño y
arranque incremental verificados. Entradas consistentes, fases tipadas reutilizables
y referencias explícitas conservan equivalencia con cálculo completo y publicación
anterior. Compatibilidad comparte evidencia inmutable y mantiene explicación histórica.

La revisión final retiró seis sondeos residuales de Ficha y agrupó las últimas acciones
de Alertas. La prueba del reloj confirma que en reposo solo se consulta estado pequeño;
los documentos de Ficha se actualizan al cambiar la publicación. La caché de propuestas
se invalida por evidencia/catálogo/declaraciones, sin depender de correcciones técnicas.

Verificación: 265 pruebas Python y 67 web (cuatro workers), Ruff, formato, build y
Alembic check; smoke real de los cinco módulos en escritorio/móvil. La ejecución de
16 workers web bajo carga agotó tiempos de cinco pruebas; la suite completa con cuatro
workers pasó sin ampliar timeouts ni introducir reintentos.

El [informe antes/después](../../reviews/performance-optimization-2026-10-22.md) documenta
los 28 hallazgos, mediciones, limitaciones y reversión compatible. Evidencias reales en
`data/local/performance-optimization-20261022`, excluidas de Git. Ningún cambio de Excel,
retención, reglas de negocio o instalación ajena. Los presupuestos son mediciones locales,
no garantías de tiempo para producción.
