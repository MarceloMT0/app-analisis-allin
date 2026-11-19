# DEC-082: Panel de análisis con distribución local

Fecha: 2026-11-11. Estado: aceptada e implementada.

Datos abre `/app/datos/panel`, con Movimientos, Costo referencial conocido,
Evolución mensual, Componentes de mayor impacto, Buses de mayor impacto y Salidas
repetidas. El resumen anterior conserva sus URL y filtros por compatibilidad.

La consulta queda fijada mediante `analysisCalculation`. Los lectores siguen los
productos publicados y `product_run_id`. Una publicación nueva requiere actualización
explícita. Doce meses se ancla a la última salida publicada, no al reloj local.
Los rankings usan movimientos o costo conocido, sin sumar cantidades incompatibles.
Componente/sistema es una identidad exacta: JSON de dos cadenas, con sistema vacío
distinto de ausencia de filtro.

La distribución se guarda exclusivamente en `allin.analysis.layout.v1` del navegador:
versión, identidad, coordenadas y dimensiones de tarjetas. No guarda resultados,
publicación, familias, fechas ni datos operativos. Se permite personalizar con perfil
de consulta. El editor protege su borrador y permite cancelar cada gesto. Si no puede
guardar, ofrece aplicación durante la sesión sin afirmar guardado persistente.

Se adapta la geometría de Parrilla/Moxen a funciones TypeScript puras y contenido
controlado por React. Su atribución y licencia se conservan en `Moxen-LICENSE.txt`.
No se incorpora el DOM, datos ficticios, marca ni dependencias de la demostración.

La geometría canónica tiene doce columnas. Las representaciones estrechas son
derivadas y no sobrescriben el escritorio al cambiar de ancho. No hay sincronización
de preferencias entre equipos ni cambios de esquema, worker o reglas operativas.
Los casos repetidos no se presentan como alertas pendientes; el costo no es contable.

Corrección de interacción posterior a la revisión del usuario: paleta con selección
explícita, arrastre desde paleta/cabecera, esquina visible de tamaño y resorte de encaje.
En edición se conservan doce columnas desde 600 px de área disponible para que los
controles no desaparezcan en portátiles. En teléfono se mantienen selección y orden
por botones. Se conserva la versión del almacenamiento y las distribuciones existentes.

Ver [contrato](../modules/analysis.md) e [informe](../reviews/analysis-dashboard-2026-11-11.md).
