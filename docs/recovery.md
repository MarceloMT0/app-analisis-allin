# Version de analisis independiente

## Origen y alcance

Directorio: `C:\Users\marce\Documents\Allingroup\App analisis allin`.
Recuperado el 2026-10-06 del checkpoint del **2026-10-05, 00:09:00 (America/Lima)**.
El punto original es un arbol Git, no un commit normal:

`55f57a7391ebea2490a8e29afeb173c934bbf656`

Contiene 296 archivos con interfaz, API, worker, paquetes, pruebas, recursos visuales,
documentacion y migraciones hasta `0017_vida_historica`.
Apartados: **Ficha, Analisis, Preventivos, Componentes y Proyeccion**.
Incluye la lectura de Salidas ERP existente en ese corte; Taller, la consulta nueva
por OT y Stock ERP corresponden a la version posterior y no estan en esta copia.

Se creo un repositorio Git propio, sin remoto, con rama `codex/analisis-base`.
La etiqueta `recuperacion-cinco-modulos-20261005` conserva el codigo recuperado
antes de adaptar los servicios para uso simultaneo. No usar esa etiqueta para iniciar
servicios sin configurar sus puertos, pues el corte original usaba 8000.
El commit posterior incorpora el aislamiento y esta guia.

Las adaptaciones no cambian el diseno ni las reglas de negocio. Configuran puertos,
Compose, proxy Vite, comandos de prueba y cierre de servicios propios. La prueba de
salud fija su entorno de prueba para no depender del `.env` local. Las referencias
legacy se copiaron del original solo cuando sus bytes coincidieron con SHA256SUMS;
asi se recuperan los finales de linea normalizados por el checkpoint. Git conserva
esos bytes y usa LF en la web para pasar la verificacion de formato.

## Dos versiones simultaneas

| Servicio | Version actual en Analisis salidas (HTML) | Esta copia |
| --- | --- | --- |
| Web integrada y API | `http://127.0.0.1:8000/app` | `http://127.0.0.1:8002/app` |
| PostgreSQL local | 5433 | 5434 |
| Proyecto Docker Compose | appallin | appallin-analisis |
| Base de datos | Configuracion original | allin_analisis |
| Vite para diseno | Configuracion original | 5174 |
| Pruebas de navegador | Configuracion original | 4183 |

Cada version tiene `.env`, `.venv`, `node_modules`, archivos privados, logs y
marcador del supervisor propios. `stop_app.ps1` solo cierra esta API y worker.
`stop_local.ps1` cierra ademas su contenedor, conservando el volumen. No apaga
Docker Desktop ni repara o reinicia el Docker compartido.

## Datos para trabajar

El codigo se recupero del checkpoint; **la base de datos no es una fotografia
historica de esa fecha**. Se copio el lote publicado actual, sus siete XLSX privados,
las filas importadas y las operaciones compatibles con el esquema 0017. La conexion
al origen uso una transaccion de solo lectura y los conteos se verificaron por tabla.
Se conservaron 309 vehiculos, 170 frecuencias y 78 politicas de salidas repetidas.
Se recalcularon los resultados con el worker y las reglas de esta version.

No se copiaron las colas de trabajos, los resultados calculados de reglas posteriores
ni las tablas nuevas de Taller/Stock/seguimiento. Las correcciones en esta copia
se guardan solo en su base independiente. Los XLSM y las referencias externas siguen
siendo de solo lectura. Los datos y credenciales privados estan excluidos de Git.
La evidencia privada de la copia esta en `data/local/recovery/data-copy-report.json`.

## Abrir y cerrar

Desde este directorio:

```powershell
.\scripts\start_app.ps1
.\scripts\stop_app.ps1
```

El primer comando inicia PostgreSQL, prepara dependencias, migra, compila y abre
`http://127.0.0.1:8002`. Para cerrar tambien su PostgreSQL:

```powershell
.\scripts\stop_local.ps1
```

## Cambiar el diseno con actualizacion inmediata

Mantener encendida esta app con `start_app.ps1`. En otra terminal:

```powershell
Set-Location 'C:\Users\marce\Documents\Allingroup\App analisis allin\apps\web'
npm run dev
```

Abrir **http://127.0.0.1:5174/app**. Los cambios en `apps/web/src` se muestran
automaticamente y las consultas usan la API 8002. Los recursos estan en
`apps/web/public/assets` y `apps/web/src/assets`.
Para ver cambios en la web integrada 8002, recompilar con `npm run build`;
si se cambia la API, reiniciar esta copia con `stop_app.ps1` / `start_app.ps1`.

## Verificar

Desde la raiz:

```powershell
uv run pytest -q
uv run ruff check .
uv run alembic check
```

Desde `apps/web`:

```powershell
npm run build
npm test
npm run format:check
```

Con esta copia encendida, `npm run smoke:local`, `smoke:ficha`, `smoke:analysis`
y `smoke:components` verifican consultas reales. Sus capturas quedan fuera de Git.
