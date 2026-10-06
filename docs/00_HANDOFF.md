# Traspaso a appAllin

Este directorio es la copia independiente recuperada con cinco apartados, anterior
a Taller y Stock ERP. Leer tambien [recovery.md](recovery.md) antes de operar servicios:
API/web 8002, Vite 5174, PostgreSQL 5434 y Compose `appallin-analisis`.
Los datos de trabajo son una copia actual independiente; el codigo es historico.

appAllin migra gradualmente Ficha, Analisis, Preventivos y Proyeccion a una sola aplicacion web. Componentes es una seccion transversal de esa misma aplicacion. El sistema XLSM vigente sigue operando en paralelo y es la referencia de equivalencia por contrato.

## Punto de partida

Lee [ARCHITECTURE.md](../ARCHITECTURE.md) para entender lo implementado, [requirements.md](requirements.md) para las reglas vigentes y [decisions/](decisions/) para el historial de acuerdos. Consulta despues solo el modulo y el plan pertinentes a la tarea. El codigo y las pruebas describen la implementacion real; si contradicen un requisito, registra la diferencia antes de resolverla.

## Estado del corte local

- **Preventivos:** panel por padron, filtros, orden, detalle del proximo MP, registro de ejecucion, alertas e importaciones de XLSX completos mediante revision y confirmacion. El worker publica los resultados; la API conserva la ultima version valida durante un recalculo. Cumplimiento completo, ciclo de engrase y verificacion fisica por componentes siguen pendientes.
- **Componentes:** seccion principal de clasificacion, equivalencias, frecuencias vigentes, planes por familia, controles independientes y politicas para Salidas Repetidas. Las correcciones operativas se auditan en PostgreSQL y no cambian los Excel.
- **Ficha:** consultas de solo lectura Por vehiculo y Por componente, con comparacion de componentes criticos. Usa snapshots publicados; faltan vida historica alternativa, proyecciones de fecha, overhaul y otras reglas del XLSM.
- **Analisis:** General, Por componente, Vida historica y Salidas Repetidas. El worker publica movimientos, intervalos historicos, estadisticas por condicion/familia/codigo y casos. El costo mostrado es referencial, no contable.
- **Proyeccion:** primer corte preventivo de solo lectura con el siguiente MP, fecha estimada y demanda de componentes a 90 dias; demanda historica externa pendiente.

El calculo preventivo base `preventive-status-v1` se comparo historicamente con la hoja tecnica del XLSM en 309 padrones y 14 campos sin diferencias. `preventive-status-v2` cambia intencionalmente la programacion de MP extraordinarios; esa linea base anterior no acredita paridad de la nueva regla ni del tablero completo. Las evidencias y sus limites estan en [equivalencia con Excel](reference/excel-equivalence.md).

## Limites y autoridades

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
