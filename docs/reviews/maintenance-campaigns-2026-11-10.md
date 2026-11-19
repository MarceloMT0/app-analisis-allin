# Campañas de Mantenimiento — 2026-11-10

Ruta: `/app/mantenimiento/campanas`. Entrega parcial de la etapa 4.

## Presentación y recorridos

- Lista propia, nombre, componentes, buses con registros y último registro; búsqueda
  `*` sobre nombre/observaciones, páginas de 25 y apertura de toda la fila.
- Detalle en página con Definición, Buses e Historial. Componentes controlados como
  identidad principal; descripción del producto y código secundarios.
- Buses desplegables con borde naranja y contenido diferenciado. Secciones y
  desglose se consultan bajo demanda; errores/reintentos independientes.
- Historial filtrable por padrón contextual, búsqueda y Registrados/Anulados/Todos.
  Abre el detalle canónico de Trabajos; desde allí se conserva la anulación auditada.
- Crear/editar y registrar trabajos reutilizan `InterventionForm`, su distribución
  de dos columnas, selectores con teclado y `*`, versión, respuesta incierta y borrador.
  La ejecución desde un bus precarga su padrón y la plantilla de la campaña.
- URL conserva búsquedas, páginas independientes, sección y bus abierto. Volver a
  la lista conserva página/foco. Regreso seguro desde Trabajos y Flota.

## Alcance de los conteos

El modelo guarda plantillas y registros ejecutados; no existe lista previa de buses
asignados. Buses muestra únicamente padrones con historia de la campaña, incluyendo
los que solo tienen anulaciones. No se asigna el resto de la flota.

`allin_core.campaigns.campaign_bus_coverage` compara cada componente/sistema/condición
de la definición actual con su último registro activo (fecha, actualización, identidad).
La cobertura cuenta presencia, sin certificar cumplimiento de cantidades. No crea
estados operativos de pendiente ni modifica frecuencia, vida o instalación. Cambiar
la plantilla no reescribe los trabajos históricos. Cantidades siguen en cada registro.

## Contratos

Lectores aditivos bajo `/ficha/intervenciones`: `/campanas/lista`, `/campanas/{uuid}`,
`/campanas/{uuid}/buses`, `/campanas/{uuid}/buses/{padron}`. El historial añade
`campaign_id` exacto; el array clásico `/campanas` no cambia. Los filtros/conteos
preceden a la página. No hay petición HTTP por fila cerrada ni escritura al consultar.
Se conservan POST/PUT y anulación existentes. Sin migración.

## Comprobaciones

- `uv run pytest -q tests/api/test_campaigns_api.py tests/api/test_interventions_api.py tests/core/test_campaigns.py tests/core/test_interventions.py`: **17 aprobadas**.
- `npm test -- tests/campaigns.spec.ts tests/interventions.spec.ts`: **12 aprobados**
  en la ejecución final conjunta. Incluye ocho recorridos del formulario compartido
  y cuatro de la nueva presentación.
- Cobertura: más de 25 campañas/buses, búsqueda antes de paginar, alcance exacto,
  repetidos, anulaciones, condición/sistema vacíos, cambios de plantilla e historia
  inmutable, lectores sin escrituras, errores, borradores, recarga, teclado y regreso.
- `uv run ruff check .`, `uv run alembic check`, `npm run build` y
  `npm run format:check`: correctos. El formato inicial del CSS nuevo se corrigió.
- Visual a 1440, 1024, 390 y 320 px, con datos interceptados: sin desbordamiento de
  página; tablas desplazables dentro del panel. Capturas privadas en
  `data/local/reports/maintenance-campaigns-2026-11-10/`.
- App real en 8002, entorno `analisis-base`, PostgreSQL 5434. Métodos de navegador
  distintos de GET/HEAD bloqueados durante revisión. El lector real devuelve cero
  campañas; no se crearon campañas o trabajos de demostración en datos operativos.
  El 404 de favicon es ajeno al recorrido y no impide la pantalla.

## Límites y pendientes

No se incorpora planificación previa de participantes ni cumplimiento de cantidades;
requeriría una decisión funcional y modelo propios. Los ejemplos completos se
verificaron con API interceptada y bases aisladas porque esta copia aún no tiene
campañas. La prueba amplia del worker con fixture sin cobertura diaria mínima es
un pendiente ya registrado en la entrega de Trabajos, fuera de este cambio de consulta.
Planes preventivos y cierre transversal de la reorganización continúan pendientes.

No se crean commits, etiquetas, ramas o remotos. Se preservan cambios previos,
fuentes privadas y referencias legacy; capturas/logs se mantienen ignorados.
