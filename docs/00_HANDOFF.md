# Traspaso a appAllin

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

appAllin migra gradualmente Ficha, Analisis, Preventivos y Proyeccion a una sola aplicacion web. Componentes es una seccion transversal de esa misma aplicacion. El sistema XLSM vigente sigue operando en paralelo y es la referencia de equivalencia por contrato.

## Punto de partida

Reorganización propuesta de la web: [plan gradual](plans/active/app-reorganization.md).
Su etapa 0 está completada: código etiquetado, respaldo restaurado y verificado,
y rama `codex/reorganizacion-app`. Ver el
[informe de recuperación](reviews/reorganization-stage0-2026-11-04.md).
Las etapas 1–8 siguen pendientes. El plan define Inicio, Alertas, Flota,
Mantenimiento, Catálogo y Datos; no sustituye aún la navegación vigente ni el plan de migración XLSM.

Lee [ARCHITECTURE.md](../ARCHITECTURE.md) para entender lo implementado, [requirements.md](requirements.md) para las reglas vigentes y [decisions/](decisions/) para el historial de acuerdos. Consulta despues solo el modulo y el plan pertinentes a la tarea. El codigo y las pruebas describen la implementacion real; si contradicen un requisito, registra la diferencia antes de resolverla.

## Estado del corte local

- **Preventivos:** panel por padron, filtros, orden, detalle del proximo MP, registro de ejecucion, alertas e importaciones de XLSX completos mediante revision y confirmacion. El worker publica los resultados; la API conserva la ultima version valida durante un recalculo. Cumplimiento completo, ciclo de engrase y verificacion fisica por componentes siguen pendientes.
- **Componentes:** seccion principal de clasificacion, equivalencias, frecuencias vigentes, planes por familia, controles independientes y politicas para Salidas Repetidas. Las correcciones operativas se auditan en PostgreSQL y no cambian los Excel.
- **Ficha:** consultas Por vehiculo y Por componente, con comparacion de componentes criticos y datos tecnicos editables por padron. El detalle ofrece un atajo a compatibilidad en Componentes, sin cargar ese panel dentro del bus. Faltan vida historica alternativa, proyecciones de fecha, overhaul y otras reglas del XLSM.
- **Analisis:** General, Por componente, Vida historica y Salidas Repetidas. El worker publica movimientos, intervalos historicos, estadisticas por condicion/familia/codigo y casos. El costo mostrado es referencial, no contable.
- **Proyeccion:** primer corte preventivo de solo lectura con el siguiente MP, fecha estimada y demanda de componentes a 90 dias; demanda historica externa pendiente.

El calculo preventivo base `preventive-status-v1` se comparo historicamente con la hoja tecnica del XLSM en 309 padrones y 14 campos sin diferencias. `preventive-status-v2` cambia intencionalmente la programacion de MP extraordinarios; esa linea base anterior no acredita paridad de la nueva regla ni del tablero completo. Las evidencias y sus limites estan en [equivalencia con Excel](reference/excel-equivalence.md).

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

Detalle con Productos y uso, Frecuencias y Consumo; Codigo ERP con Datos, Uso y Frecuencia.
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
