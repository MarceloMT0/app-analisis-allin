# Salidas netas y seguimiento del componente

Fecha: 2026-11-17. Ámbito: copia de análisis 8002/5434, `allin_analisis`.

## Corrección

El generador heredado filtraba filas del Maestro por `Activo en Ficha` antes de
preparar Análisis y reconocer cambios. Omitía salidas importadas de referencias
clasificadas que tenían No en esa fila, aunque otras referencias del mismo
componente sí participaban en el seguimiento.

Análisis ahora conserva todas las salidas netas del corte y flota reconocida.
Mantiene la conciliación y una sola identidad física por salida; clasificación
ausente o ambigua queda vacía y se presenta como «Sin clasificar». Un precio
referencial conocido de cero permanece cero. Los movimientos sin componente no
se agrupan como repeticiones de un componente desconocido compartido.

El adaptador del núcleo separa seguimiento por componente/sistema y evidencia
histórica por código. Una declaración afirmativa de seguimiento incluye las
referencias clasificadas del mismo componente; todas negativas lo excluyen de
Ficha. El historial puede explicar cambios aunque la fila individual diga No
o el código esté fuera de uso. Conserva mínimos, anulaciones y ambigüedades.
Proyección sigue exigiendo código nuevo, en uso y compatible; el flag del Maestro
deja de interpretarse como baja del código.

Ver [DEC-089](../decisions/089-component-tracking-and-output-history.md). No se
modificaron fuentes Excel, estados operativos ni esquema; las publicaciones
anteriores conservan sus resultados.

## Verificación automatizada

- 89 pruebas del núcleo/worker: Análisis, progreso, Ficha, sedes, repeticiones,
  intervalos, líquidos e importación.
- 57 pruebas de API/worker: salidas, preventivos, sedes, piezas, presupuestos de
  consultas, Stock y demanda histórica.
- 19 pruebas de intervalos, líquidos, caché de lectura y rendimiento de ventanas.
- Comprobaciones adicionales de Proyección y administración de componentes.
- 30 pruebas de navegador de Salidas y Ficha con API interceptada.
- Ruff, build de Vite/TypeScript y formato: correctos.
- `alembic check`: sin operaciones nuevas de esquema.

La prueba existente de últimas salidas tenía un presupuesto anterior a Sede:
se ajustó de cinco a seis consultas para incluir la única lectura agrupada de
procedencia. No se modificó el lector ni se introdujeron consultas por fila.

## Comprobación real

Se solicitó un recálculo fijado al lote publicado mediante la cola existente,
con el actor local y disparador de actualización de reglas. Las consultas de
comprobación y navegación son de solo lectura. Evidencias, identificadores y
capturas se guardan exclusivamente en `data/local/all-net-outputs-20261117/`,
ignorado por Git. El resultado se adopta mediante Actualizar datos; una URL
fijada a la publicación anterior conserva la consulta anterior.

El recálculo terminó y se verificó mediante API y navegador real:

- La muestra del kit de aire recuperó diez salidas y su último cambio coincide
  con fecha, OT y código de la última salida. La búsqueda amplia agrega otra
  coincidencia de un componente diferente; el alcance exacto devuelve solo el kit.
- Ficha muestra el componente vigente con su recorrido correcto. El tipo del
  siguiente MP, objetivo, restante y estado preventivo del bus coinciden con la
  publicación anterior.
- Las últimas cinco salidas incluyen la evidencia reciente; el detalle de una
  salida sin clasificar también se abre correctamente.
- La consulta fijada a la publicación anterior sigue devolviendo su resultado
  original. No se sustituyó su producto ni se reinterpretaron sus filas.
- Se conciliaron todas las contribuciones por sede: sin movimientos ausentes,
  duplicaciones ni diferencias en conteos, cantidades o costo conocido dentro de
  la precisión de almacenamiento.
- Navegador real a 1440 y 390 px, sin escrituras ni errores de JavaScript; lista,
  detalle y Ficha correctos, con la tabla contenida sin desbordar la página.

El recálculo completo sin reutilización tardó aproximadamente 43 minutos en esta
copia al incorporar el historial antes omitido y preparar sus lectores. Esta
duración corresponde al worker; las lecturas HTTP siguen usando índices y
resultados preparados con paginación. La publicación previa permaneció disponible
durante toda la preparación. La cola también completó Alertas y solicitó Stock
con la publicación nueva como dependencia.
