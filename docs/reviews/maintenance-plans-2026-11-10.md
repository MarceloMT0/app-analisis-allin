# Planes preventivos — 2026-11-10

Ruta: `/app/mantenimiento/planes`. Implementa la combinación aprobada de la opción 1
con el ciclo vigente. Corte de presentación de la etapa 4; no se declara completada
la etapa ni la reorganización.

## Resultado

- Cabecera única, familia con buscador/teclado/`*`, buses relacionados y Actualizar datos.
- Ciclo ordinario compartido con la interfaz clásica: MP de origen/destino, intervalo
  editable, marca de corrección y retorno. Se conservan el editor con motivo y versión,
  restauración y recálculo por worker.
- Extraordinarios separados del ciclo, con objetivo visible y base/repetición/tolerancia
  plegadas. El selector de contenido incluye MP0 cuando lo proporciona el contrato.
- Selector MP/Todos, búsqueda y tipo de trabajo. Repuestos por componente controlado,
  cantidad/unidad y referencia; Inspecciones y otros trabajos por actividad. Las
  descripciones/códigos están en el despliegue de cada fila.
- Cada entrada/referencia mantiene su identidad y cantidades originales. No se agrupan
  textos parecidos ni se suman unidades. Cero y ausencia siguen siendo distintos.
- Dos páginas independientes de 25 entradas. El lector existente entrega el plan
  completo de una familia: se filtra ese conjunto antes de paginar en el cliente,
  sin truncar resultados ni simular que una página HTTP es todo el plan.
- Detalle con actividad, MPs, rol de frecuencia, referencia por descripción/código
  secundario, cantidades y avisos de conflicto/inactivos. Sustitutos del plan plegados,
  con el mismo editor versionado; no se presentan como compatibilidad confirmada ni
  como selección automática de Proyección.
- Estado en URL y regreso seguro desde Catálogo. Filtros heredados de revisión y MP
  múltiples continúan operativos. La pantalla clásica conserva su matriz y detalle.
- Borradores protegidos al cerrar/navegar/actualizar. Respuesta incierta bloquea
  reenvíos; no hay reintentos automáticos de escritura.
- En móvil se apilan las columnas de contenido; el ciclo conserva desplazamiento
  interno y sus intervalos completos. CSS limitado a la nueva vista.

## Implementación

`MaintenancePlans.tsx` se carga con `lazy` desde App solo en la ruta canónica.
`MaintenancePlanShared.tsx` contiene ciclo y editores, reutilizados por `Components`.
`MaintenancePlanReturn` valida el regreso interno. La aplicación conserva sus lectores
y escrituras; no hay cambios de API, reglas del núcleo, esquema o fuentes importadas.

No se incorpora edición libre de filas/cantidades ni alta/baja de planes: las operaciones
actuales son los intervalos de secuencia y los sustitutos explícitos del plan. La
frecuencia operativa se abre por el editor canónico de Catálogo.

## Comprobaciones

Línea base antes de modificar: cuatro pruebas pertinentes de API/núcleo y cuatro de
navegador aprobadas. No se detectaron fallos en esa selección inicial.

- `uv run pytest -q tests/core/test_component_management.py tests/api/test_preventivos.py`:
  **56 aprobadas**. Incluye secuencia, especiales, referencias/sustitutos y operaciones.
- `npm test -- tests/maintenance-plans.spec.ts`: **5 nuevas aprobadas**. Incluye MP0,
  cero/nulo, referencias, extras, más de 25 repuestos y tareas, páginas independientes,
  búsqueda `*`, familia por teclado, recarga, borradores, guardar/restaurar, 409,
  respuesta incierta persistente, errores y regreso seguro.
- Ejecución ampliada de `components.spec.ts` + `maintenance-plans.spec.ts`:
  **73 aprobadas y 1 fallo intermitente** al esperar el paginador de Códigos ERP.
  Ese recorrido no cambió en esta entrega y pasó en la ejecución anterior; repetido
  aislado con un trabajador: **1 aprobado**. No se modificó su implementación ni se
  ocultó el fallo ampliando tiempos. Los cuatro recorridos de planes/revisión clásicos
  y los cinco nuevos pasaron. La primera comprobación de guardado de sustitutos se
  ajustó para verificar el estado persistido tras refetch, en lugar del aviso transitorio.
- `npm run build`, `npm run format:check`, `uv run ruff check .` y
  `uv run alembic check`: correctos; sin operaciones nuevas de migración.
- Revisión real en 8002 con métodos distintos de GET/HEAD bloqueados: AG MA17 FPT N60,
  39 buses, MP2 con 13 entradas de repuestos y 13 entradas de inspección/otros trabajos.
  Ciclo MP1→MP2→MP3→MP4→MP1 con 15,000 km por tramo; especiales MP5/MP6/MP7 separados.
  Desplegar ACEITE MOTOR conserva 4.5 GL, referencia 15,000 km y producto del plan.
  Abrir Catálogo y regresar recupera exactamente la URL y el detalle.
- Revisión a 1440, 1024, 390 y 320 px sin desbordamiento horizontal de página. Editor
  abierto y cerrado sin guardar. Capturas privadas en
  `data/local/reports/maintenance-plans-2026-11-10/`; mockups y extracción previa en
  `data/local/mockups/planes-preventivos-2026-11-10/`, ambos ignorados.

Se mantiene encendida únicamente la copia 8002/5434, `allin_analisis`. Escrituras de
prueba solo con API interceptada o bases aisladas. Sin cambios de datos operativos,
legacy/XLSM, instalación de oficina, commits, etiquetas, ramas ni remotos.

## Pendiente

Cierre transversal de Mantenimiento con los demás recorridos de la etapa 4. La
intermitencia de la prueba de paginación ERP queda registrada para seguimiento;
no se reprodujo aislada y no bloquea el recorrido nuevo de planes.
