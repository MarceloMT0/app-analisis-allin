# Entrega de Stock y cobertura — 2026-11-12

## Resultado

Datos → Stock y cobertura (`/app/datos/stock`) incorpora Cobertura, Existencias y
Por revisar, con filtros actuales, comodines, páginas y detalle recuperable.
Importaciones → Stock (`/app/datos/importaciones?tipo=stock`) ofrece carga manual
independiente con fecha, zona, alcance y confirmación de advertencias.

La comparación utiliza MP más adicional histórico publicado, sin doble conteo,
por código/unidad. Ambigüedades, negativos, unidades desconocidas y demanda parcial
no generan cobertura ficticia. Alternativas nuevas/reparadas se evalúan por bus y
no se asignan ni descuentan. Corte y captura pueden diferir, con aviso explícito.

El worker publica `stock_coverage` separado del cálculo preventivo; conserva ambas
fuentes y resuelve productos reutilizados. Firmas y cola identifican parejas fijas,
reanudación idempotente y reintento auditado. Reutiliza tablas existentes, sin
migración. No se modificaron movimientos, compatibilidades, planes o frecuencias.

Se extrajo el CSS ya existente del selector compartido a su propio archivo: antes
dependía de haber cargado Intervenciones. No cambia su diseño ni comportamiento.

## Verificación

- Selección funcional Python de Stock, API, importación, Proyección y demanda
  histórica: 48 pruebas aprobadas. Comprueba publicaciones A/B, recuperación de
  cola, reutilización, exactitud de unidades, filtros previos a páginas, lectores
  sin escrituras y conservación de fuentes importadas.
- Selección ampliada con consultas de rendimiento/importaciones: 65 aprobadas y
  dos fallos de capacidad del entorno en pruebas anteriores de capturas de oficina.
- Capturas/importaciones existentes con capacidad simulada exclusivamente en el
  proceso de pruebas: 18 aprobadas. El umbral productivo no fue cambiado.
- Navegador: 16 pruebas de Stock, fechas y comodines aprobadas; otras 19 de
  Intervenciones, Campañas e importación existente aprobadas. Todas las escrituras
  de esos recorridos usan API interceptada.
- Vistas de 1440, 1024, 390 y 320 px, navegación abierta y plegada, sin
  desbordamiento horizontal de la página. Modal, foco, publicación fija, borrador,
  respuesta incierta y confirmación de advertencias comprobados.
- Ruff, build, formato y `alembic check` aprobados; sin cambios de esquema.
- App integrada en 8002: rutas y API responden; navegación Stock → Importar stock
  con métodos distintos de GET/HEAD bloqueados, sin errores de página ni intentos
  de escritura. Capturas y resultados quedan en `data/local/stock-coverage`.

## Línea base y límites pendientes

Antes de modificar, cuatro pruebas de `test_office_captures.py` fallaban porque
el disco no alcanza los 16 GB libres exigidos por `stage_capture`. Dos pruebas de
`test_excel_uploads.py` presentan la misma condición al ampliar la selección.
Se documenta como limitación del entorno; no se debilitó la comprobación real ni
se modificaron esas pruebas para ocultarla. La repetición con capacidad simulada
solo demuestra el comportamiento aislado de sus flujos.

La BD real no contiene capturas de stock: la pantalla muestra correctamente el
estado inicial y el formulario. No se cargó ningún archivo privado automáticamente.
Queda pendiente una primera captura real explícita y su contraste de cantidades,
depósitos y cobertura. La verificación numérica usa datos aislados, no inventario
operativo. No se configuraron tareas ERP nuevas ni se modificó oficina.

No se crearon commits, ramas, etiquetas ni remotos. Esta entrega no amplía las
tarjetas del Panel ni acredita la finalización de toda la reorganización.

## Ajuste al reporte diario aportado posteriormente

El lector existente acepta el Excel ERP de once columnas sin modificarlo. Se
adaptó su representación compacta de productos en el núcleo (`stock-coverage-v2`),
conservando sufijo, original y multiplicidad. Los nombres de cinco depósitos
aportados por el usuario se aplican a filtros, detalles, revisión e información;
las identidades continúan siendo los códigos ERP. Nombres desconocidos no se
deducen del código. El nuevo producto no reinterpreta resultados v1 publicados.

28 pruebas de núcleo/API/importación y 16 de navegador/fechas aprobadas para este
ajuste, incluyendo búsqueda por nombre/comodín con filtro por código y detección
de posición ambigua entre escrituras compacta y con puntos. El archivo aportado
solo se leyó y su hash se verificó sin cambios; no se importó. Fecha/hora y alcance
requieren declaración explícita antes de confirmar una captura.

## Selector único de Sede (2026-11-13)

Por indicación del usuario, Stock retira los selectores de Depósito y Sector.
Sede muestra los nombres declarados y conserva cada código desconocido como
opción independiente. Tabla y posiciones usan la misma presentación. La URL
conserva `site`; el adaptador usa los alcances preparados de sede o de depósito
exacto según corresponda. Los enlaces anteriores se adaptan sin mantener una
restricción invisible de sector. No se cambian reglas, publicaciones ni esquema.

Línea base: 13 pruebas de Stock aprobadas. Cierre: 16 pruebas de Stock/Sede,
incluyendo cuatro anchos, búsqueda con comodines, recarga y adaptación de enlaces;
build TypeScript/Vite y formato completos aprobados. La comprobación real y
`alembic check` quedaron inicialmente bloqueados por falta de respuesta de
Docker/PostgreSQL. Recuperación posterior del 2026-11-13: Docker volvió a responder
y se encontró detenido el contenedor propio. Se inició únicamente
`appallin-analisis-postgres-1` con su volumen existente; quedó saludable.
`alembic check` aprobado, Stock cargado y selector CAMIONETA comprobado en la web
real mediante GET/HEAD, sin errores JavaScript. No se reinició el Docker compartido.
