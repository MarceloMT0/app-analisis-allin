# DEC-083: interfaz reorganizada definitiva y lecturas acotadas

Fecha: 2026-11-11. Estado: aceptada por el usuario.

## Decisión

La única presentación de appAllin es la distribución en Inicio, Alertas, Flota,
Mantenimiento, Catálogo y Datos. Se retiran el inicio y selector de módulos clásicos,
las listas y detalles reemplazados y la pantalla independiente de Proyección.
Se conservan formularios, reglas, lectores y operaciones compartidos.

Los enlaces antiguos se adaptan antes de montar las pantallas. `layout=classic` y
la preferencia `allin.navigation.layout.v2` dejan de seleccionar una interfaz.
No se borra la distribución personal del Panel de análisis ni el plegado lateral.

- Preventivos sin estados explícitos significa Todos y orden por padrón; se
  trasladan página, estados exactos, familias repetidas y vehículo a Programación.
- Resumen de Análisis sin filtros abre Panel, período Todo el histórico. Si tiene
  familias, sistemas, componentes, padrones o fechas, abre Movimientos conservando
  esos filtros; no se amplía silenciosamente el alcance para hacerlo caber en Panel.
- Histórico, líquidos, repeticiones, trabajos, campañas y Catálogo abren sus
  presentaciones canónicas. Previsión abre Buses o Demanda con su página propia.
- Los identificadores internos Ficha/Análisis/Preventivos se mantienen como
  contratos de módulos; no constituyen otra interfaz disponible.

Esta decisión sustituye la conservación de la presentación clásica de DEC-056 y
de los planes/entregas previos. No retira las API de compatibilidad.

## Rendimiento y límites

Las listas consultan únicamente las columnas que presentan. Programación no carga
fichas completas, paquetes ni el resumen JSON completo de Proyección para mostrar
fechas. El servidor extrae fecha de corte, fecha estimada e incidencias; conserva
filtros, conteos, orden y paginación anteriores. Se prohíben cargas diferidas por
fila mediante `raiseload` y una prueba de presupuesto de consultas.

La aplicación tiene un único observador que sondea publicaciones. Las pantallas
comparten su consulta sin crear temporizadores propios. Las consultas publicadas
mantienen su versión hasta actualización explícita; no se almacena indefinidamente
el estado editable ni se reintentan escrituras para acelerar lecturas.

Cada pantalla pesada se carga al abrirla. El estado transitorio de filtrado puede
mantener controles y geometría de la misma publicación; las filas anteriores quedan
inertes hasta recibir los resultados nuevos. No se presentan filas de A como B.

No hay cambios de esquema, cálculos del worker, datos operativos ni instalación de
oficina. Véase el [informe de verificación](../reviews/definitive-interface-performance-2026-11-11.md).
