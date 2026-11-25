# Traspaso a appAllin

Entrega de oficina 1.2.0 (2026-11-11): el usuario eligió llevar la BD actual de este
equipo y actualizar después únicamente KM/salidas. Ver [procedimiento](deployment/ACTUALIZAR-1.2.0.md).
Se restaura en una BD nueva, conservando las cuentas/configuración de oficina.
El usuario aclaró el 2026-11-12 que la instalación anterior se conserva solo durante
la comprobación: después se retiran su BD, versiones y restos exclusivos. Ver
[sustitución completa](deployment/SUSTITUCION-COMPLETA-1.2.0.md). No readaptar
frecuencias en esa copia ni reintroducir `family_frequencies`.

Despliegue de oficina: leer [manual Windows](deployment/LEEME-OFICINA.md) y
[DEC-072](decisions/072-oficina-windows.md). Los paquetes se entregan como candidatos
hasta verificar servicios, LAN y fuentes reales en oficina. Las migraciones 0031–0033
son aditivas; no presuponer que la BD de desarrollo ya fue migrada.

Entrega Windows 1.1.0: ver [actualización](deployment/ACTUALIZAR-1.1.0.md).
El candidato incluye 0034–0036 y adaptación operativa con equivalencia antes de
guardar; no restaura la BD inicial al actualizar. La aceptación en oficina sigue
requiriendo comprobar servicios, publicación y acceso LAN reales.

Corrección 1.1.1: ver [actualización compatible](deployment/ACTUALIZAR-1.1.1.md).
El retorno de oficina confirma 1.0.0 operativa en HTTP y 1.1.0 no aplicada. La nueva
entrega respeta la excepción HTTP explícita existente, corrige porcentajes en Alembic
y concede RX de programa a LocalService. No modificar configuración/servicios de
oficina desde este equipo ni interpretar pruebas locales como actualización aplicada.

Este directorio es la copia independiente recuperada con cinco apartados, anterior
a Taller y Stock ERP. Leer tambien [recovery.md](recovery.md) antes de operar servicios:
API/web 8002, Vite 5174, PostgreSQL 5434 y Compose `appallin-analisis`.
Los datos de trabajo son una copia actual independiente; el codigo es historico.

Para pruebas de oficina, copias de benchmarks y entregas, seguir la
[política de retención local](retencion-local.md).

appAllin migra gradualmente Ficha, Analisis, Preventivos y Proyeccion a una sola aplicacion web. Componentes es una seccion transversal de esa misma aplicacion. El sistema XLSM vigente sigue operando en paralelo y es la referencia de equivalencia por contrato.

## Punto de partida

La [revisión de reglas vigentes del 23 de noviembre](reviews/reglas-vigentes-2026-11-23.md)
registra las capas heredadas comprobadas, la lógica de cada apartado y el estado de las
publicaciones locales.

Activo en Ficha y Cantidad mínima aprovechan recálculo parcial. El primero reutiliza
fichas base y actualiza el seguimiento publicado. El segundo reconoce nuevamente
los cambios de órdenes afectadas, con salidas netas y repeticiones reutilizables.
La publicación sigue atómica y el modo completo sirve de contraste. Ver
[DEC-068](decisions/068-performance-publications.md#decisión).
Demanda histórica reutiliza su publicación cuando cambian solo avisos de la
proyección. Para calcular una demanda nueva prepara por bus el kilometraje y los
días observados de las dos ventanas históricas y los comparte entre componentes.
Vida histórica reutiliza los intervalos y resúmenes si sus entradas coinciden.
La preparación de sedes aprovecha la evidencia anterior cuando Análisis conserva
el mismo origen de movimientos.

La optimización del worker usa firmas de fase v2 y carga las lecturas de KM en una consulta
ordenada cuando las necesita. Sede asocia movimientos durante la inserción y referencia
evidencia anterior cuando conserva los mismos orígenes. Una revisión de Excel guarda filas
tipadas en su carpeta privada y confirma esas filas después de verificar las huellas. Stock
publica una asociación ligera para coberturas equivalentes. La primera ejecución con firmas v2
prepara los artefactos de referencia. Para contrastar, usar
`uv run allin-worker calculate-preventivos --full`. Ver [DEC-068](decisions/068-performance-publications.md).

Plan preventivo en la ficha edita alcance de familia y MP sobre las filas importadas,
con actividades existentes o nuevas. Frecuencias admite excepciones técnicas de la
general para los códigos que la heredan. Ver [DEC-091](decisions/091-component-plan-and-general-frequency.md).

Control de salidas ofrece un mínimo editable por componente/sistema exactos. Si el
Maestro tiene varios mínimos positivos se toma el mayor. La comparación usa la
unidad ERP de cada salida. Los ajustes antiguos por código y variante quedan como
historial y el recálculo aplica el nuevo criterio. Ver [DEC-090](decisions/090-component-change-minimum.md).

Añadido «Controlar en Ficha» en Catálogo → Componentes → detalle → Configuración
el 2026-11-17. Guarda Sí/No automáticamente por componente/sistema, permite volver
al valor importado y conserva En uso/Fuera de uso por código. El recálculo usa la
configuración congelada para la hoja de seguimiento; conserva ámbitos base de
líquidos, usos y demanda. Solo administradores guardan, con versión y auditoría.
Migración local 0041 aplicada: columna nullable `ficha_tracking` en el workspace.
Las selecciones reales y publicaciones existentes no se cambiaron para probarlo.
Ver [DEC-089](decisions/089-component-tracking-and-output-history.md),
[plan](plans/active/component-tracking-control.md) e
[informe](reviews/component-tracking-control-2026-11-17.md).
Presentación simplificada según el mockup aprobado: cabecera compacta, interruptor
naranja y una explicación; origen, restauración y ayuda dentro de Opciones avanzadas.
Conserva contrato, permisos y guardado. Los errores y el recálculo pendiente siguen visibles.

Separado el seguimiento del componente de uso actual del código el 2026-11-17:
`Activo en Ficha` se resuelve por componente/sistema exactos; `En uso/Fuera de uso`
se conserva por código. Salidas incluye todas las salidas netas del alcance publicado,
incluso sin clasificar. El reconocimiento de cambios usa todos los códigos
clasificados del componente, manteniendo mínimos, anulaciones y ambigüedades.
No se reescriben fuentes ni estados de uso. Proyección mantiene código nuevo,
en uso y compatible, sin interpretar el flag de seguimiento como baja del código.
Las firmas de reglas invalidan los productos anteriores para el recálculo; las
publicaciones fijadas conservan su resultado hasta Actualizar datos.
Ver [DEC-089](decisions/089-component-tracking-and-output-history.md),
[requisitos](requirements.md#seguimiento-del-componente-y-uso-del-código) e
[informe](reviews/all-net-outputs-tracking-2026-11-17.md). Evidencias privadas y
comprobación del lote real en `data/local/all-net-outputs-20261117/`.
Recálculo real publicado y comprobado: la muestra recupera diez salidas del kit,
su último cambio y las cinco salidas recientes, sin cambiar el siguiente MP.
Los totales por sede reconcilian con Análisis global. La consulta anterior fijada
conserva sus resultados. Navegador real verificado a 1440 y 390 px sin escrituras.

Corregido el guardado de Palabras clave el 2026-11-17: el editor omitía el texto
escrito si no se pulsaba Añadir antes de Guardar. Ahora incluye ese texto, conserva
la lista al fallar, valida duplicados y límite, y mantiene separados componente y
variante. Ver el contrato de [Componentes](modules/components.md). Los guardados
anteriores que llegaron vacíos no contienen el texto omitido para recuperarlo.

Kilómetros sin decimales en la interfaz desde el 2026-11-17: formato compartido
en Flota, Programación, Kilometraje, detalles, Catálogo, alertas y Panel. Conserva
la precisión original de datos y cálculos, y la lectura automática al registrar
trabajos. Cantidades de productos, tasas de líquidos y costos conservan decimales.

Sede histórica incorporada el 2026-11-13: columna opcional de Salidas, atribución
posterior a anulaciones, filtros de análisis y observaciones completas, y Stock
por sede frente a demanda global. No asigna sede vigente a buses ni modifica MP.
Migración local 0040 aplicada. Las publicaciones anteriores mantienen consulta
global y requieren actualización explícita para Sede. Ver [DEC-088](decisions/088-historical-movement-sites.md),
[plan](plans/active/historical-movement-sites.md) e [informe](reviews/historical-movement-sites-2026-11-13.md).
La primera actualización real de Salidas con Sede y Kilometraje se verificó el
2026-11-14, con datos hasta el 13 de noviembre. Se corrigieron la conservación
de los lectores de Sede y un recorrido cuadrático del control de revisiones.
Ver [actualización y comprobaciones](reviews/source-update-sites-2026-11-14.md).


Stock y cobertura implementado el 2026-11-12 en `/app/datos/stock`, con captura
manual independiente en Importaciones (`?tipo=stock`). Ver [contrato](modules/stock.md),
[DEC-087](decisions/087-stock-coverage.md) y [entrega](reviews/stock-coverage-2026-11-12.md).
MP más adicional histórico, saldo por código/unidad y alternativas nuevas/reparadas
sin asignación. La primera captura real se importó por petición explícita del
usuario el 2026-11-13 mediante el flujo auditado de Importaciones; su cobertura
quedó publicada inicialmente con alcance parcial. El 2026-11-14 el usuario confirmó
que ese reporte y las futuras cargas incluyen todas las sedes: se guardó una nueva
declaración completa del mismo archivo/fecha y se recalculó la cobertura. La interfaz
asume todas las sedes y el contrato usa ese alcance por defecto. Las capturas y
publicaciones anteriores conservan su declaración histórica. Ver
[regla y comprobaciones](reviews/stock-complete-default-2026-11-14.md).
Por indicación expresa del usuario, la fecha registrada procede de
la creación del archivo, no de una marca interna del ERP. Evidencia y detalles
privados en `data/local/stock-import-20261113/` y `data/local/stock-complete-20261114/`.
No volver a cargar el archivo para resolver consultas: la corrección de alcance
ya está aplicada. Las posiciones negativas, ambiguas o no convertibles siguen por revisar.
El reporte ERP diario se reconoce sin editarlo: v2 adapta códigos compactos
conservando sufijo y original. Los cinco depósitos identificados por el usuario
se muestran en Stock por su nombre en un único selector de Sede; los demás
conservan su código como opción independiente. Depósito y Sector se retiraron de
esa pantalla; los originales y los contratos HTTP se conservan.

El Panel ofrece tres vistas predeterminadas seleccionables: Flota y componentes,
Mantenimiento y Repuestos. Mi distribución conserva el diseño local; adaptar una
plantilla requiere Guardar para sustituirlo. Selección en URL, filtros/publicación
conservados y borrador protegido. Ver [entrega](reviews/analysis-sector-views-2026-11-12.md).

El Panel admite cuatro tipos de contenedor e intercambio de contenido desde la
cabecera, conservando geometría y filtros compatibles. Cambiar tipo es explícito;
Guardar/Cancelar también protegen los filtros del borrador. Mantiene distribución
v1 y catálogo existentes. Ver [DEC-086](decisions/086-analysis-container-types.md)
y [pruebas y entrega](reviews/analysis-containers-2026-11-12.md).
El selector sigue la primera propuesta visual: categorías laterales, contenidos
compactos, contexto compartido y resumen al pie; en móvil, categoría desplegable.

La ampliación conserva la clasificación plegable por categoría/tipo y el diseño
local. Ver [catálogo, límites y matriz](reviews/dashboard-complete-catalog-2026-11-11.md).
No confundir checklist con verificación física ni salidas ERP con cambios reconocidos.


El Panel de análisis ofrece 390 opciones en 16 categorías (355 con lectores y
35 identificadas como dependientes de productos aún no migrados), con contexto global
de familia/padrón y filtros locales por tarjeta. Cada tarjeta distingue período,
corte o horizonte. Conserva las distribuciones existentes; ver
[DEC-084](decisions/084-dashboard-catalog-and-filter-scopes.md) y
[entrega y alcance](reviews/analysis-dashboard-expansion-2026-11-11.md).

Demanda histórica y sus 24 tarjetas implementadas el 2026-11-12: producto del
worker fijado a publicación, respaldo familiar de 12/24 meses, exposición diaria
coincidente, descuento del MP por bus y selección de productos nuevos compatibles.
No sumar demanda histórica total y preventiva: solo se añade el exceso histórico.
Ver [DEC-085](decisions/085-historical-additional-demand.md),
[contrato](modules/proyeccion.md#demanda-histórica-adicional) e
[informe](reviews/historical-demand-2026-11-12.md). Las publicaciones anteriores
requieren actualización explícita para consultar este producto nuevo.

Segunda pasada de rendimiento completada: Panel, Histórico y Líquidos reutilizan
la lectura inicial al fijar publicación; Compatibilidad carga solo las declaraciones
de su ámbito, conservando herencias y conflictos. Ver
[mediciones y comprobaciones](reviews/performance-second-pass-2026-11-11.md).

La interfaz reorganizada es ahora definitiva para toda la app: no existe modo
clásico ni selector de módulos. Los enlaces anteriores se adaptan conservando su
alcance. Programación evita cargar JSON completos para su lista; las vistas pesadas
se cargan por ruta y comparten un único sondeo de publicaciones. Leer
[DEC-083](decisions/083-definitive-interface-and-read-efficiency.md) y el
[informe de rendimiento y verificación](reviews/definitive-interface-performance-2026-11-11.md).

Datos abre ahora `/app/datos/panel`: seis tarjetas iniciales, publicación fija, filtros comunes
y distribución guardada en este navegador. Resumen y demás URL anteriores se adaptan
a las nuevas pantallas; sus lectores permanecen disponibles.
Leer [contrato](modules/analysis.md#panel-de-análisis-personalizable),
[DEC-082](decisions/082-local-analysis-dashboard.md) y
[entrega y comprobaciones](reviews/analysis-dashboard-2026-11-11.md).

Reorganización propuesta de la web: [plan gradual](plans/active/app-reorganization.md).
Su etapa 0 está completada: código etiquetado, respaldo restaurado y verificado,
y rama `codex/reorganizacion-app`. Ver el
[informe de recuperación](reviews/reorganization-stage0-2026-11-04.md).
La etapa 1 tiene [inventario, matriz y recorridos](plans/active/app-reorganization-stage1.md)
y [prototipo conectado](plans/active/app-reorganization-stage1.html), comprobados
técnicamente. El usuario autorizó continuar con la implementación y conservar el estilo
acordado; esto no acredita pruebas de uso con usuarios nuevos.
La navegación nueva es predeterminada en Inicio desde el 2026-11-11, con Flota,
Mantenimiento, Catálogo, Datos y Alertas. Se retiran los dos botones temporales de
cambio de distribución. Los enlaces clásicos se adaptan a la presentación definitiva;
`layout=classic` se ignora. No se eliminan lectores ni operaciones. Acceso
principal de Catálogo: `/app/catalogo/componentes`.
Ver [entrega de navegación y Componentes](reviews/reorganization-stage2-2026-11-04.md).
Se adelantó, por autorización del usuario, el primer recorrido de etapa 5: Estado de
piezas, con código/componente, estados publicados por bus, evidencia y retorno.
Ver [entrega](reviews/fleet-parts-2026-11-04.md) y
[DEC-079](decisions/079-fleet-parts-published-view.md). La etapa 5 sigue abierta;
El cierre técnico de los pendientes revisados el 2026-11-11 se registra en
[comprobaciones de cierre](reviews/reorganization-closure-2026-11-11.md): borradores
MP protegidos, detalle de Programación recuperable, enlace/regreso al bus, cobertura
de Alertas fijada a sus fuentes y Catálogos técnicos compartidos. Las verificaciones
de uso con personas nuevas y la retirada definitiva de interfaces clásicas no se
acreditan como terminadas.
No cambia el plan de migración XLSM.

El Inicio de la navegación nueva adopta el mockup aprobado del 2026-11-11:
tarjetas horizontales de Flota/Catálogo, Mantenimiento/Datos y Alertas a todo el
ancho, con ilustraciones de dibujo uniformes y descripciones breves. Mantiene los
destinos existentes, la navegación anterior y el icono de actualización. Es un
selector aprobado por el usuario; un resumen operativo con indicadores queda como
mejora opcional, no como pantalla obligatoria pendiente. Ver
[recursos de Inicio](reference/home-assets.md).

La ficha canónica de Flota también organiza Resumen, Historial y Datos técnicos,
con publicación fija, salidas paginadas, intervenciones actuales y el editor técnico
reutilizado. Ver [DEC-080](decisions/080-canonical-fleet-vehicle.md) y
[entrega de la ficha del bus](reviews/fleet-vehicle-2026-11-05.md).
La etapa 5 conserva sus otros recorridos pendientes.

Comparar críticos de Flota ya tiene selector desplegable/paginado, tabla compacta de
buses y desglose con producto, evidencia compartida y retorno. Conserva el ranking
existente y fija su publicación. Ver [entrega de críticos](reviews/fleet-critical-2026-11-05.md).
Vida histórica de componentes en Flota tiene selector con buscador, comparación y
grupos/intervalos paginados, evidencia de ambas salidas y publicación fija. Conserva
el cálculo histórico y la distribución anterior de Análisis. Ver
[entrega del histórico](reviews/fleet-historical-2026-11-05.md).
Consumo de líquidos de Flota ya tiene tarjetas por bus, búsqueda `*`, publicación
fija, Ranking/Por revisar e histórico/evidencia compartidos y cargados bajo demanda.
Conserva galones US, ventana y promedios; ver
[entrega de líquidos](reviews/fleet-liquids-2026-11-05.md).
El cierre transversal de Flota y los demás recorridos abiertos siguen pendientes.

Programación de Mantenimiento unifica Buses y Demanda de repuestos bajo
`/app/mantenimiento/programacion`; la antigua Previsión adapta sus enlaces. Buses
conserva estado/próximo MP y añade fecha estimada, filtros rápidos de 30/60/90 días
y acceso a buses sin estimación. Demanda ofrece productos previstos, desglose por
necesidad y casos por resolver. La selección usa la última salida `.N` activa,
clasificada y confirmada como compatible con el padrón destinatario: primero su
historial y luego la flota. Se registra su evidencia y se preserva el paquete
operativo sin afirmar instalación. Se mantiene el detalle compartido con descripción
registrada, cinco salidas y alternativas compatibles. Ver
[DEC-081](decisions/081-projection-compatible-history.md) y
[comprobaciones y límites](reviews/maintenance-schedule-2026-11-09.md). Esta es una
entrega parcial de la etapa 4; el cierre transversal y validación adicional de
los recorridos completos siguen pendientes.

Trabajos ya dispone de lista propia en `/app/mantenimiento/trabajos`: filtros con `*`,
fechas, páginas de 25, detalle abrible en toda la fila y regreso desde Flota. Reutiliza
registro y anulación existentes con protección de borrador y respuesta incierta.
Campañas tiene lista y detalle propios en `/app/mantenimiento/campanas`, con
Definición, Buses e Historial. Consulta solo buses con registros de la campaña;
no existe padrón de participantes planificados. Compara presencia de registros
vigentes con la definición actual, sin declarar cumplimiento de cantidades.
Reutiliza el editor y la ejecución existentes. La interfaz clásica conjunta sigue
disponible. Ver [Trabajos](reviews/maintenance-work-2026-11-10.md) y
[Campañas](reviews/maintenance-campaigns-2026-11-10.md).

Planes preventivos ya dispone de presentación propia en `/app/mantenimiento/planes`,
combinando la opción 1 aprobada con el ciclo actual de MPs y sus intervalos editables.
Familia con buscador, extraordinarios con detalle, contenido por MP/Todos, repuestos
e inspecciones/otros trabajos separados, filas desplegables con descripción y código
secundario, cantidades originales y páginas independientes. Comparte el ciclo y
editores de intervalo/sustitutos con la interfaz clásica. No cambia reglas, esquema
ni planes operativos. Ver [entrega](reviews/maintenance-plans-2026-11-10.md).

El editor compartido de trabajo y campaña adopta el mockup de dos columnas:
bus/campaña a la izquierda y trabajos a la derecha. Los selectores de padrón,
componente y producto admiten teclado y `*`; producto se elige por descripción con
código secundario y solo activos. Retirados en plantillas requieren corrección.
Producto/observaciones están plegados; km automáticos tienen Editar/restaurar.

Datos → Salidas ERP ya tiene la opción 1 implementada: tabla de movimientos netos
clasificados, filtros con `*`, páginas de 25 y detalle abierto desde toda la fila.
La publicación `outputsCalculation` queda fijada hasta Actualizar datos. El detalle
reutiliza el producto publicado de Análisis y permite regresar desde Flota/Catálogo
con la misma página y selección. Resumen y Por componente siguen disponibles como
consultas locales independientes; los accesos clásicos conservan su comportamiento.
No incorpora las filas ERP sin clasificación ni modifica fuentes o datos operativos.
Es un corte parcial de la etapa 6; ver [entrega](reviews/data-outputs-2026-11-10.md).

Datos → Repeticiones también tiene presentación propia en
`/app/datos/salidas/repeticiones`: casos ordenados por severidad publicada,
filtros con `*`, fechas y páginas de 25. Toda la fila abre evidencia de salidas
comparadas con descripción, código secundario, OT, cantidad y km. Referencias y
problemas de datos conservan su significado; no cambia la detección ni la atención
de Alertas. `repeatedCalculation` fija la consulta; el detalle se carga al abrirlo,
con páginas de evidencia y regreso seguro desde Flota/Catálogo. Los accesos clásicos
siguen disponibles. Ver [entrega](reviews/repeated-outputs-2026-11-10.md).

Datos → Kilometraje está disponible en `/app/datos/kilometraje`. La tabla muestra
el acumulado, la última lectura, el recorrido de ese día y su observación. Permite
buscar padrón con `*`, filtrar por familia, observación y fecha de última lectura.
El historial agrupa el recorrido por fecha y muestra las filas importadas en
Procedencia. El parámetro `mileageCalculation` fija el lote asociado a la publicación.
Ver el [contrato de consulta](reference/api.md#kilometraje).

Datos → Importaciones tiene presentación propia en `/app/datos/importaciones`:
Actualizar desde Excel e Historial, revisión de archivos reemplazados/conservados,
confirmación explícita y seguimiento automático mientras procesa. Reutiliza la
carga y recuperación actuales; los informes se abren desde toda la fila, con
contexto en URL y foco restaurado. Historial declara el alcance actual de 20
cargas y 50 lotes recientes. La interfaz clásica sigue disponible. Sin cambios
de API, esquema ni reglas; ver [entrega y límites](reviews/data-imports-2026-11-11.md).

Alertas ya presenta Bandeja y Criterios de severidad con el estilo de Flota/Datos.
Los casos abren desde toda la fila y conservan página, consulta y publicación en
`alertsCalculation`. El detalle comparte evidencia, atención versionada e historial,
con cierre fuera/Escape, foco, protección de borrador y regreso desde las áreas de
origen. Criterios reutiliza previsualización y guardado actuales con protección al
cambiar ámbito. El resumen admite cálculo opcional sin sustituir uno inválido.
No cambia detección, activación, umbrales, worker ni esquema. Es un corte parcial
de etapa 7; Inicio conserva el selector aprobado y su resumen sigue pendiente.
Ver [entrega](reviews/alerts-workspace-2026-11-11.md).

Búsquedas transversales: [DEC-075](decisions/075-text-search-wildcards.md) incorpora
`*` en buscadores remotos, listas internas y desplegables, conservando el modo habitual
sin comodines. `AGENTS.md` exige reutilizar el contrato también en las vistas futuras.
Ver [cobertura y comprobaciones](reviews/text-search-2026-11-04.md).

Frecuencias: [DEC-076](decisions/076-retire-family-frequency-exceptions.md) retira
las excepciones antiguas por familia/código, su editor y su acción de escritura.
La general, las variantes, los códigos y las excepciones técnicas sin familia siguen
vigentes. El respaldo privado y la aplicación auditada se registran en el
[informe de retiro](reviews/retire-family-frequencies-2026-11-04.md).

Clasificación: [DEC-077](decisions/077-catalog-classification-independent-of-mp.md)
retira la comparación del catálogo con actividades de MP. Las diferencias de texto
ya no producen pendientes; se mantienen las revisiones reales del maestro y de la
configuración. Ver [comprobaciones](reviews/catalog-ignore-mp-2026-11-04.md).

Frecuencia opcional en Catálogo: [DEC-078](decisions/078-catalog-frequency-optional.md)
retira la exigencia derivada de pertenecer a un MP. La ausencia se muestra como
«Sin frecuencia definida», con revisión solo cuando la requiera una regla operativa
explícita. Ver [comprobaciones](reviews/catalog-optional-frequency-2026-11-04.md).

Lee [ARCHITECTURE.md](../ARCHITECTURE.md) para entender lo implementado, [requirements.md](requirements.md) para las reglas vigentes y [decisions/](decisions/) para el historial de acuerdos. Consulta despues solo el modulo y el plan pertinentes a la tarea. El codigo y las pruebas describen la implementacion real; si contradicen un requisito, registra la diferencia antes de resolverla.

## Estado del corte local

- **Preventivos:** panel por padron, filtros, orden, detalle del proximo MP, registro de ejecucion, alertas e importaciones de XLSX completos mediante revision y confirmacion. El worker publica los resultados; la API conserva la ultima version valida durante un recalculo. Cumplimiento completo, ciclo de engrase y verificacion fisica por componentes siguen pendientes.
- **Componentes:** seccion principal de clasificacion, equivalencias, frecuencias vigentes, planes por familia, controles independientes y politicas para Salidas Repetidas. Las correcciones operativas se auditan en PostgreSQL y no cambian los Excel.
- **Ficha:** consultas Por vehiculo y Por componente, con comparacion de componentes criticos y datos tecnicos editables por padron. El detalle ofrece un atajo a compatibilidad en Componentes, sin cargar ese panel dentro del bus. Faltan vida historica alternativa, proyecciones de fecha, overhaul y otras reglas del XLSM.
- **Analisis:** General, Por componente, Vida historica y Salidas Repetidas. El worker publica movimientos, intervalos historicos, estadisticas por condicion/familia/codigo y casos. El costo mostrado es referencial, no contable.
- **Proyeccion:** primer corte preventivo de solo lectura con el siguiente MP, fecha estimada y demanda de componentes a 90 dias; demanda historica externa pendiente.

El calculo preventivo base `preventive-status-v1` se comparo historicamente con la hoja tecnica del XLSM en 309 padrones y 14 campos sin diferencias. `preventive-status-v2` cambia intencionalmente la programacion de MP extraordinarios; `preventive-status-v3` además alinea el corte con la última fecha común que tiene al menos 20 registros de Salidas y Kilometraje, respetando un `FECHA_CORTE` manual anterior. Esa linea base anterior no acredita paridad de la nueva regla ni del tablero completo. Las evidencias y sus limites estan en [equivalencia con Excel](reference/excel-equivalence.md).

## Limites y autoridades

DEC-062 agrega datos tecnicos editables por padron y compatibilidades explicitas por
codigo. Las correcciones prevalecen sobre Excel; el worker publica compatibilidad con
un tipo de calculo independiente. Solo se inicializan aceites de motor; no se bloquean
MP ni se reinterpretan salidas historicas. Consultar
[contrato tecnico y compatibilidad](modules/technical-compatibility.md).

DEC-058 actualiza la condicion ERP compartida: `.R/.U` es Reparado, cualquier otro codigo
presente se asume Nuevo y basta un reparado para clasificar un evento multicodigo como Reparado.
DEC-059 habilita estadisticas de liquidos como intervalo entre salidas, incluyendo rellenos
pequenos y manteniendo exclusiones por kilometraje invalido o sin avance.
DEC-060 agrega salida de liquido por cada 1.000 km, como cociente de cantidad y recorrido
de intervalos validos, por unidad original y con evidencia de las cantidades iniciales.
DEC-061 cambia la normalizacion a 15.000 km. Las publicaciones nuevas usan
`historical-life-v5`; los resultados anteriores permanecen
inmutables y no acreditan esta regla. No se modifica la frecuencia vigente ni los Excel.

- Reglas vigentes: [requirements.md](requirements.md), decisiones posteriores y codigo probado de `packages/allin_core`. La fotografia en `legacy/` documenta el origen y debe tratarse como solo lectura.
- Comportamiento y lenguaje visual XLSM: codigo funcional y visual fotografiado en `legacy/`. `$allin-excel-ui` sirve solo como referencia visual cuando este disponible.
- Arquitectura y operacion web: [ARCHITECTURE.md](../ARCHITECTURE.md), [plan de migracion](plans/active/migration.md) y contratos por modulo.
- `$modificar-fichas-allin` se reserva para el sistema Excel.
- `ALLIN_LEGACY_ROOT`, los XLSM y las fuentes originales son externos y de solo lectura. No escribir de regreso en ellos ni versionar fuentes, datos privados o secretos.

## Rutas de lectura por tarea

| Tarea | Documentos |
| --- | --- |
| Migracion y estado del proyecto | [Plan activo](plans/active/migration.md), [sistema XLSM](reference/legacy-system.md), [decisiones](decisions/) |
| Preventivos | [Piloto](modules/preventivos/pilot.md), [interfaz](modules/preventivos/interface.md), [detalle del proximo MP](modules/preventivos/next-maintenance.md) |
| Importaciones y API | [Importacion de Excel](modules/preventivos/excel-imports.md), [API](reference/api.md) |
| Componentes | [Gestion de componentes](modules/components.md) |
| Ficha | [Ficha](modules/ficha.md) |
| Analisis | [Analisis](modules/analysis.md) |
| Equivalencia o reglas legacy | [Contratos](requirements.md), [equivalencia](reference/excel-equivalence.md), [fotografia](../legacy/README.md) |

Antes de declarar paridad, compara las mismas fuentes, fecha de corte, version y campos contractuales. Una diferencia debe clasificarse y aprobarse; no conviertas silenciosamente un comportamiento legacy en una regla nueva.

## Componentes: interfaz simple (2026-10-20)

Detalle con Productos y uso, Frecuencias y Consumo. El ajuste de Catálogo del 2026-11-04
limita Código ERP a asignar componente, sistema y una variante existente opcional, sin origen ni pestañas Uso/Frecuencia;
retira Familia de los filtros del catálogo y añade un selector buscable de componente.
Elegir componente completa su sistema único, exige elegir si hay varios y permite
sistema vacío si no tiene ninguno. La API valida la misma regla en `allin_core`.
Ver [ajuste y verificación de Catálogo](reviews/catalog-refinement-2026-11-04.md).
Formularios puntuales, sin guardado global. La simulacion se actualiza en el editor y
solo su instantanea vigente habilita Guardar uso. Se conservan la publicacion del worker
y los contratos de frecuencia/consumo existentes. Componentes guarda variantes con nombre,
uso compartido heredado y excepciones propias por codigo (migracion 0020, DEC-063).
Ver el contrato de Componentes. La organizacion inicial solo agrupa declaraciones de aceite
autorizadas y sin editar, mediante scripts/organize_oil_variants.py con informe privado.

Componentes permite Dejar de usar/Reactivar codigos (0021, DEC-064). El estado es
por codigo exacto y persiste entre importaciones. Productos y uso conserva visibles
los codigos «Fuera de uso», reactivables desde su casilla; Codigos ERP mantiene filtros
de actividad y los planes conservan referencias marcadas Inactivo.
No se desclasifica, no se cambia compatibilidad y no se encolan recalculos.

DEC-065 amplia Codigos ERP con las referencias exclusivas de Salidas del lote publicado.
Aparecen Sin clasificar de forma automatica; no se infieren reglas ni se duplican fuentes.
El nucleo recibe observed_codes desde una consulta de codigos distintos; no hay cambio
de esquema. Se conserva la autoridad de clasificacion y estado de uso.


DEC-066 agrega palabras clave por variante (0022). Patrones tipo Excel generan
sugerencias de codigos activos Sin clasificar desde descripciones ERP/Maestro.
Guardar patrones no clasifica ni cambia compatibilidad/frecuencias ni encola calculos.
Asociar requiere una accion explicita y usa la operacion agrupada atomica con
require_unclassified_codes y expected_batch_key; conserva los otros codigos/sistemas.

## Componentes: mesa aprobada del HTML (2026-10-22)

DEC-067 y 0023 llevan a la app la distribucion y edicion del HTML v7 con colores Allin.
Sin clasificar reune sugerencias del componente/variantes; a la derecha hay contenedores
con arrastre individual, asociacion rapida y menus contextuales. No hay seleccion multiple.
La frecuencia actual hereda codigo > variante > componente; los valores anteriores
univocos se usan como respaldo y los distintos se conservan para revisar. Sin familias
en el editor; el ciclo MP sigue definido por el plan familiar. Consumo muestra Piezas,
Varias unidades o Liquidos con campos condicionales, usando las reglas existentes.
El worker mantiene progreso actual v4 y compatibilidad v3. El electrico es seleccionable
en Motores permitidos; la exclusion automatica inicial de aceites se retiro mediante un
proceso separado, idempotente y auditado, con informe en `data/local/reports`.

## Optimización de consultas y cálculos (DEC-068)

Migraciones 0024–0027: resumen ERP por lote, consultas publicadas, entradas capturadas,
fases reutilizables y evidencia compartida de compatibilidad. Proyección es paginada,
con detalle bajo demanda y publicación fija. El estado pequeño reemplaza sondeos pesados.
`start_app.ps1` reutiliza preparación vigente; `prepare_app.ps1` prepara esquema, consultas
y web con huellas de contenido. Mantener los lectores de referencias de productos incluso
al revertir una pantalla. Consultar el informe de optimización y DEC-068 antes de cambiar
las firmas o las dependencias de fases. No se eliminó histórico ni se modificó Excel.

DEC-069 y 0028 añaden «Cantidad mínima para reconocer un cambio» en Componentes →
Consumo, por código ERP. Corrección persistente sobre Excel, restauración versionada
y recálculo preventivo; controles de consumo, compatibilidad y frecuencias independientes.
La entrega conserva los mínimos actuales, incluida hidrolina, sin editarlos automáticamente.
Ficha usa «Sin cambio registrado» y consulta las salidas bajo el mínimo en el detalle,
paginadas y fijadas al mismo cálculo. Se publican desde las entradas capturadas; no se
reconstruyen con reglas actuales para históricos que no contaban con esa evidencia.

DEC-070 / 0029 amplía Cantidad mínima con general del componente, variantes y excepciones
por código, siguiendo la interfaz y herencia de Frecuencias. Los mínimos y correcciones
existentes se conservan: Excel sigue como respaldo hasta una edición explícita. No hay
conversión de unidades ni herencia por familia. Ver los contratos de Componentes y API.

DEC-071 / 0030 lleva el HTML v12 a Frecuencias: general, variantes apiladas y excepciones
técnicas dentro de cada variante, sin subvariantes. Productos y uso es el único editor
de la estructura. El núcleo y worker resuelven por padrón/código en progreso v5, con
simulación paginada y recálculo tras correcciones técnicas. Ajustes anteriores por código
se conservan como transición consultable/restaurable; no se crean otros desde la UI.
Ver DEC-071, Componentes y API. No cargar las frecuencias ficticias del HTML.

## Ficha por código (2026-10-29)

Ficha incorpora también Consumo de líquidos (0034): hechos diarios publicados,
ranking por periodo, medianas de familia/flota e histórico mensual bajo demanda.
Ver el contrato de Ficha y `docs/plans/active/liquid-consumption.md` para validación.

Ficha por componente añade Código a la derecha de Estado, con Todos como vista
original. El worker publica el último uso de cada referencia exacta y lo cierra con
el siguiente cambio del componente; sin reemplazo, acumula km al corte. Se respetan
mínimos, anulaciones y confirmaciones de Allin; no se deduce instalación física.
Usa representaciones `ficha-code-*` en la tabla genérica existente, sin migración.
Las publicaciones antiguas mantienen Todos y habilitan el filtro tras recalcular.
Ver [Ficha](modules/ficha.md) y [API](reference/api.md).


## Ficha: intervenciones y campañas (2026-11-02)

DEC-073 y migración 0035 incorporan reparación/reemplazo externo por padrón o campaña,
vida renovada desde km (nuevo 100 %, reparación 50 % por defecto, editable), sin salida
ERP. Registro y anulación son auditados/versionados y el worker publica los vencimientos.
Frecuencias heredadas están integradas como general/variantes/excepciones editables;
la adaptación es separada de Alembic y se verifica antes de guardar. Ver contratos de
Ficha/Componentes y docs/plans/active/ficha-interventions-campaigns.md para evidencia.

## Alertas severas (DEC-074, implementación local)

0037–0038 añaden Alertas como sección principal, configuración, referencias técnicas
prospectivas y episodios sobre los casos/acciones existentes; 0039 completa los índices.
Leer [Alertas](modules/alerts.md)
antes de cambiar umbrales, vigencias o publicación. Activar con el script idempotente
separado de Alembic; no retrotraer compatibilidad al histórico ni actualizar oficina.
