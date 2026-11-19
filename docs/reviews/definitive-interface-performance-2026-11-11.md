# Interfaz definitiva y rendimiento — 2026-11-11

## Entrega

La navegación reorganizada es la única presentación. Se retiran el inicio y selector
de módulos clásicos, las composiciones antiguas de Ficha y Análisis, el listado de
Proyección separado y las pantallas reemplazadas de trabajos, planes, histórico y
líquidos. Se conserva su contenido reutilizable: formularios, alertas contextuales,
tasas por unidad, evidencia, comandos y lectores.

Las URL anteriores se adaptan, también cuando contienen `layout=classic` o claves
antiguas de selección de Catálogo en una lista canónica. Se preservan los filtros
con equivalencia, la identidad y las páginas. Un resumen antiguo cuyo alcance no
cabe en Panel abre Movimientos con ese alcance, según [DEC-083](../decisions/083-definitive-interface-and-read-efficiency.md).

La distribución guardada de las tarjetas y la preferencia de plegado lateral se
conservan. No se añaden dependencias, migraciones, escrituras operativas, commits,
etiquetas, ramas ni remotos. Trabajo limitado a esta copia 8002/5434,
`allin_analisis`, Compose `appallin-analisis`; oficina y `legacy/` sin cambios.

## Investigación y cambios aplicados

Se midieron trece lectores antes de optimizar. El cuello de botella destacado era
Programación: la lista recuperaba objetos ORM completos y documentos JSON de
Proyección de los que solo usaba fecha e incidencias. Se perfiló la función y sus
consultas, sin asumir que hiciera falta un índice nuevo.

1. La consulta selecciona únicamente las columnas del resumen del bus; usa
   `load_only(..., raiseload=True)` para impedir cargas diferidas por fila.
2. El conteo no arrastra todas las columnas a su subconsulta. PostgreSQL extrae
   directamente corte, fecha estimada e incidencias del JSON publicado. No se
   descarga/deserializa el resumen completo ni los paquetes de mantenimiento.
3. Un solo observador de aplicación sondea publicaciones; los consumidores
   comparten datos sin temporizadores adicionales. Las operaciones siguen
   invalidando lo pertinente y la publicación fijada requiere actualización explícita.
4. La carga diferida se separa por pantalla de Flota y Datos. Se elimina código
   muerto de las presentaciones reemplazadas y CSS exclusivo del inicio antiguo.
5. Programación resuelve primero la publicación y usa una clave de consulta estable;
   no solicita otra variante sin fijar ni una consulta separada para el contador.
   En el build servido se comprobó una sola solicitud del panel al entrar.
6. Los controles de filtros permanecen montados durante la consulta. Las filas
   anteriores de esa publicación quedan inertes; un cambio de publicación no las
   reutiliza. Se mantiene selección múltiple, teclado y paginación. Un fallo inicial
   de publicación permite reintentar y no deja una carga indefinida.

Se siguieron las referencias primarias de
[carga de columnas de SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/queryguide/columns.html),
[carga diferida de React](https://react.dev/reference/react/lazy),
[medición antes de memorizar](https://react.dev/reference/react/useMemo) y
[refetch por foco de TanStack Query](https://tanstack.com/query/latest/docs/framework/react/guides/window-focus-refetching).
Se conservaron los resultados preparados y las cachés versionadas existentes; no
se cambiaron reglas del worker ni se añadieron memorias globales para datos editables.

## Mediciones

Mismo equipo, lote y publicación; localhost; dos calentamientos y siete muestras
por lector; GET únicamente. Tiempos HTTP completos, mediana. La muestra no permite
afirmar percentiles de producción ni predecir otro equipo.

| Medida | Antes | Después |
| --- | ---: | ---: |
| Panel preventivo, 25 buses | 1.306,514 ms | 76,193 ms |
| Rango de esas siete muestras | 1.255,542–1.474,975 ms | 66,714–95,353 ms |
| Respuesta descomprimida / gzip | 7.472 / 1.384 bytes | 7.472 / 1.384 bytes |
| JavaScript total de los artefactos del build | 922.050 bytes | 826.416 bytes |
| JavaScript de entrada, sin comprimir | 350.586 bytes | 333.570 bytes |
| CSS de entrada, sin comprimir | 137.825 bytes | 133.725 bytes |

Reducción del tiempo de esta lista: **94,2 %**, aproximadamente 17 veces más rápida.
Reducción de JavaScript total: **10,4 %**. Son métricas diferentes: la reducción de
un módulo individual no se presenta como reducción de todo el tráfico, porque ahora
hay más fragmentos que se cargan por demanda. Los demás lectores tienen variaciones
entre muestras; no se atribuye una mejora global de latencia a cambios que no recibieron.

Se comparó además la implementación anterior conservada en respaldo privado con
la actual, sobre una transacción real de solo lectura: primera y segunda página,
prioridad por atender y horizontes 30/60/90. Las **seis respuestas completas coinciden**.

## Verificación

- Línea base pertinente: 33 pruebas API existentes correctas antes de añadir la
  regresión de carga de columnas. La suite final seleccionada tiene **67 pruebas correctas**.
- **210 pruebas de navegador correctas**, con datos interceptados y pruebas de
  gestos, teclado, borradores, escrituras inciertas, conflictos, retornos y publicación fija.
  Tras el último ajuste del adaptador de Catálogo se repiten sus 73 pruebas y las
  de interfaz definitiva: todas correctas.
- Las pruebas de presentaciones retiradas se migran a sus recorridos canónicos;
  las de los nuevos planes y campañas cubren sus sustitutos. Se añaden casos para
  enlaces anteriores, selección canónica, contador, sondeo compartido y arranque fallido.
- La regresión SQL confirma SELECT únicamente, ausencia de fichas/paquetes completos
  y el mismo número de consultas con una fila y con 25: sin cargas por bus.
- Build, formato, Ruff y `alembic check` correctos; no hay operaciones de migración nuevas.
- Navegación real en **22 rutas**, con métodos distintos de GET/HEAD bloqueados:
  ningún intento de escritura ni error JavaScript. **64 combinaciones** de ancho y
  barra lateral, sin desbordamiento de página. Principales vistas a 1440, 1024,
  390 y 320 px; resto de destinos a 1440 px. Un título principal por ruta.
- Inspección visual de Programación en escritorio y Panel a 320 px. Capturas,
  perfiles, comparaciones, logs y métricas permanecen privados en
  `data/local/definitive-ui-performance`, ignorado por Git.

Comandos principales:

```powershell
uv run pytest -q tests/api/test_preventivos.py tests/api/test_performance_queries.py tests/api/test_analysis_dashboard.py tests/api/test_analysis_outputs.py tests/api/test_repeated_outputs_view.py tests/api/test_fleet_parts.py tests/api/test_liquid_consumption_api.py tests/api/test_historical_life_api.py
uv run ruff check .
uv run alembic check
# En apps/web:
npm test -- --workers=6
npm run build
npm run format:check
```

El benchmark admite ahora `--read-only` y selección `--only` para repetir mediciones
sin simulaciones POST. No se prueba rendimiento de escrituras sobre la base operativa.

## Límites y seguimiento

La [segunda pasada](performance-second-pass-2026-11-11.md) completa la revisión de
Compatibilidad y elimina lecturas iniciales duplicadas en tres pantallas.

La lectura de Compatibilidad sigue siendo una de las más lentas de la muestra
(aproximadamente 240 ms); se mantiene su caché por revisión. No se justifica cambiar
sus reglas o añadir índices sin otra medición específica. El tiempo del worker y de
las importaciones largas no se ha medido ni se extrapola desde estos resultados HTTP.
La aceptación visual del usuario y pruebas de uso con personas nuevas siguen siendo
distintas de las comprobaciones técnicas realizadas.

Accesos: [Inicio](http://127.0.0.1:8002/app),
[Panel](http://127.0.0.1:8002/app/datos/panel),
[Programación](http://127.0.0.1:8002/app/mantenimiento/programacion).
