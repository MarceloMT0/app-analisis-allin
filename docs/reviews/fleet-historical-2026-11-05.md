# Histórico por intervalos de Flota

Se implementa `/app/flota/estado-piezas/historico` con el estilo de Estado de piezas,
ficha y críticos: paneles blancos, filtros compactos, acento Allin y filas completas
activables. La distribución anterior de Análisis conserva su interfaz; ambos accesos
reutilizan el lector y los cálculos históricos existentes.

## Alcance

- Selector de componente/sistema plegable con buscador `*`, opciones acotadas y
  teclado. No crea ni modifica identidades.
- Mediana, frecuencia publicada y muestra; comparación Nuevo/Reparado cuando hay
  ambas condiciones. Sin repetición del global. Familia, código, condición y
  agrupación siguen siendo filtros exactos.
- Grupos de 25 e intervalos de 20 por página. Selección, publicación, filtros,
  páginas y detalles abiertos persisten en URL y recarga. Los cambios de filtros
  reinician páginas/detalles; el historial del navegador conserva las aperturas.
- Consulta de intervalos válidos/excluidos y evidencia de ambas salidas con
  descripción, código, fecha, OT y km. Cierre exterior/Escape por nivel y foco de
  regreso a la fila, también al abrir desde una celda sin botón.
- Líquidos conservan la distinción de intervalo entre salidas, cambios y rellenos;
  sus tasas por unidad y explicaciones se despliegan bajo demanda. No se fusionan
  con Consumo de líquidos de Ficha ni se inventan alertas de vida prematura.
- Atajo desde Estado de piezas con componente/sistema/publicación y regreso seguro.
  El indicador global `(i)` respeta también `historyCalculation`.

## Lectores y datos

El resumen admite `calculation_id` opcional para fijar una publicación preventiva
válida; sin él conserva el lote/publicación actuales. Se corrigió la evidencia para
seguir `product_run_id(..., "historical")`, igual que el resumen. Sin esto, un producto
reutilizado podía mostrar estadísticas y una lista de intervalos vacía. Se valida
tipo/estado del cálculo y se conserva su UUID externo. Solo cambia la selección de
resultados publicados, sin cálculos estadísticos en HTTP ni cambios del núcleo.

No cambia el esquema ni se aplican migraciones. No se escriben operaciones,
frecuencias o fuentes; no se ejecutan importaciones o recálculos. Trabajo limitado
a API/web 8002, PostgreSQL 5434 y `allin_analisis`, sin tocar oficina, otra instalación,
legacy o remotos. La etapa 5 sigue abierta; Consumo de líquidos conserva su pendiente.

## Verificación

- 22 pruebas Python de núcleo/API histórico aprobadas, incluidas publicación fija,
  origen reutilizado, UUID/tipos inválidos y evidencia paginada.
- 45 pruebas web existentes aprobadas de Histórico clásico, Ficha, Estado de piezas,
  críticos e indicador de actualización. Build, formato, Ruff y Alembic aprobados.
  También aprobada la prueba de equivalencia con `tests/fixtures/text-search.json`.
- Navegador con respuestas controladas: selección con comodines, identidades de
  sistemas distintos, ambas paginaciones, recarga y filtros, evidencia con las dos
  descripciones, Escape/cierre exterior, historial, publicación fija/actualización
  manual, móvil, líquidos, muestras insuficientes y recuperación de errores.
- Navegador real en 8002, a 1440 y 390 px: entrada y regreso desde Estado de piezas,
  coincidencia de resumen/lector, 1.179 intervalos del primer grupo de FILTRO DE AIRE
  PRIMARIO, segunda página de 20, evidencia de ambas salidas, cierre/foco, recarga,
  filtros y líquidos. Sin desbordamiento de página, escrituras ni errores JavaScript.
  Revisión adicional a 1024 y 320 px: página, selector y diálogo dentro del ancho,
  con cierre del selector mediante Escape.

Evidencias y datos privados excluidos de Git en `data/local/fleet-historical-20261105/`:
referencia anterior, capturas, registros de comprobación y comandos. No acreditan
paridad nueva con Excel ni pruebas de uso con personas nuevas.

## Ajuste visual posterior: tarjetas de grupos

Por solicitud del usuario se sustituye la tabla de grupos por tarjetas horizontales
siguiendo la referencia de Estado de piezas. Icono, identidad, mediana y muestra
destacadas, frecuencia y exclusiones separadas; toda la tarjeta abre el mismo detalle.
No se generan estados de vencimiento para un intervalo histórico. Se conservan los
filtros, lectores, publicación fija, paginadores y tablas de evidencia.

Build y formato aprobados. Navegador real a 1440, 1024, 390 y 320 px: apertura desde
cualquier zona, teclado, foco de regreso y recarga con detalle abierto, sin
desbordamiento, errores JavaScript ni escrituras. Capturas y registro privados:
`data/local/fleet-historical-20261105/cards-*.png` y `cards-browser.log`.

## Ajuste del detalle individual

Se compacta el diálogo con dos tarjetas de salida numeradas, fecha y descripción
destacadas, código secundario, OT/km alineados y condición inicial en la primera.
En los excluidos se prioriza el motivo sobre el recorrido, sin ocultar ni cambiar
el cero registrado. La explicación de procedencia e identificación del evento se
pliega bajo «Sobre este intervalo».

Build y formato aprobados. Navegador real con ALTERNADOR: registros válidos y
excluidos, ambas descripciones, motivo, metadatos desplegables, cierre exterior y
Escape por nivel; anchos de 1440, 390 y 320 px sin desbordamiento, errores JavaScript
ni escrituras. Evidencia privada: `record-browser.log`, `record-valid-new.png` y
`record-excluded-*.png` en la misma carpeta. Cambios solo de presentación, con
lectores, datos, reglas y esquema conservados.
