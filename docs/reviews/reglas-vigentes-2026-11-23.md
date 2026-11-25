# Revisión de reglas vigentes de Allin

Revisión del 23 de noviembre de 2026 en la copia local 8002/5434, con 309 buses.
Se contrastaron consultas HTTP, configuración operativa y código. Las fechas de
los registros y de las publicaciones se muestran por separado.

## Reglas heredadas y efecto comprobado

| Regla | Hallazgo en la copia local |
| --- | --- |
| Cuotas antiguas de líquidos por familia | Los cinco líquidos tienen control general. Las 80 filas activas por familia coinciden con esos controles y el worker usa el general. El inicializador histórico omite los componentes con un control general guardado. |
| Cupo de Resorte zapata de freno | Sigue activo un cupo de 4 unidades para VW 17230 WEICHAI WP7, con 20.000 km de respaldo cuando falta frecuencia aplicable. La consulta de Repeticiones devuelve 7 casos para ese componente y familia, incluido Cupo excedido. Guardar un control general desde la ficha ampliaría el alcance a las demás familias. |
| Frecuencias de respaldo procedentes del Plan | Hay 172 valores de componente/familia en 40 componentes. Todos coinciden con la frecuencia uniforme inferida del Plan importado vigente. Son una capa distinta de las excepciones por familia retiradas del Catálogo. El worker toma esos valores como respaldo y aplica después las configuraciones operativas por padrón. |
| Filas de Radiador sin respaldo uniforme | Al preparar el plan, 5 de 388 filas activas de Cambio quedan sin frecuencia de respaldo. Las cinco son de Radiador: hay dos familias con valores distintos entre filas y una con una fila válida pero sin respaldo uniforme para el conjunto. La publicación usa los 100.000 km de la configuración general en los 178 padrones de esas tres familias que devuelve la consulta. |
| Excepciones retiradas y ajustes mínimos anteriores | Cero configuraciones con contenido en `family_frequencies`, cero ajustes activos de mínimo por código y cero configuraciones con mínimos de variante. Se encontró un mínimo operativo por componente. El cálculo usa el mínimo vigente del componente/sistema y el Maestro como respaldo [DEC-076](../decisions/076-retire-family-frequency-exceptions.md) y [DEC-090](../decisions/090-component-change-minimum.md). |

El alcance físico del cupo de Resorte se debe confirmar antes de sustituirlo o
extenderlo. Su límite, unidad y familia son parte del criterio que produjo los
casos publicados. Las frecuencias de respaldo varían entre familias en 30 de los
40 componentes. Cambiar esos respaldos por un único valor por componente requiere
verificar la jerarquía vigente y el efecto en Flota, Repeticiones y Proyección.

Después de la revisión, el worker pasó a cargar solo la cuota por familia que
sigue aplicando y conservó los cinco controles generales. Catálogo retiró los
formularios sustituidos por sus editores vigentes. Ver
[registro de rendimiento](../decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades).

La comparación de frecuencias usó `infer_plan_component_frequencies` y
`apply_component_overrides` con el Plan, el Maestro y las clasificaciones
vigentes de la copia. Los cupos, mínimos y excepciones se comprobaron en tablas
operativas con una transacción de solo lectura. El efecto visible se comprobó en
las consultas de Estado de piezas, Repeticiones y configuración de componentes.

## Apartados y lógica vigente

| Apartado | Qué debe mantenerse al cambiarlo |
| --- | --- |
| Inicio | Navegación canónica para las cinco áreas. Los enlaces anteriores se adaptan a las mismas vistas y lectores. [Navegación](../reference/navigation.md#navegación-principal-predeterminada-desde-2026-11-11) |
| Alertas | Bandeja y criterio de severidad con publicación independiente. Consumo usa el mismo promedio y ventana de Flota, con respaldo de flota cuando la muestra familiar es insuficiente. Conserva episodios, acciones e instantáneas de compatibilidad. [Alertas](../modules/alerts.md) |
| Flota | Vehículos, Estado de piezas y comparación de críticos usan la publicación preventiva. Vida histórica de componentes calcula intervalos entre salidas observadas. Consumo de líquidos compara los últimos 15.000 km en galones US y cuenta días sin registro como 0 km. El propio padrón se excluye de sus referencias. [Ficha](../modules/ficha.md) y [Vida histórica](../modules/analysis.md#vida-histórica-de-componentes-en-flota) |
| Mantenimiento | Programación usa la secuencia y el plan efectivos. Trabajos y Campañas registran ejecución operativa con identidad y auditoría. Planes y la ficha del componente editan actividades dentro de familias y MP existentes. Demanda proyecta el siguiente MP y publica el adicional histórico con su respaldo. [Planes y ejecución](../requirements.md#preventivos-autoridad-del-plan) y [Proyección](../modules/proyeccion.md) |
| Catálogo | Componentes, Códigos ERP, Por clasificar, Con observaciones, Historial y Catálogos técnicos comparten clasificación operativa. Pertenencia al plan, frecuencia, uso y compatibilidad son decisiones distintas. Edición actual de frecuencias por componente, variante, código y excepciones técnicas aplicables. [Componentes](../modules/components.md) y [Compatibilidad](../modules/technical-compatibility.md) |
| Datos · Panel y Salidas ERP | Panel mantiene el alcance y el corte de cada indicador. Los movimientos netos concilian anulaciones y conservan código, unidad y sede de la salida. La lectura por componente comparte la publicación de Análisis. [Análisis](../modules/analysis.md) |
| Datos · Repeticiones | Piezas usa días o recorrido respecto de la frecuencia. Varias unidades evalúa el cupo. Líquidos usa mediana por OT y convierte volúmenes reconocidos con un control general, conservando evidencia ERP. [Repeticiones](../modules/analysis.md#salidas-repetidas) |
| Datos · Kilometraje e Importaciones | Kilometraje consulta lecturas ERP. La regla de 0 km pertenece a la evaluación de Consumo. Importaciones confirma fuentes y deja el cálculo al worker, con cobertura y publicación visibles. [Importaciones](../modules/preventivos/excel-imports.md) y [Kilometraje](../reference/navigation.md#kilometraje-en-datos) |
| Datos · Stock y cobertura | Usa la pareja de captura ERP y publicación preventiva. Combina el MP con el adicional histórico y muestra cobertura parcial cuando falta respaldo. La fuente y fecha de captura permanecen visibles. [Stock](../modules/stock.md) |

## Estado comprobado

- Preventivos, Compatibilidad y Alertas informaron `updated`. Stock informó
  `completed` y referencia la publicación preventiva vigente.
- Salidas y Kilometraje cubrían hasta el 17 de noviembre de 2026. Proyección usa
  ese corte. La captura de Stock asociada es del 12 de noviembre de 2026.
- Las 25 consultas principales comprobadas respondieron HTTP 200 con sus
  parámetros requeridos. Se verificó la demanda con la publicación fijada y se
  compararon las frecuencias de Radiador con la ficha vigente.
- Al modificar una regla, actualizar su contrato enlazado y comprobar el lector
  del apartado, la publicación que lo alimenta y el alcance de su respaldo.

La comprobación posterior a la limpieza confirmó 309 filas de estado preventivo,
26 consultas HTTP correctas y 134 pruebas aprobadas. Las revisiones de las
publicaciones y las fuentes que referencia Alertas coinciden con las vigentes.
Stock referencia el cálculo preventivo actual y conserva su fecha de captura.
En los dos casos de control de Aceite motor se conservaron 0 GLN para el padrón
incorporado y 46 GLN para la ventana histórica que tenía días sin registro.
La comprobación identificó el trabajo duplicado de Alertas. La optimización
posterior reutiliza la publicación y conserva los dos disparadores en la cola.
Ver [DEC-068](../decisions/068-performance-publications.md#registro-de-optimizaciones-y-oportunidades).
