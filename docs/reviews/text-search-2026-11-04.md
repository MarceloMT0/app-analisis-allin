# Búsquedas con asterisco en toda la aplicación

Solicitud del usuario del 2026-11-04: incorporar `*` en todos los buscadores y
conservar esa convención para las vistas futuras. Contrato permanente:
[DEC-075](../decisions/075-text-search-wildcards.md), requisitos e instrucción en
`AGENTS.md`. Se conservan los cambios previos de reorganización.

## Cobertura

| Superficie | Implementación |
| --- | --- |
| Componentes controlados y códigos ERP | Nombre/código y descripciones del ERP; mismo patrón en resumen preparado y alternativa existente; filtro antes de paginar. |
| Mesa de componentes | Búsqueda remota de Sin clasificar y búsqueda local de productos/códigos/variantes. |
| Planes por familia | Actividades, componentes, códigos y descripciones ya consultables. |
| Ficha/Flota | Padrón exacto sin comodín, patrones de padrón, índice de componentes/críticos y búsqueda dentro del bus. |
| Preventivos/Programación | Padrón/placa en el panel y lector de padrones. |
| Proyección/Previsión | Padrón, con equivalencia entre lector preparado y alternativa existente. |
| Alertas | Índice publicado y sus campos/códigos/evidencia; prefijos de códigos y OT con EXISTS en la misma consulta. |
| Trabajos/intervenciones | Filtro de padrón de la consulta, preservando el modo exacto sin comodín. |
| Opciones de todas las áreas | `MultiSelectFilter`, incluidos Análisis, históricos y líquidos; conserva selecciones ocultas y búsqueda sin tildes. |

No se interpretan como patrones las identidades seleccionadas de rutas ni los
valores enviados a formularios. El contrato operativo de palabras clave de
asociación permanece separado. No se agregan bibliotecas ni cambios de esquema.

## Verificación

- 457 pruebas Python y 102 pruebas web aprobadas; 44 comprobaciones específicas de
  búsqueda aprobadas también después de la revisión final del servidor.
- 35 casos compartidos entre Python, SQL y TypeScript: orden, extremos, repetición,
  cero caracteres, vacíos, mayúsculas, literal `~*`, símbolos SQL y texto parecido a regex.
- PostgreSQL real: los mismos 35 casos y seis casos de arrays JSON, en transacción
  de lectura. Se incluyen arrays ausentes, nulos y escalares sin provocar errores.
- 21 lecturas reales de API en 8002, todas con HTTP 200: prefijos, catálogo, mesa,
  Flota, Programación, intervenciones, Previsión y Alertas. Total y paginación se
  conservan y el comodín se aplica antes de seleccionar la página.
- Navegador real: `*aceite*motor*` encuentra el componente; recarga y regreso conservan
  el patrón. `0108*` filtra productos dentro del detalle. El buscador de opciones
  respeta el patrón sin perder la selección; Escape conserva su comportamiento.
- Escritorio 1440×1000 y móvil 390×844 revisados, sin desborde ni errores JavaScript.
  El navegador de verificación bloquea las escrituras; no hubo intentos.
- Ruff, build TypeScript/Vite, formato y `alembic check` aprobados. Revisión de esquema
  `0039_alert_query_indexes`; ninguna migración aplicada por esta entrega.
- Hashes de las 39 tablas operativas examinadas y secuencias iguales antes/después.
  Sin cambios en fuentes, Excel, legacy, otra instalación, oficina ni remotos.

Evidencia privada ignorada en `data/local/wildcard-search-20261104/`: casos PostgreSQL,
lecturas de API, pruebas, capturas, comparación de datos y arranque. La app queda
encendida mediante su supervisor normal en 8002 y PostgreSQL 5434, `allin_analisis`.

Uso: recargar la app y escribir `*aceite*motor*`, `0108*` o `*.N`. Sin asteriscos se
conserva la búsqueda habitual de la vista. Buscar únicamente `*` conserva los demás
filtros y equivale a no restringir el texto.
