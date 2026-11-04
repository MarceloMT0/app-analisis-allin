# Reorganización de Allin: línea base y recuperación

Fecha: 2026-11-04, America/Lima. Alcance: únicamente etapa 0 del
[plan](../plans/active/app-reorganization.md). Etapa 0 completada;
las etapas 1–8 siguen pendientes.

## Código conservado

- Copia: `C:\Users\marce\Documents\Allingroup\App analisis allin`.
- HEAD inicial: `5b98e809a37286210397ad342a464d0b9cb0614f`.
- Commit consolidado: `4ff7c8ea8b06ca96b9688c7c74e233dd452f1576`.
- Etiqueta anotada: `pre-reorganizacion-app-20261104`, sobre ese commit.
- Rama de partida conservada: `codex/analisis-base`, sobre ese mismo commit.
- Rama nueva activa: `codex/reorganizacion-app`. El cierre documental de la etapa
  se guarda después del commit consolidado, en esta rama.

Se revisaron 326 archivos físicos al expandir los directorios sin seguimiento:
86 modificados y 240 nuevos. Se clasificaron por rutas, contenido, dependencias,
migraciones y documentación; se comprobaron diferencias, secretos y artefactos.
Los hallazgos del escáner eran valores de ejemplo o pruebas; la contraseña real de
la conexión local tampoco aparece en el contenido preparado para el commit.

El commit reúne 314 archivos existentes de código, pruebas y documentación,
más `.gitignore`. Se añadieron mediante una lista explícita de 315 rutas, comparada
con el índice antes del commit; `git diff --cached --check` pasó. No se separaron
artificialmente cambios acumulados que comparten contratos y migraciones.
Guardar esta instantánea no atribuye su implementación a la reorganización.

Los doce WebP responsivos son derivados de PNG ya versionados. Se conservaron en
disco y en la instantánea privada; se excluyeron de Git con sus rutas exactas.
Desde la raíz, un checkout nuevo puede regenerarlos antes de compilar:

```powershell
uv run --no-project --with pillow python scripts/optimize_ficha_image.py
uv run --no-project --with pillow python scripts/optimize_home_images.py
```

La instantánea privada conserva también sus bytes exactos. Los PNG originales y
las referencias `legacy/` permanecen intactos. Dependencias, `dist`, capturas,
trazas, informes privados, fuentes XLSX, credenciales y respaldos no se añadieron.
Todos los 326 archivos originales conservaban sus bytes tras las comprobaciones.

Git no tenía identidad de autor configurada. Se usó `Codex <codex@local>` mediante
opciones de cada commit/etiqueta, sin cambiar configuración global ni del repositorio.
No hay remotos configurados y no se publicó código.

## Comprobaciones de línea base

| Comando | Resultado |
| --- | --- |
| `uv sync --frozen --all-packages` | Correcto; 52 paquetes comprobados. |
| `uv run pytest -q` | 413 aprobadas, 338,46 s. |
| `uv run ruff check .` | Correcto. |
| `uv run alembic current` / `heads` | `0039_alert_query_indexes`, única cabeza. |
| `uv run alembic check` | Sin operaciones nuevas ni diferencias de esquema. |
| `npm ci` desde `apps/web` | Correcto; advertencias indicadas abajo. |
| `npm run build` | TypeScript y Vite correctos. |
| `npm test` | Primer intento: 88 aprobadas, 1 timeout de carga con 16 procesos. |
| Prueba fallida aislada con `--workers=1` | 1 aprobada; sin modificar código ni timeout. |
| `npm test -- --workers=2` | 89 aprobadas, 1,3 min. |
| `npm run format:check` | Correcto. |
| Análisis sintáctico de `scripts/**/*.ps1` | Sin errores; no se ejecutaron instaladores. |
| `git fsck --full` | Sin corrupción; árboles sin referencia conservados, sin depuración. |

El fallo inicial fue `components.spec.ts:1284`, «a minimum quantity conflict
retains the draft and never retries the write»: `page.goto` agotó 30 s, con
`net::ERR_ABORTED`. Se guardaron traza y contexto antes de repetir. Se registra como
fallo intermitente observado en la línea base; su causa no quedó demostrada.
Las pruebas web también registran consultas de estado no simuladas hacia la API
8002 detenida (`ECONNREFUSED`), sin impedir las 89 aprobaciones posteriores.

`npm ci` y `npm audit --json` informaron dos dependencias con severidad alta:
`vite` (directa, versión instalada 7.3.6) y `source-map-js` (transitiva).
No se ejecutó `npm audit fix` ni se cambiaron dependencias en esta etapa.
También se informó un script de instalación de `esbuild` aún no cubierto por
`allowScripts`; build y pruebas sí terminaron correctamente.

No se ejecutaron smoke tests con datos reales, importaciones, adaptaciones ni
recálculos. La API/worker estaban detenidos al empezar. Se inició únicamente el
contenedor PostgreSQL existente de esta copia para comprobar esquema y respaldo.

## PostgreSQL y fuentes

- Destino operativo comprobado: `127.0.0.1:5434/allin_analisis`.
- Contenedor: `appallin-analisis-postgres-1`, Compose `appallin-analisis`.
- Servidor: PostgreSQL 17.11; tamaño inicial: 11.816.531.635 bytes.
- Revisión: `0039_alert_query_indexes`; no se aplicaron migraciones.
- Lote publicado vigente: `import-9fc8ec92-63d3-4ad6-8a4a-0e8ca3ca29e3`,
  ID `d98a0971-c7a4-4d63-8c01-455d0d0afc51`, publicado el 2026-10-29.
- Publicaciones vigentes al corte:
  - Preventivos: `4ce757d1-9d94-4de5-8722-bc2ebd1dc3c3`.
  - Compatibilidad: `a2b9472c-a72a-4ab4-b595-d0314ea9d248`.
  - Alertas: `7674d992-a592-45d1-9d9e-d39787e588db`.
- Se conservaron tres lotes de fuentes y sus manifiestos. Las rutas y huellas de
  cada archivo se registran únicamente en la evidencia privada.
- La cola contenía 56 trabajos completados y dos fallidos históricos; no había
  trabajos activos al iniciar la instantánea. No se reintentaron ni modificaron.

## Evidencia privada y recuperación

Directorio privado absoluto:

`C:\Users\marce\Documents\Allingroup\App analisis allin\data\local\reorganization-stage0-20261104`

Está ignorado por Git y su ACL permite acceso al usuario actual, SYSTEM y
Administradores. El respaldo es local; no se configura copia externa ni sincronización.

- `initial-status.txt`, `initial-head.txt`, parches y `reviewed-inventory.json`:
  inventario y SHA-256 de cada archivo al comienzo.
- `initial-worktree-private.zip`: bytes originales de los 326 archivos, incluidos
  los WebP excluidos. No es una copia completa del repositorio.
- `postgresql/database.dump`: volcado PostgreSQL en formato custom, sin propietario
  ni ACL. Usa una instantánea compartida `REPEATABLE READ READ ONLY` y el bloqueo
  del worker, sin escrituras operativas.
- `postgresql/sources/`, `sources-manifest.json`: copia de las fuentes de esta
  carpeta, manifiestos de los lotes verificados y SHA-256 comprobados antes/después.
- `postgresql/private-config/.env`: configuración privada necesaria para recuperar
  esta copia; nunca añadirla a Git ni mostrar sus credenciales.
- `postgresql/files-manifest.json`: tamaños y SHA-256 del respaldo y archivos asociados.
- `postgresql/tables-source.json`, `tables-restored.json`: conteos y SHA-256 del
  `COPY BINARY` de cada tabla, ordenado por clave primaria; sin clave, por texto de
  fila con colación C. Se fija la misma representación de fechas y números.
- `postgresql/sequences-source.json`, `sequences-restored.json`: valor y estado de
  todas las secuencias.
- Logs de comandos y trazas web: línea base íntegra, incluidos fallos y advertencias.
- `backup_verify.py`: herramienta privada usada para respaldar y verificar;
  restringe host, puerto, base y nombre del destino aislado, y rechaza destinos existentes.
- `preexisting-failed-jobs.json`: detalles de los dos trabajos fallidos anteriores,
  sin copiarlos a documentación pública ni reintentarlos.
- `code.bundle`: historial y referencias Git para recuperar el código por separado;
  validado con `git bundle verify`, sin configurar un remoto.
- `final-record.json`, `evidence-manifest.json`: referencias finales y huellas de
  la evidencia privada, incluido el paquete Git.

Volcado: 1.764.103.490 bytes. SHA-256:

`4809e3ad42eb6d3045adfb3863f1772ecc0c3374bf680caceb77f2fe669a3390`

El inventario de origen contiene 66 tablas y 20.808.751 filas, con 10 secuencias.
Se copiaron y verificaron 24 archivos de fuentes/manifiestos, 98.461.503 bytes.
La restauración usó exclusivamente `allin_analisis_stage0_verify_20261104` en el
mismo servidor 5434. No tuvo API ni worker conectados; sus rutas de fuentes se
conservaron como en el volcado y no se ejecutó ninguna carga con ellas.

`pg_restore --exit-on-error --single-transaction --no-owner --no-acl` terminó sin
errores. Coincidieron los conteos y SHA-256 de las 66 tablas y los valores/estados
de las 10 secuencias. No hubo índices inválidos. `alembic check` sobre la restauración
también terminó sin diferencias. La evidencia está en `restore-verification.json`,
`restored-schema-check.json` y `alembic-restored.log`, dentro de `postgresql/`.

Se eliminó solo la base temporal después de comprobar su nombre y OID y la ausencia
de clientes. La primera protección de limpieza detectó un autovacuum propio de esa
base, no un cliente de la app; se distinguieron ambos tipos antes de eliminarla.
`restore-cleanup.json` acredita la limpieza. No se usó restauración ni borrado sobre
`allin_analisis`.

La comprobación final del origen conservó los conteos de las 66 tablas, las huellas
de las 39 tablas operativas/configuración/colas, todas las secuencias y el esquema.
Quedó registrada en `database-final-check.json`. PostgreSQL se detuvo nuevamente,
como estaba al comenzar; API/worker permanecieron detenidos.

El seguimiento del plan, handoff y guía de recuperación enlazan esta referencia.
Se corrigió únicamente la mención desactualizada a 0028 de la tabla de arquitectura:
la revisión comprobada es 0039, sin cambiar decisiones ni aplicar esquema.

## Uso del punto de recuperación

Para consultar el código anterior, usar la etiqueta sin descartar trabajo posterior.
`code.bundle` permite recuperar las referencias en un repositorio vacío mediante
una ruta local, sin publicar ni configurar un servidor remoto. Regenerar los WebP
desde los PNG o recuperar sus bytes de la instantánea privada antes del build.

Para repetir la prueba de datos en esta copia, iniciar únicamente su PostgreSQL y
usar `backup_verify.py restore`, luego `schema` y `cleanup`, desde la raíz mediante
`uv run python data/local/reorganization-stage0-20261104/backup_verify.py <acción>`.
La herramienta rechaza un destino existente. El volcado conserva las rutas de
fuentes originales: una recuperación en otra carpeta necesita reubicarlas mediante
el procedimiento de recuperación del proyecto, sin ejecutar un worker sobre rutas
operativas durante una prueba.

Una vuelta de código o distribución visual no restaura automáticamente este respaldo.
Antes de recuperar datos hay que considerar las operaciones posteriores al corte.
Quedan registrados como pendientes previos las dos vulnerabilidades npm, el timeout
web intermitente y los dos trabajos históricos fallidos. No se cambió ninguna pantalla,
navegación, regla, publicación ni dato operativo. La etapa 1 no se inició.
