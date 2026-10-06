# Plan de migracion

Estado: activo. Objetivo: trasladar gradualmente los cuatro perfiles XLSM a appAllin, manteniendo Excel en paralelo hasta aprobar equivalencia, operacion y transferencia de autoridad. Las fases describen resultados esperados; una funcion implementada no equivale por si sola a cerrar su fase.

## Estado actual

- Fase 0 completada: entorno local, exclusiones, fuentes privadas y pruebas base.
- Fase 1 completada: primera migracion aplicada y primer lote importado de forma trazable.
- Fase 2 en curso: el calculo base de estado preventivo por padron ya fue extraido a `allin_core`, publicado por el worker y reconciliado sin diferencias contra la hoja tecnica `Preventivo`.
- La primera interfaz web ya permite busqueda, filtros, detalle, registro auditado de MP y atencion de alertas. El arranque integrado mantiene un worker para recalculos automaticos.
- La clasificacion operativa de componentes, codigos equivalentes y frecuencias familiares
  ya tiene un primer corte como seccion principal transversal, separado de Preventivos en
  la navegacion y separado de las importaciones en persistencia, con auditoria.
- Ficha tiene un primer corte navegable de solo lectura por vehiculo y por componente,
  basado en el mismo snapshot publicado por el worker con componentes del plan familiar o
  con movimientos registrados. Todavia no equivale al perfil legacy completo.
- Analisis ya ofrece General, Por componente, Vida historica y Salidas Repetidas. Vida historica
  publica estadisticas e intervalos ERP por condicion, familia y codigo; su contrato incluye
  diferencias de calidad documentadas frente al legacy y no implica paridad del panel completo.
  Componentes administra
  politicas de kilometraje y analisis; la Ficha incluye controles independientes configurados.
- Proyeccion tiene un primer corte de solo lectura: siguiente MP y demanda preventiva a 90 dias desde el snapshot del worker. La demanda historica externa y la paridad con el XLSM siguen pendientes.
- Fases 2 y 3 siguen abiertas hasta completar cumplimiento, engrase, verificacion por componentes y validar el piloto con el usuario. La interfaz inicial no implica paridad del tablero completo.

## Siguientes verificaciones documentadas

- Completar y reconciliar cumplimiento, engrase y verificacion por componentes de Preventivos.
- Extraer y validar las reglas historicas faltantes de Ficha y Analisis antes de declarar paridad total.
- Extender Proyeccion con demanda historica y comparar el corte preventivo con las mismas fuentes Excel antes de declarar paridad.
- Validar con el usuario los cortes operativos y los cupos provisionales por familia.

La validacion de cada etapa exige pruebas del dominio, API e interfaz segun corresponda, comparacion con Excel bajo el mismo lote y corte, y aprobacion de cualquier diferencia funcional. [Equivalencia con Excel](../../reference/excel-equivalence.md) conserva las lineas base historicas. No registrar conteos de un lote como requisitos permanentes.

## Cuestiones tecnicas observadas

- `packages/allin_imports/src/allin_imports/upload.py` importa `allin_core`, pero
  `packages/allin_imports/pyproject.toml` no declara esa dependencia directa. Revisar el
  manifiesto cuando se trabaje en empaquetado; este ordenamiento documental no cambia dependencias.
- `apps/web/vite.config.ts` proxifica `/preventivos` y `/health`, mientras Ficha y Analisis
  consultan `/ficha` y `/analisis`. La app integrada sirve todo desde el mismo origen, pero
  el modo de desarrollo Vite requiere revisar esas rutas antes de probar esos modulos.

## Fase 0: preparacion

- Inicializar Git y revisar exclusiones.
- Registrar el piloto confirmado de Preventivos y sus escrituras iniciales.
- Instalar `uv` e iniciar Docker Desktop.
- Crear `pyproject.toml`, lockfiles y Compose de PostgreSQL cuando comience la implementacion.
- Definir muestras anonimizadas y linea base de equivalencia.

Resultado: proyecto reproducible sin cambiar el sistema XLSM.

## Fase 1: contratos e importacion

- Inventariar las fuentes requeridas por el primer perfil.
- Definir lotes de importacion, checksums y errores estructurados.
- Crear modelos iniciales y migraciones.
- Importar en modo de solo lectura.

Resultado: PostgreSQL contiene un snapshot trazable de las fuentes seleccionadas.

## Fase 2: primer corte vertical

- Extraer solo las funciones necesarias del primer perfil a `allin_core`.
- Mantener adaptadores temporales para comparar con Excel.
- Exponer una API de lectura.
- Construir un dashboard funcional, no solo un mockup.
- Reconciliar resultados contra el XLSM.

Resultado: una vista local equivalente y navegable.

## Fase 3: escritura operativa

- Implementar los campos editables y el usuario local confirmados para el piloto.
- Crear tablas operativas separadas de importaciones y calculos.
- Implementar auditoria, version de concurrencia y validaciones de backend.
- Probar conflictos y recuperacion.
- Validar con casos reales las correcciones de componentes antes de transferir autoridad
  desde los maestros Excel.

Resultado: escritura segura sin modificar fuentes Excel.

## Fase 4: resto de modulos

Migrar perfil por perfil. Reutilizar el nucleo comun de eventos, componentes visuales y contratos; no copiar soluciones entre rutas.

Cada perfil requiere:

- Pruebas del dominio.
- API.
- Interfaz.
- Paridad.
- Aprobacion antes de avanzar.

## Fase 5: entorno online

- Containerizar API y worker cuando el nucleo sea portable y exista paridad suficiente.
- Crear staging con datos anonimizados.
- Separar frontend estatico, API y worker; configurar PostgreSQL administrado, almacenamiento de objetos, HTTPS e identidad OIDC.
- Ejecutar migraciones y pruebas de restauracion.
- Realizar un piloto con usuarios limitados.

Proveedor de identidad y hosting: **Por confirmar**. La configuracion local sin login no se publica en red.

## Fase 6: transferencia de autoridad

Transferir la fuente de verdad explicitamente por tabla o proceso. Mantener Excel disponible hasta que la operacion, equivalencia, permisos, respaldos y soporte hayan sido aprobados.

## Criterio para el primer piloto

El piloto confirmado es Preventivos por padron. Debe probar lectura, calculo, filtros, tabla, estados, registro de MP y gestion de alertas. Su contrato y la distincion entre objetivo y cobertura actual se detallan en [el piloto](../../modules/preventivos/pilot.md).
