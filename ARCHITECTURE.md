# Arquitectura actual de appAllin

appAllin es una aplicacion web local con una interfaz React, una API FastAPI, un worker Python y PostgreSQL. Ficha, Analisis, Preventivos, Proyeccion y la seccion transversal Componentes comparten el mismo despliegue y los mismos datos.

## Flujo de datos

```text
XLSX originales (solo lectura)
  -> copias privadas por lote en data/local
  -> allin_imports: validacion y lectura
  -> PostgreSQL: importaciones y filas de origen
  -> allin_core: reglas deterministas
  -> worker: resultados versionados y publicacion transaccional
  -> API: consultas y operaciones auditadas
  -> React: presentacion e interaccion

Cambio operativo o confirmacion de una importacion
  -> trabajo persistente en PostgreSQL
  -> worker separado
  -> nuevo resultado publicado; el anterior sigue disponible hasta entonces
```

Los XLSM vigentes siguen operando en paralelo. La fotografia de codigo en `legacy/` y la ubicacion indicada por `ALLIN_LEGACY_ROOT` son referencias de solo lectura. La equivalencia se valida por contrato y lote; el alcance de cada comparacion esta en [docs/reference/excel-equivalence.md](docs/reference/excel-equivalence.md).

## Componentes del repositorio

| Ruta | Responsabilidad actual |
| --- | --- |
| `apps/web` | Interfaz React 19 y TypeScript, compilada con Vite. TanStack Query consulta la API; la presentacion no calcula reglas del dominio. |
| `apps/api` | FastAPI: consulta el ultimo resultado publicado, valida operaciones, registra auditoria y solicita trabajos. Sirve la web compilada en el mismo origen local. |
| `apps/worker` | Importa lotes, procesa la cola persistente y publica calculos de Preventivos, Ficha, Analisis y Proyeccion. |
| `packages/allin_core` | Reglas deterministas de estado preventivo, componentes, eventos ERP, fichas, analisis y proyeccion preventiva. |
| `packages/allin_contracts` | Contratos Pydantic compartidos entre servicios. |
| `packages/allin_imports` | Lectura, manifiestos y validacion de fuentes XLSX. |
| `packages/allin_persistence` | Modelos SQLAlchemy y sesiones compartidas por API y worker. |
| `migrations` | Evolucion del esquema mediante Alembic; la cadena actual llega a `0017_vida_historica`. |
| `infra/compose.yaml` | PostgreSQL 17 local, con puerto ligado a `127.0.0.1` y volumen persistente. |

`apps/api/src/allin_api/main.py` registra las rutas de Preventivos, importaciones, Componentes, Ficha, Analisis y Proyeccion. `apps/worker/src/allin_worker/main.py` ofrece `import-batch`, `calculate-preventivos`, `run-next` y `work`. `apps/web/src/App.tsx` contiene la navegacion principal.

La interfaz usa rutas bajo `/app` mediante la History API y el estado compartido en
`apps/web/src/navigation.ts`. Inicio selecciona modulo y cada espacio muestra su navegacion
local. Los filtros se representan en la URL y el regreso recuerda la consulta por vista
durante la sesion. FastAPI sirve el documento de entrada para `/app` y sus descendientes
sin extender esa respuesta a las rutas API ni a archivos inexistentes. Ver
[contrato de navegacion](docs/reference/navigation.md).

## Modulos y estado

- **Preventivos:** panel por padron, detalle y paquete del proximo MP, registro de ejecucion, alertas e importaciones XLSX. Cumplimiento completo, ciclo de engrase y verificacion fisica por componentes siguen pendientes.
- **Componentes:** clasificaciones, sustitutos editables por codigo principal del plan, frecuencia vigente por componente y familia, controles independientes, politicas para Salidas Repetidas y recorridos entre MP. Los cambios se guardan como operaciones auditadas; los que afectan calculos solicitan recalculo.
- **Ficha:** consultas por vehiculo y por componente, y comparacion de componentes criticos sobre snapshots publicados. No cubre aun toda la Ficha XLSM.
- **Analisis:** General, Por componente, Vida historica y Salidas Repetidas. El worker publica hechos, estadisticas exactas por condicion/familia/codigo e intervalos trazables; la API selecciona y pagina. El costo es referencial.
- **Proyeccion:** primer corte preventivo de solo lectura: siguiente MP real por padron, fecha estimada y demanda de componentes en 90 dias. La demanda historica externa y la paridad completa con el XLSM siguen pendientes.

Los contratos y limites de cada area estan en [docs/modules/](docs/modules/) y los endpoints en [docs/reference/api.md](docs/reference/api.md).

## Persistencia y publicacion

El esquema separa lotes y filas importadas, resultados derivados, operaciones editables, trabajos persistentes y eventos de auditoria. Las operaciones de MP, alertas, clasificacion, frecuencia y politicas no reescriben los XLSX. La API conserva el ultimo resultado valido mientras el worker calcula otro; una publicacion fallida no sustituye el lote vigente.

El worker consume trabajos fuera de las peticiones HTTP. Un bloqueo asesor de PostgreSQL serializa el procesamiento local y permite recuperar trabajos interrumpidos. Los resultados calculados conservan lote, version de reglas y fecha de publicacion. Cada cambio de esquema se aplica mediante Alembic.

En el piloto hay un actor local de acceso completo sin login. La API y la web integrada escuchan en `127.0.0.1:8002`, sin CORS permisivo. Esta configuracion solo es apta para uso local; la identidad y el hosting futuros siguen [por decidir](docs/decisions/README.md).

## Desarrollo y pruebas

`scripts/start_app.ps1` inicia PostgreSQL, instala las dependencias bloqueadas, aplica migraciones, compila la web y supervisa API y worker separados. `scripts/stop_app.ps1` detiene la aplicacion y deja PostgreSQL encendido. Los comandos de desarrollo y verificacion estan en [README.md](README.md).

Las pruebas Python estan en `tests/` y las de interfaz en `apps/web/tests/`. Los comparadores de paridad estan en `scripts/check_*_parity.py`. Los smoke tests con datos locales reales son de consulta y sus capturas permanecen fuera de Git.

La topologia alojada, autenticacion OIDC y transferencia de autoridad pertenecen al [plan de migracion](docs/plans/active/migration.md), no a la arquitectura implementada.
