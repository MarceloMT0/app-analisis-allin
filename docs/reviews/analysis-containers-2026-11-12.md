# Contenedores intercambiables del Panel

Entrega local del 2026-11-12, web/API 8002 y PostgreSQL 5434, `allin_analisis`.

Se implementan cuatro tipos de contenedor sobre el catálogo existente: Indicadores,
Gráficos, Tablas y matrices, y Cronologías y calendarios. La cabecera permite cambiar
contenido; cambiar tipo exige una acción explícita. Personalizar permite añadir
por tipo y conserva la paleta categorizada, el arrastre y los tamaños anteriores.
Ver [DEC-086](../decisions/086-analysis-container-types.md).

Se conserva el formato de distribución v1. El reemplazo mantiene posición y tamaño
cuando cabe; si requiere ampliación, se anuncia y solo se desplazan las colisiones.
Los filtros globales permanecen. La transferencia local valida capacidades y
significados; la vista previa muestra cualquier filtro retirado y reinicia solo
la página del contenido reemplazado. Guardar/Cancelar incluyen los filtros del
borrador. Un fallo de almacenamiento no informa éxito y admite sesión temporal.

## Comprobaciones

- Línea base anterior: 17 escenarios de panel y geometría aprobados.
- Regresión final: 54 escenarios aprobados en `analysis-containers`,
  `analysis-dashboard-grid`, `analysis-dashboard`, `dashboard-complete`,
  `data-freshness` y `text-search`, con un worker.
- Ocho escenarios específicos cubren clasificación de las 390 opciones, geometría,
  filtros exactos, cambio de tipo, borrador, guardado/recarga, teclado, búsqueda,
  opciones duplicadas y fallo de almacenamiento.
- Build TypeScript/Vite, formato, Ruff y `alembic check` aprobados. No hay migración.
- Comprobación visual real a 1440, 1024, 390 y 320 px con métodos distintos de
  GET/HEAD bloqueados: sin escrituras, errores JavaScript ni desbordamiento de página.
  El intercambio de un indicador conservó sus cuatro coordenadas/dimensiones.
- Capturas y diagnóstico privados en `data/local/dashboard-containers/`, ignorados.
  Se ajustaron márgenes interiores del selector tras inspeccionar las capturas.

La aplicación conserva las 35 opciones que requieren hechos aún no migrados,
identificadas como tales; este cambio de contenedores no completa sus lectores.
No se modifican la instalación de oficina, legacy, datos operativos, ramas,
etiquetas, commits ni remotos.

## Refinamiento aprobado: categorías laterales

Se aplica la primera propuesta visual elegida por el usuario: categorías con
iconos y conteos a la izquierda, opciones compactas a la derecha, búsqueda
transversal y confirmación al pie. Tipo y contexto comunes no se repiten en cada
opción. Los detalles de filtros se pliegan; las pérdidas de alcance y ampliaciones
de tamaño siguen visibles antes de aplicar. En móvil la categoría es un desplegable.
Solo se montan las opciones de la categoría activa y no se consulta su lector
hasta confirmar. Se conserva la paleta de Personalizar y la distribución guardada.

Línea base: ocho escenarios del intercambio aprobados antes del refinamiento.
Verificación posterior: 27 escenarios de contenedores, rejilla y panel, incluidos
dos recorridos nuevos para categorías/búsqueda y selector móvil; build, formato y
`alembic check` aprobados. Revisión real de lectura en cuatro anchos, con métodos
distintos de GET/HEAD bloqueados, sin errores JavaScript ni cambio de geometría.
Evidencia privada en el mismo directorio ignorado indicado arriba.
