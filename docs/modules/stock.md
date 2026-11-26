# Stock y cobertura

## Pantallas y alcance

- `/app/datos/stock`: Cobertura, Existencias y Por revisar.
- `/app/datos/importaciones?tipo=stock`: carga/revisión/confirmación de capturas.
- [DEC-087](../decisions/087-stock-coverage.md) define cantidades, fuentes y alternativas.

Descripción de producto principal, código secundario, superficies y controles
compartidos con Allin. Listas de 50 productos y páginas independientes de 25
necesidades, posiciones, incidencias y alternativas. La fila completa abre el
detalle; Escape, X y clic fuera lo cierran y recuperan foco y página.

Filtros: búsqueda `*`, componente/sistema exactos y un único selector de Sede,
horizonte 30/60/90, estado, condición, demanda y ausencia de salidas netas en los
90 días anteriores al corte. Familia/padrón son locales al desglose. No sumar
unidades de productos distintos. Un remanente solo se refiere al horizonte.

## Datos y cálculo

`allin_core.stock` normaliza posiciones y produce saldo por código/unidad. El
worker resuelve los productos reutilizados de proyección, demanda histórica y
análisis, y las reglas/perfiles congelados de la publicación preventiva. Las
instantáneas antiguas que serializaron el catálogo como dataclass se leen mediante
AST y valores literales; nunca se ejecuta el texto. Publicaciones sin entradas
de selección requieren actualizar demanda, sin sustituirse silenciosamente.

El MP conocido se conserva cuando falta adicional histórico. Se distingue demanda
parcial y faltante mínimo conocido, y nunca se declara cobertura completa con una
estimación adicional desconocida. El redondeo de piezas ocurre una vez por grupo.
Los costos son referenciales conocidos y solo usan una base de precio verificable.
Desde `stock-coverage-v4`, los precios del mismo código y unidad se comparan por
su valor decimal exacto. Grafías como 50 y 50,0 permiten publicar el costo si
todas las necesidades aportan el mismo precio finito. Un precio cero sigue siendo
conocido. La huella nueva separa las coberturas recalculadas de las publicaciones
anteriores.

Se preparan productos por horizonte y alcance Todos/depósito/depósito-sector,
posiciones originales, necesidades e incidencias, y compatibilidad por bus de las
alternativas. Índices por código y caché de evaluación evitan recorridos repetidos.
`stock-coverage-v3-sites` conserva la lectura de la escritura compacta del ERP
(ocho dígitos y letra)
como el mismo identificador con puntos, conservando letra y original: `26040034N`
se consulta como `2604.0034.N`. No rellena ceros ni cambia un reparado por nuevo;
identificadores numéricos y otros formatos se conservan. Las publicaciones previas
permanecen inmutables y solo un nuevo producto aplica esta adaptación.
El worker encola la pareja fija al publicar una captura o un lote de resultados preventivos
y reconcilia la pareja más reciente al arrancar. La firma de cobertura combina la captura y
las huellas publicadas de corte, necesidades, disponibilidad de historia, códigos con salidas
recientes, catálogo, perfiles y reglas compatibles. Una pareja equivalente publica sus
propios metadatos y referencia las filas de cobertura ya materializadas. Una publicación
antigua sin huellas de cobertura se prepara al procesar su pareja. Si el trabajo falla,
la publicación anterior sigue disponible y el reintento queda auditado.

Resultados: `stock-ready`, `stock-product`, `stock-inventory`, `stock-review`,
`stock-position`, `stock-need`, `stock-alternative` en `PublishedQueryData`.
Las necesidades por revisar que son iguales en todos los ámbitos viven en
`stock-review-global`, una vez por horizonte. La consulta de Por revisar las
combina con `stock-review` del ámbito que se pide y conserva el orden y los filtros.
Las publicaciones anteriores mantienen sus filas fijadas por ámbito.
`CalculationInputSnapshot` guarda las fuentes y su alcance; no se cambia esquema.

## Importación independiente

Un Excel de una hoja con columnas exactas:

`Tipo`, `Producto`, `Descripción`, `Unidad`, `Depósito`, `Sector`, `Stock`,
`Equivalente`, `Desc. Equivalente`, `Serie`, `Atributo`.

Fecha y hora reales declaradas con zona Lima o UTC en la interfaz; el contrato
valida zona y desplazamiento. Desde el acuerdo del 2026-11-14, cada nueva carga
manual de Excel se considera completa para todas las sedes, sin selector de alcance.
El contrato usa `all` por defecto cuando se omite el alcance; los alcances parciales
o por depósito explícitos se conservan para compatibilidad y lectura histórica.
La confirmación de fecha y la aceptación de advertencias se mantienen.
La fecha del archivo y la hora de subida no
sustituyen la captura. Errores estructurales bloquean; negativos y ambigüedades
requieren aceptación y siguen fuera de la cobertura utilizable. Se verifican hash
y conteo al revisar y confirmar; la repetición de archivo/fecha/alcance es idempotente.

Una corrección de alcance se conserva como nueva declaración de la captura con
los mismos bytes y fecha real; no reescribe publicaciones ni suma existencias de
capturas distintas. Para igual fecha de captura, la preparación automática elige
la declaración creada más recientemente antes de desempatar por identificador.

`ExcelImportJob` identifica `selected_files=["stock.xlsx"]` y conserva metadatos en
su informe. Los pasos HTTP existentes reciben `stock_metadata` al crear el trabajo.
La confirmación de Stock usa `capture_confirmed`, distinta de la declaración
`complete_sources` de las siete fuentes; un stock parcial puede confirmarse sin
declararlo completo.
El worker almacena `SourceCapture`, `StockSnapshot` y todas las `StockRow`; no
reemplaza `ImportBatch`. Roles y CSRF existentes protegen las escrituras. Resultado
incierto bloquea reenvío automático y ofrece revisar estado/historial.

## HTTP y navegación

`/stock/opciones` admite `calculation_id` opcional; devuelve publicación disponible,
fechas, alcance, estado de preparación y opciones. Sin capturas informa `no_stock`.
Los demás lectores exigen un identificador válido de tipo `stock_coverage`:

- `/stock/resumen`, `/stock/productos`, `/stock/por-revisar`.
- `/stock/detalle` y `/stock/detalle/{necesidades,posiciones,alternativas}`.
- `POST /stock/reintentar?job_id=…` reencola únicamente un trabajo de stock fallido.

Filtros antes de conteos, orden y paginación. UUID inválido: 422; publicación
inexistente/no publicada/de otro tipo: 404. `component_scope` es JSON de dos
cadenas exactas, incluido sistema vacío. Horizonte solo 30/60/90. Sector exige
depósito. Los errores secundarios se reintentan independientemente.

URL: `stockCalculation`, `stockTab`, `horizon`, `query`, `component_scope`,
`site`, `state` repetido, `condition`, `demand`, `no_recent`, `reason`,
`sort`, `offset`, `stockProduct`, `stockUnit`, `stockDetailTab`, `stockFamily`
repetido, `stockPadron` y desplazamientos independientes de los detalles.
`stockReturn` solo admite regreso interno a `/app/datos/stock`. Datos ⓘ añade
fecha/hora de stock, alcance y corte de demanda a las fechas publicadas de fuentes.

Actualizar datos adopta explícitamente la versión disponible, conserva filtros y
reinicia páginas/detalle. Consultas cancelables, publicación en todas las claves,
búsqueda de 250 ms y sin cambio automático por foco.

No incorpora nuevas tarjetas al Panel ni extracción ERP nueva. La prueba real de
contenido usa capturas cargadas conscientemente por el usuario.

## Nombres de depósitos

Referencia aportada por el usuario el 2026-11-12, aplicada solo a presentación:
D011 MANCHAY, D008 BERLIN, D001 COGORNO, D007 CANTA y D009 CAMIONETA. Los filtros
y alcances conservan los códigos ERP como identidad; los códigos desconocidos se
muestran sin inventar nombres. El nombre se comparte entre filtros, detalle,
revisión de captura e información de actualización; la búsqueda admite ambos.


## Sede y demanda global

Desde stock-coverage-v3-sites, el manifiesto congela `warehouse_sites` y `sites`.
Sede selecciona COGORNO/D001, BERLIN/D008, MANCHAY/D011, CANTA/D007 o CAMIONETA/D009.
Los lectores anteriores conservan el conjunto «Sin sede asignada». Las posiciones y alternativas se
preparan para estos conjuntos desde sus originales, con incidencias limitadas al
alcance. Desde el ajuste visual del 2026-11-13 solo se ofrece Sede: las ubicaciones
conocidas se muestran por su nombre (D009 → CAMIONETA), y cada código desconocido
aparece como opción independiente, sin atribuirle otro nombre (D0090 → D0090).
No se ofrecen filtros de Depósito ni Sector en la pantalla. Se conserva la
identidad y procedencia ERP en las capturas, sin modificar resultados publicados.

La URL usa `site` para esta selección única. Los nombres declarados consultan el
alcance de sede congelado; los códigos desconocidos consultan su depósito exacto
mediante el contrato `warehouse` existente. Enlaces antiguos con `warehouse` se
adaptan a la selección visible, y se elimina `sector` para no aplicar restricciones
ocultas. El detalle presenta las posiciones como «Existencias por sede», sin
ocultar ni sumar automáticamente filas originales.

Los lectores admiten `site` único y validan el depósito contra la correspondencia
publicada. Una captura anterior sin esa información no se interpreta con el
registro actual: devuelve 409 si se solicita Sede. Sin el parámetro conserva su
comportamiento. El detalle de necesidades mantiene la demanda global.

La interfaz indica «Stock de … · Demanda de toda la flota». No hay ubicación vigente
por bus ni asignación de demanda a sedes. No se cambian salidas recientes globales,
compatibilidades, alternativas o cantidades previstas. Ver [DEC-088](../decisions/088-historical-movement-sites.md).
