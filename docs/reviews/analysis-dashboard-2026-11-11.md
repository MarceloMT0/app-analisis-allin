# Entrega: Panel de análisis personalizable

Fecha: 2026-11-11. Copia: API/web 8002, PostgreSQL 5434, `allin_analisis`,
Compose `appallin-analisis`.

## Resultado

Entrada canónica `/app/datos/panel`, principal en Datos e Inicio. Seis tarjetas:
Movimientos, Costo referencial conocido, Evolución mensual, Componentes, Buses y
Salidas repetidas. Filtros comunes, publicación fija, componente/sistema exactos,
profundización y regreso. Resumen y consultas anteriores siguen disponibles.

Personalizar permite mover, cambiar tamaño, añadir, quitar, guardar, cancelar y
restaurar. La geometría de doce columnas se valida y guarda solo en el navegador;
se conservan preferencias vacías y se informa almacenamiento inválido/bloqueado.
Hay teclado, cancelación de gesto, protección de borradores y representación derivada
en seis/una columnas. La licencia Moxen acompaña la adaptación de geometría pura.

Lectores nuevos de opciones, resumen y ranking sobre resultados derivados publicados,
con caché acotada y referencias a productos reutilizados. La identidad exacta también
se admite en Movimientos y Repeticiones, con filtro visible y extraíble en el destino.
El costo permanece referencial, con cero, ausencia y cobertura parcial diferenciados.
No hay sumas generales de cantidades ni una interpretación contable o de instalación.

## Comprobaciones

- API: 17 pruebas aprobadas en `test_analysis_dashboard`, `test_analysis_outputs`,
  `test_repeated_outputs_view` y `test_performance_queries`.
- Navegador: suite completa de 222 pruebas aprobada; geometría, preferencias y
  recorridos nuevos incluidos. Se ajusta la prueba de navegación de Salidas ERP al
  acceso Panel, conservando comprobación explícita de `view=resumen`.
- Casos específicos: publicaciones fijadas/reutilizadas, sistema vacío y homónimos,
  costo cero/nulo, meses intermedios, diez grupos, repeticiones limitadas con total
  global, JSON inválido, colisiones, tamaño, cancelar, perfil de consulta y regreso.
- Ruff completo, build TypeScript/Vite y formato aprobados.
- `alembic check`: sin operaciones nuevas de actualización. Sin migración.
- Comparación real con lectores originales: total del período, costo y cobertura,
  último mes y primer componente del ranking coinciden. Navegación real bloqueando métodos distintos
  de GET/HEAD, sin errores de JavaScript ni solicitudes de escritura.
- Revisión a 1440, 1024, 390 y 320 px, con captura adicional de navegación plegada
  y edición: sin desbordamiento horizontal de la página.

Capturas, resultados y script de comprobación real: directorio privado ignorado
`data/local/analysis-dashboard-20261111`. Sus cifras y publicaciones no se incorporan
a la documentación versionada.

Durante la implementación una escritura con codificación incorrecta truncó `App.tsx`.
Se recuperó desde el historial local de ediciones y se verificó su integración mediante
la suite completa de navegación, Catálogo, Flota, Mantenimiento y Datos. Los fallos
de integración detectados quedaron corregidos; no queda un fallo de esas comprobaciones.

## Límites y seguimiento

### Corrección del editor tras comparar con Moxen

La primera presentación limitaba la edición a áreas de al menos 960 px, solo permitía
iniciar el movimiento en un asa pequeña y deshabilitaba las tarjetas presentes en
la paleta. Los cambios de celdas carecían de desplazamiento animado entre posiciones.
La revisión del usuario identifica que esa interacción no reproduce la referencia.

Se reemplaza el editor por `AnalysisDashboardGrid`: paleta lateral/superior con
casillas Mostrar, arrastre de tarjetas disponibles o presentes, cabecera arrastrable,
esquina de tamaño visible, encaje punteado y movimiento continuo con vecinos animados
mediante resorte. Se compacta al soltar y se revierte el gesto fuera, con Escape,
`pointercancel` o pérdida de captura. Los cambios de ancho se aplican sin vuelos para
evitar recortes durante la adaptación. Se respeta movimiento reducido y se limpian
observadores, eventos y animaciones.

El editor funciona con doce columnas desde 600 px de contenido disponible; en móvil
mantiene selección y botones de orden. No cambia el almacenamiento ni borra diseños
guardados. Se conservan las consultas y los controles interiores de las tarjetas.

Comprobaciones posteriores: 224 pruebas de navegador aprobadas, incluyendo arrastre
real desde paleta, sombra de encaje, tamaño con ratón, movimiento desde título, resorte
de vecinos y movimiento reducido. Build y formato aprobados. Capturas y vídeo privados
en `data/local/analysis-grid-fix`, con revisión a 1440, 1024, 390 y 320 px, sin errores
de JavaScript ni desbordamiento horizontal. La comprobación real bloqueó escrituras.

### Alcance conservado

Los selectores grandes de cada tarjeta se sustituyen por opciones compactas dentro
de la cabecera, junto al título: Movimientos/Costo y Barras/Líneas mediante iconos.
Se adaptan al espacio disponible, con segunda línea en tarjetas estrechas. Los grupos
de radio admiten teclado y toque, muestran la elección actual y no activan arrastres.
Se verifican diez pruebas pertinentes de panel/geometría, build y formato; además se
revisa la presentación real a 1440, 1024, 390 y 320 px, bloqueando escrituras HTTP.
Capturas privadas: `data/local/analysis-card-controls`.

Preferencias por navegador, sin sincronización de equipos. Rankings de diez grupos;
repeticiones ampliadas con cinco casos y total del servidor. No incluye líquidos ni
histórico por intervalos dentro del panel. La valoración visual final corresponde
al usuario; no se acredita una prueba de uso con personas nuevas.

Se conserva el árbol de trabajo previo. Sin commits, etiquetas, ramas, remotos,
cambios de reglas, escrituras operativas ni intervención de la otra instalación.
Esta entrega no marca toda la reorganización como completada.
