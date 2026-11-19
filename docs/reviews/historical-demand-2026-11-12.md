# Demanda histórica y 24 tarjetas

Entrega de 2026-11-12. Ruta: `/app/datos/panel`.

En Personalizar se conservan las categorías Demanda de repuestos (seis tarjetas
históricas nuevas) y Respaldo histórico de demanda (dieciocho), con su tipo visual
plegable, búsqueda `*`, IDs, geometría y preferencias existentes. La distribución
inicial no añade automáticamente las 24. El catálogo actual tiene 355 opciones
con lectores y 35 dependientes de otros productos; no se cierra toda la migración.

## Implementación

- Producto independiente `historical_demand`, reglas v1, calculado en el worker.
  Usa movimientos netos ya conciliados: las anulaciones no vuelven a contarse.
- Evento por padrón/componente/sistema/fecha/OT, con cantidades y filas netas.
  Ventana familiar de 12 meses o 24 si no alcanza cinco eventos en tres buses.
- Exposición diaria coincidente, incluyendo buses asociados al componente en la
  ficha publicada o técnicamente aplicables, aunque no tengan salidas. Esa
  asociación no confirma compatibilidad de productos. Días sin km no son cero.
- Nuevos y reparados contribuyen al consumo; toda preparación usa `.N` activo
  confirmado compatible con el destinatario, primero su historial y luego flota.
- Adicional por bus/componente/sistema/unidad/horizonte: máximo entre cero e
  histórico esperado menos MP. Se conserva el MP conocido con respaldo insuficiente.
- Decimal, conversión verificable, precio separado de resolución física y redondeo
  de piezas solo al agrupar el código/unidad del subconjunto consultado.
- Hechos, necesidades, exclusiones y eventos preparados atómicamente en tablas JSON
  existentes. Firma de entradas, reutilización independiente y publicación fija.
  Una publicación antigua sin producto no adopta datos actuales silenciosamente.
- HTTP lee únicamente resultados congelados. No recalcula reglas, consulta ERP
  crudo, escribe operaciones ni genera consultas por fila. Caché acotada compartida.

Las 24 vistas ofrecen indicadores, agrupadas/apiladas, cascada, dispersión, barras,
cobertura y tablas. No se mezclan unidades ni tasas de poblaciones diferentes.
«Ver datos → Ver eventos de respaldo» consulta la ventana efectiva familiar en
páginas de 25; el diálogo secundario no cierra el principal. Cantidades y precios
son de preparación, no existencias, compras o instalaciones confirmadas.

Se conservan los filtros globales y locales, con una distinción visible entre
unidad del respaldo y unidad del producto seleccionado. La ventana automática no
se reemplaza por el período global. La comparación usa 30/60/90 días, coherente con
el MP publicado; se retira la promesa previa de 180 sin cobertura equivalente.

La superficie mantiene el estilo existente y un solo desplazamiento del contenido,
con título/páginas accesibles. Indicadores de dos filas y su representación móvil
son compactos; no se cambia la geometría guardada. Descripciones legibles y códigos
sin división artificial. Detalles y advertencias completas permanecen disponibles.

## Verificación

Línea base pertinente: 18 pruebas de Proyección y catálogo aprobadas. No se
identificó un fallo funcional preexistente en esa selección.

- Python: 105 pruebas aprobadas de demanda histórica, Proyección, compatibilidad,
  condiciones ERP, API, catálogo, consultas preparadas, Preventivos y worker.
  Incluye reutilización del MP y del producto histórico, fallo que conserva la
  publicación anterior, filtros exactos, páginas, 24 lectores, lectura sin escrituras,
  unidad de respaldo frente a unidad seleccionada y conservación del denominador
  familiar al filtrar un bus.
- Navegador: 46 escenarios de panel, geometría, gráficos, tablas, publicación,
  filtros, búsqueda, diálogos, accesibilidad, indicador pequeño y frescura.
  Se corrigió la espera de ResizeObserver al cambiar de ancho en una prueba de
  geometría. Una pasada concurrente sufrió `ERR_NO_BUFFER_SPACE` del navegador;
  la comprobación final se ejecutó con un worker.
- Ruff, build TypeScript/Vite, Prettier y `alembic check` aprobados. Sin migraciones.
- App real: 24 lectores contrastados sobre publicación fijada. Muestras de selección
  por padrón, por flota, respaldo insuficiente, conversión y descuento del MP.
  Se comprobaron las igualdades de cantidad y códigos nuevos en esas muestras.
- Vista real a 1440, 1024, 390 y 320 px, sin desbordamiento horizontal de página ni
  errores JavaScript. Comprobación con métodos distintos de GET/HEAD bloqueados.

Publicación local verificada: `dd8b0601-e91f-491f-94d7-fd88b3fda815`.
Evidencia, muestras, capturas y diagnósticos privados en
`data/local/historical-demand/`, excluido de Git. Las pruebas de escritura/fallo
utilizaron SQLite aislado y API interceptada. La única acción real adicional fue
solicitar cálculos mediante la cola existente; no se registraron MPs ni salidas.

## Límites y uso

Los casos sin respaldo, km suficiente, clasificación inequívoca, conversión o
producto confirmado compatible permanecen por resolver. La implementación no
crea reglas de compatibilidad para completar cantidades. Un costo desconocido no
se presenta como cero. La suficiencia inicial no es garantía estadística.

El cálculo completo inicial se procesa en segundo plano y puede tardar varios
minutos; no se realiza al abrir una tarjeta. La consulta anterior permanece
disponible hasta adoptar explícitamente la publicación nueva.

Para probar: abrir el Panel, Actualizar datos y Personalizar; añadir tarjetas de
Demanda de repuestos y Respaldo histórico de demanda. Elegir familia y componente
exactos para tasas/medianas, consultar tabla y eventos, cambiar 30/60/90 y guardar
la distribución. Ver [DEC-085](../decisions/085-historical-additional-demand.md)
y [contrato](../modules/proyeccion.md#demanda-histórica-adicional).

Sin cambios de esquema, frecuencias, planes operativos, formularios, instalaciones
de oficina, repositorios remotos, ramas, etiquetas o commits.
