# Control editable de seguimiento del componente

Fecha: 2026-11-17. Copia de análisis 8002/5434, `allin_analisis`.

## Resultado

Catálogo → Componentes → detalle → Configuración incorpora «Controlar en Ficha».
La casilla guarda Sí/No al cambiar y distingue valor importado de configuración
explícita. «Usar valor importado» restaura la herencia. Se conservan los controles,
colores, tipografía y estructura del workspace; los estados de uso permanecen en
Productos y uso, por código.

La migración 0041 añade `ficha_tracking`, boolean nullable, a la tabla del workspace.
No modifica las filas importadas ni asigna elecciones a componentes existentes.
La operación comparte identidad exacta, versión, actor y auditoría del workspace.
Repetir el mismo valor no crea otro cambio ni otro trabajo. Los usuarios de consulta
pueden leerlo; solo administradores guardan. El historial identifica el cambio de
seguimiento y muestra Sí/No o restauración de herencia.

Guardar solicita Preventivos mediante la cola habitual, sin trabajo de compatibilidad.
El worker congela el ajuste en su instantánea y aplica la elección a la hoja publicada.
Los ámbitos base siguen alimentando líquidos, demanda histórica y usos de códigos;
se conservan los productos analíticos reutilizables, el paquete operativo y el
siguiente MP. Las pantallas fijadas adoptan el cambio mediante Actualizar datos
después de finalizar el cálculo. No se seleccionó ningún valor real para demostrarlo.

## Comprobaciones

- 28 pruebas de API, núcleo, worker y revisiones: herencia, Sí/No, restauración,
  idempotencia, auditoría, permisos, versión obsoleta, sistema vacío exacto, rechazo
  de alcances de código/variante y valores no booleanos.
- La prueba del worker compara tres publicaciones: desactivar oculta el componente;
  reactivar lo recupera con la misma evidencia; la publicación anterior permanece
  inmutable. Análisis, repeticiones, Proyección, demanda histórica y líquidos
  mantienen sus productos de origen, y el paquete operativo permanece idéntico.
- 42 pruebas adicionales de importación, demanda histórica, progreso, piezas y
  Salidas ERP: correctas.
- 77 pruebas de navegador de Componentes y frescura: correctas. Incluyen teclado,
  persistencia tras recarga, error 409 con lectura de recuperación, permisos de
  consulta y revisión a 1440, 1024, 390 y 320 px.
- Ruff, build TypeScript/Vite y formato: correctos. `alembic check` no propone
  operaciones adicionales después de aplicar 0041.

La revisión real bloqueó todos los métodos distintos de GET/HEAD y comprobó la
pestaña y el valor importado en los cuatro anchos. No hubo escrituras operativas,
errores de JavaScript ni desbordamiento horizontal. Capturas y respuestas reales
permanecen en `data/local/component-tracking-control-20261117/`, ignorado por Git.
Se conserva la publicación preventiva existente y los estados de uso de los códigos.

## Presentación mínima aprobada

El segundo mockup aprobado se implementó conservando los contratos anteriores:
cabecera compacta con «Volver», sin fila de metadatos en Configuración, un interruptor
naranja junto a su explicación y Opciones avanzadas plegadas. Allí permanecen
origen, restauración y ayuda. Los errores de guardado y estados de recálculo pendientes
o fallidos permanecen visibles. El resto de las pestañas conserva su estructura.

74 pruebas de Componentes, build y formato correctos. Revisión real a 1440, 1024,
390 y 320 px, incluyendo apertura/cierre de opciones con teclado, sin escrituras,
errores de JavaScript ni desbordamientos. Se respeta movimiento reducido.
Capturas en `data/local/component-tracking-minimal-20261117/`, ignorado por Git.
Este refinamiento solo cambia presentación; no requiere migración ni recálculo.
