# appAllin

Esta es la version independiente de cinco apartados recuperada el 2026-10-06.
Ver [origen, aislamiento y guia para diseno](docs/recovery.md). La app integrada usa
el puerto **8002** y su PostgreSQL el **5434**.

Aplicacion web local para consultar y administrar la flota Allin mientras se migran gradualmente cuatro perfiles XLSM a un sistema unico. Excel sigue operando en paralelo y es la referencia para validar equivalencia.

El corte actual ofrece Preventivos por padron, registro de MP, alertas e importaciones; gestion transversal de Componentes; Ficha por vehiculo y componente; Analisis General, Por componente, Vida historica y Salidas Repetidas; y una primera Proyeccion preventiva de 90 dias. Cumplimiento completo, engrase, verificacion fisica por componentes y demanda historica externa siguen pendientes.

## Requisitos locales

- Windows con PowerShell, Docker Desktop, `uv`, Python 3.12 y Node.js/npm.
- `.env` privado creado a partir de [.env.example](.env.example), con la misma clave local en `POSTGRES_PASSWORD` y `DATABASE_URL`. El puerto de `DATABASE_URL` debe coincidir con `POSTGRES_HOST_PORT`.
- Fuentes XLSX aprobadas en un lote privado bajo `data/local/sources/batches/` para las funciones que requieren datos reales. La carpeta esta excluida de Git.

## Abrir la aplicacion

Desde la raiz del proyecto:

```powershell
.\scripts\start_app.ps1
```

El script inicia PostgreSQL, sincroniza dependencias bloqueadas, aplica migraciones, compila la web y ejecuta API y worker. Abre `http://127.0.0.1:8002`. La documentacion interactiva de la API esta en `http://127.0.0.1:8002/docs`.

Inicio permite elegir modulo; **Cambiar modulo** abre el selector desde cualquier espacio.
El menu lateral muestra solo sus vistas. Las consultas admiten enlaces directos bajo `/app`,
recarga y regreso con filtros. Ver [navegacion](docs/reference/navigation.md).

Para cerrar solo web, API y worker:

```powershell
.\scripts\stop_app.ps1
```

`stop_local.ps1` detiene tambien el PostgreSQL de esta copia y conserva su volumen.
Docker Desktop sigue encendido para las otras aplicaciones. Los detalles de uso estan en [la guia de interfaz](docs/modules/preventivos/interface.md).

## Desarrollo separado

```powershell
.\scripts\start_local.ps1
uv sync --frozen --all-packages
uv run alembic upgrade head
uv run uvicorn allin_api.main:app --host 127.0.0.1 --port 8002 --reload
```

En otra terminal, `uv run allin-worker work` consume las importaciones y recalculos pendientes. Para desarrollar la web, ejecutar `npm ci` y `npm run dev` desde `apps/web`. En este modo Vite sirve en `127.0.0.1:5174`; las rutas de API apuntan a la copia integrada en 8002. La app integrada usa un solo origen en `8002`.

La actualizacion cotidiana de fuentes se hace en **Preventivos > Importar archivos**. Los comandos `uv run allin-worker import-batch <directorio>`, `calculate-preventivos` y `run-next` quedan para desarrollo y diagnostico; no ejecutarlos a la vez que una carga web. Ver [contrato de importacion](docs/modules/preventivos/excel-imports.md).

## Verificacion

Desde la raiz:

```powershell
uv run pytest -q
uv run ruff check .
uv run alembic check
```

`alembic check` requiere PostgreSQL local encendido y la configuracion `.env`. Desde `apps/web`:

```powershell
npm ci
npm run build
npx playwright install chromium
npm test
npm run format:check
```

Las pruebas Playwright usan respuestas simuladas. Los smoke tests de consulta real requieren la app encendida y mantienen capturas privadas fuera de Git.

## Mapa documental

- [Traspaso y orden de lectura](docs/00_HANDOFF.md).
- [Arquitectura implementada](ARCHITECTURE.md) y [requisitos actuales](docs/requirements.md).
- [Decisiones](docs/decisions/) y [plan de migracion activo](docs/plans/active/migration.md).
- [Contratos por modulo](docs/modules/), [API](docs/reference/api.md), [sistema XLSM de referencia](docs/reference/legacy-system.md) y [equivalencia con Excel](docs/reference/excel-equivalence.md).
- [Reglas para agentes](AGENTS.md).

`legacy/` es una fotografia de solo lectura. Los libros, fuentes y bases reales no forman parte de Git.
