# appAllin: instrucciones para agentes

appAllin es una sola aplicacion web que migra gradualmente Ficha, Analisis, Preventivos y Proyeccion del sistema XLSM. Componentes es una seccion operativa transversal. El stack actual usa React/TypeScript/Vite, FastAPI, un worker Python, PostgreSQL y Alembic.

## Antes de trabajar

1. Lee [docs/00_HANDOFF.md](docs/00_HANDOFF.md) y sigue la documentacion versionada.
2. `$modificar-fichas-allin` se reserva para modificar el sistema Excel. Para migrar reglas a la web, inspecciona el codigo y los contratos documentados.
3. Si cambia la presentacion visible, consulta `$allin-excel-ui` solo como referencia de identidad y equivalencia visual. No traslades sus procedimientos XLSM a la web.
4. Trata `legacy/`, `ALLIN_LEGACY_ROOT` y los XLSM como referencias de solo lectura, salvo autorizacion expresa.
5. Si el trabajo puede afectar el rendimiento, consulta las
   [decisiones de rendimiento y su fundamento](docs/decisions/068-performance-publications.md#fundamento-de-las-decisiones).

## Mapa

- `apps/web`: interfaz; `apps/api`: HTTP y operaciones; `apps/worker`: importaciones y calculos.
- `packages/allin_core`: reglas de negocio; `allin_contracts`: contratos; `allin_imports`: fuentes; `allin_persistence`: modelos y sesiones PostgreSQL.
- `migrations`: Alembic; `tests` y `apps/web/tests`: pruebas; `scripts`: arranque, validacion y paridad.
- `docs`: requisitos, arquitectura, decisiones, plan y contratos por modulo; `legacy`: fotografia de referencia.
- `data/local` y `fixtures/private`: datos privados excluidos de Git.

## Comandos

Desde la raiz: `uv sync --frozen --all-packages`, `uv run pytest -q` y `uv run ruff check .`. Con PostgreSQL local encendido: `uv run alembic check`. Para abrir y cerrar la app integrada: `.\scripts\start_app.ps1` y `.\scripts\stop_app.ps1`.

Desde `apps/web`: `npm ci`, `npm run build`, `npm test` y `npm run format:check`. Las pruebas de navegador necesitan Chromium de Playwright. Los smoke tests requieren la app local encendida y consultan datos privados; ejecutarlos solo cuando corresponda a la tarea.

## Invariantes

- La interfaz reorganizada es la única presentación vigente (DEC-083). Adaptar
  enlaces antiguos a rutas canónicas sin reintroducir `layout=classic`, el selector
  de módulos ni pantallas duplicadas. Conservar los contratos y formularios compartidos.

- Mantener una sola aplicacion modular; no crear productos independientes por perfil.
- Implementar reglas reutilizables en `packages/allin_core`; no duplicarlas en React, SQL, rutas HTTP ni VBA nuevo.
- Separar importaciones, resultados calculados, operaciones editables y auditoria.
- Procesar importaciones y recalculos prolongados en el worker, fuera de HTTP.
- Usar PostgreSQL y una migracion Alembic para cada cambio de esquema.
- Mantener Excel en paralelo hasta demostrar equivalencia; no escribir de regreso en Excel sin una decision y autorizacion explicitas.
- No incorporar fuentes, XLSM, datos privados, respaldos, caches, logs ni secretos a Git.
- Toda busqueda de texto, incluidas las vistas futuras y los desplegables con buscador, debe admitir el comodin `*` segun [DEC-075](docs/decisions/075-text-search-wildcards.md). Reutilizar `allin_core.text_search`, el adaptador SQL `allin_persistence.text_search` o `apps/web/src/textSearch.ts`; conservar la busqueda habitual sin `*`, los filtros exactos y la paginacion. Verificar equivalencia con los casos compartidos de `tests/fixtures/text-search.json`. No reinterpretar los identificadores de formularios ni las reglas operativas de palabras clave como filtros de busqueda.

- No reintroducir excepciones de frecuencia por familia: `family_frequencies` y la acción `family_frequency` están retiradas por [DEC-076](docs/decisions/076-retire-family-frequency-exceptions.md). Usar los niveles actuales de componente, variante y código, y excepciones técnicas sin condición de familia. Conservar planes y compatibilidad como contratos separados.

- La clasificación del Catálogo es independiente de actividades y tipos de MP: no comparar sus textos con el componente/sistema ni recrear `activity_mismatch` (DEC-077). Conservar los conflictos reales del maestro y las reglas operativas de configuración; ver [DEC-077](docs/decisions/077-catalog-classification-independent-of-mp.md).

- La pertenencia a MP no exige frecuencia en Catálogo ni genera Pendiente por su ausencia. Mostrar «Sin frecuencia definida» y conservar los avisos de reglas operativas explícitas según [DEC-078](docs/decisions/078-catalog-frequency-optional.md); no trasladar esta revisión al cálculo de MP.

## Cierre y memoria

Una tarea termina con pruebas pertinentes, verificacion de esquema y build cuando apliquen, y una revision de datos privados y referencias legacy. Antes de cerrar, comprueba si el cambio vuelve incorrecta alguna documentacion y actualiza solo los documentos afectados.

Antes de cerrar, [registra en la memoria de rendimiento](docs/decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades)
cada optimización aplicada y cada oportunidad concreta detectada, también en tareas de diagnóstico.

- Arquitectura actual: [ARCHITECTURE.md](ARCHITECTURE.md).
- Requisitos y reglas vigentes: [docs/requirements.md](docs/requirements.md).
- Decisiones: [docs/decisions/](docs/decisions/).
- Trabajo activo: [docs/plans/active/](docs/plans/active/).
- Incorporacion y uso: [README.md](README.md).
- Implementacion real: codigo y pruebas.

Si cambia una decision estable de arquitectura, contratos, stack, seguridad o despliegue, actualiza la documentacion pertinente. Si cambian rutas o comandos importantes, corrige sus referencias.
