# appAllin: instrucciones para agentes

appAllin es una sola aplicacion web que migra gradualmente Ficha, Analisis, Preventivos y Proyeccion del sistema XLSM. Componentes es una seccion operativa transversal. El stack actual usa React/TypeScript/Vite, FastAPI, un worker Python, PostgreSQL y Alembic.

## Antes de trabajar

1. Lee [docs/00_HANDOFF.md](docs/00_HANDOFF.md) y sigue la documentacion versionada.
2. `$modificar-fichas-allin` se reserva para modificar el sistema Excel. Para migrar reglas a la web, inspecciona el codigo y los contratos documentados.
3. Si cambia la presentacion visible, consulta `$allin-excel-ui` solo como referencia de identidad y equivalencia visual. No traslades sus procedimientos XLSM a la web.
4. Trata `legacy/`, `ALLIN_LEGACY_ROOT` y los XLSM como referencias de solo lectura, salvo autorizacion expresa.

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

- Mantener una sola aplicacion modular; no crear productos independientes por perfil.
- Implementar reglas reutilizables en `packages/allin_core`; no duplicarlas en React, SQL, rutas HTTP ni VBA nuevo.
- Separar importaciones, resultados calculados, operaciones editables y auditoria.
- Procesar importaciones y recalculos prolongados en el worker, fuera de HTTP.
- Usar PostgreSQL y una migracion Alembic para cada cambio de esquema.
- Mantener Excel en paralelo hasta demostrar equivalencia; no escribir de regreso en Excel sin una decision y autorizacion explicitas.
- No incorporar fuentes, XLSM, datos privados, respaldos, caches, logs ni secretos a Git.

## Cierre y memoria

Una tarea termina con pruebas pertinentes, verificacion de esquema y build cuando apliquen, y una revision de datos privados y referencias legacy. Antes de cerrar, comprueba si el cambio vuelve incorrecta alguna documentacion y actualiza solo los documentos afectados.

- Arquitectura actual: [ARCHITECTURE.md](ARCHITECTURE.md).
- Requisitos y reglas vigentes: [docs/requirements.md](docs/requirements.md).
- Decisiones: [docs/decisions/](docs/decisions/).
- Trabajo activo: [docs/plans/active/](docs/plans/active/).
- Incorporacion y uso: [README.md](README.md).
- Implementacion real: codigo y pruebas.

Si cambia una decision estable de arquitectura, contratos, stack, seguridad o despliegue, actualiza la documentacion pertinente. Si cambian rutas o comandos importantes, corrige sus referencias.
