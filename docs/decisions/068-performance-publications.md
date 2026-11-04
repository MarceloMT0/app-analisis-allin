# DEC-068: consultas preparadas y productos inmutables reutilizables

Fecha: 2026-10-22. Estado: implementada y verificada el 2026-10-23.

## Decisión

Se mantiene una aplicación React/FastAPI/PostgreSQL con worker separado. El rendimiento
se mejora preparando representaciones de consulta, cargando detalle bajo demanda y
reutilizando productos con entradas verificables. La auditoría de referencia es
`docs/reviews/performance-audit-2026-10-22.md`.

- El worker prepara código/descripciones ERP por lote. La API conserva un adaptador
  de lectura para publicaciones aún no preparadas, sin escribir durante una consulta.
- Las revisiones de operaciones son transaccionales y específicas por dominio; el
  catálogo deja de depender del conteo global de auditoría.
- La bandeja y la configuración de Componentes se consultan por separado. Las propuestas
  de aceite se consultan al abrirlas y conservan revisión humana.
- Proyección separa resumen, demanda, vehículos y repuestos paginados. Todas las páginas
  de una vista utilizan un `calculation_id` explícito; una publicación nueva no reemplaza
  solo una parte de la vista abierta.
- Ficha publica representaciones por componente y padrón. Análisis reutiliza metadatos
  publicados y respuestas de agregaciones por publicación y filtros, con caché acotada.
- Cada cálculo preventivo captura operaciones consistentes con REPEATABLE READ y conserva
  una instantánea. Los artefactos usan JSON tipado con un decodificador cerrado y gzip;
  no se utiliza pickle ni se ejecutan nombres de clases recibidos de las fuentes.
- Las firmas incluyen lote, fuentes realmente leídas, reglas y dependencias de cada fase.
  Análisis, histórico, salidas repetidas y proyección pueden referenciar productos de una
  publicación anterior del mismo lote. Las consultas resuelven esas referencias de forma
  explícita; el identificador de la publicación visible sigue siendo el del nuevo cálculo.
- Una ejecución completa sigue disponible mediante `calculate-preventivos --full`.
- Los trabajos pendientes equivalentes se agrupan, con debounce de 2 segundos y máximo
  de 10. Cada solicitud conserva un disparador. Los trabajos activos no cambian de entrada.
  Las importaciones fijan lote; las operaciones dirigidas a la publicación vigente registran
  por separado lote solicitado y efectivo. La recuperación enlaza un trabajo interrumpido
  con su sucesor pendiente cuando lo hay, sin perder disparadores ni violar unicidad.
- Compatibilidad nueva conserva perfiles y declaraciones compartidos e inmutables. La
  explicación pública se expande desde esas copias, nunca desde operaciones actuales.

## Operación

Migraciones aditivas 0024–0027. La preparación de datos es un comando idempotente del
worker, separado de Alembic: `uv run python -m allin_worker.main prepare-queries`.
Los modelos de consulta y resultados anteriores se conservan. No hay borrado de auditoría,
archivo histórico ni modificaciones de Excel.

Los engines de sondeo se reutilizan por proceso. El estado pequeño de publicaciones
reemplaza el sondeo de documentos completos. Se mantienen cancelación, concurrencia
optimista y ausencia de reintentos automáticos de escrituras inciertas.

La aplicación integrada incorpora gzip, políticas explícitas de caché y Server-Timing.
Las métricas omiten SQL, parámetros, rutas concretas de vehículos y documentos. Los logs
de acceso completos de Uvicorn se desactivan en el supervisor local. PostgreSQL de esta
copia habilita pg_stat_statements, sin modificar la otra instalación.

`prepare_app.ps1` prepara dependencias, esquema y build; `start_app.ps1` reutiliza esa
preparación cuando coinciden las huellas de contenido y esquema. Los archivos de estado,
capturas, mediciones e informes con datos reales permanecen en `data/local`, fuera de Git.

## Verificación

Pruebas de equivalencia, paginación, fuentes corruptas, versiones, agrupación y recuperación;
comparación completa/reutilizada y smoke de los cinco módulos. Los presupuestos de tiempo
se comprueban en un equipo controlado; las pruebas ordinarias verifican estructura y bytes.

La reversión de una pantalla puede utilizar los adaptadores anteriores, conservando
el backend que resuelve referencias de productos. Un backend anterior a DEC-068 no
puede leer publicaciones reutilizadas y no constituye una reversión segura. Consultar
el [informe de implementación](../reviews/performance-optimization-2026-10-22.md).
